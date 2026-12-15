"""Run the real SQL files on the real-data sample in tests/fixtures/ and check the results exactly.

tests/fixtures/README.md describes each case. Every silver reading and every event below matches
the full DuckDB run for the same county and days, except Hillsborough's events, which a one-county
sample cannot reproduce (D-090).
"""

from __future__ import annotations

from datetime import date

from test_silver_duckdb import SCHEMA


def query(con, sql: str) -> list[tuple]:
    return con.execute(sql).fetchall()


def readings(con, fips: str, first: str, last: str) -> list[tuple]:
    return query(
        con,
        f"""
        SELECT strftime(reading_time, '%Y-%m-%d %H:%M'), customers_out, is_dropout, is_spike
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = '{fips}' AND reading_time BETWEEN TIMESTAMP '{first}' AND TIMESTAMP '{last}'
        ORDER BY reading_time
        """,
    )


def test_quality_gates_pass(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT layer, COUNT(*), COUNT(passed), COUNT(*) FILTER (WHERE NOT passed)
        FROM {SCHEMA}.gold_quality_results
        GROUP BY layer
        ORDER BY layer
        """,
    )
    assert rows == [("bronze", 30, 30, 0), ("gold", 72, 48, 0), ("silver", 29, 29, 0)]


# fips, readings, dropout, spike, implausible, overcount
FLAG_COUNTS = [
    ("04003", 6, 0, 1, 0, 0),
    ("12057", 1055, 159, 0, 0, 0),
    ("17031", 20, 0, 0, 0, 0),
    ("20147", 2583, 0, 0, 0, 0),
    ("22095", 188, 2, 0, 0, 0),
    ("48201", 1189, 17, 0, 0, 0),
    ("48373", 1077, 13, 0, 184, 107),
]


def test_flag_counts(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT fips_code, COUNT(*), COUNT_IF(is_dropout), COUNT_IF(is_spike),
               COUNT_IF(is_implausible), COUNT_IF(is_overcount)
        FROM {SCHEMA}.silver_outages
        GROUP BY fips_code
        ORDER BY fips_code
        """,
    )
    assert rows == FLAG_COUNTS


def test_harris_feed_dropout(fixture_db) -> None:
    """About 1.1 million out falls to about 2,300 for an hour and comes back (D-026)."""
    assert readings(fixture_db, "48201", "2024-07-10 00:30", "2024-07-10 02:00") == [
        ("2024-07-10 00:30", 1095633, False, False),
        ("2024-07-10 00:45", 2323, True, False),
        ("2024-07-10 01:00", 2322, True, False),
        ("2024-07-10 01:15", 2322, True, False),
        ("2024-07-10 01:30", 2322, True, False),
        ("2024-07-10 01:45", 2339, True, False),
        ("2024-07-10 02:00", 1050184, False, False),
    ]


def test_hillsborough_long_dropout(fixture_db) -> None:
    """A 5.5 hour flat low after Milton is a feed dropout under the long window (D-078)."""
    edges = readings(fixture_db, "12057", "2024-10-12 16:15", "2024-10-12 16:45")
    edges += readings(fixture_db, "12057", "2024-10-12 22:00", "2024-10-12 22:15")
    assert edges == [
        ("2024-10-12 16:15", 385261, False, False),
        ("2024-10-12 16:30", 58, True, False),
        ("2024-10-12 16:45", 56, True, False),
        ("2024-10-12 22:00", 57, True, False),
        ("2024-10-12 22:15", 352217, False, False),
    ]
    low = query(
        fixture_db,
        f"""
        SELECT COUNT(*), COUNT_IF(is_dropout), MIN(customers_out), MAX(customers_out)
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = '12057'
          AND reading_time BETWEEN TIMESTAMP '2024-10-12 16:30' AND TIMESTAMP '2024-10-12 22:00'
        """,
    )
    assert low == [(23, 23, 56, 60)]


def test_cochise_spike(fixture_db) -> None:
    """One reading of 718,642 in a county of 81,291 between readings of 16 and 347 (D-027)."""
    assert readings(fixture_db, "04003", "2024-07-03 22:00", "2024-07-03 23:15") == [
        ("2024-07-03 22:00", 16, False, False),
        ("2024-07-03 22:15", 16, False, False),
        ("2024-07-03 22:30", 718642, False, True),
        ("2024-07-03 22:45", 347, False, False),
        ("2024-07-03 23:00", 331, False, False),
        ("2024-07-03 23:15", 331, False, False),
    ]


def test_off_grid_timestamp_floored(fixture_db) -> None:
    """Cook's raw 20:31 reading lands on 20:30 (D-020)."""
    raw = query(
        fixture_db,
        f"""
        SELECT run_start_time, sum
        FROM {SCHEMA}.bronze_eaglei_2023
        WHERE fips_code = '17031' AND run_start_time LIKE '2023-03-22 20:3%'
        """,
    )
    assert raw == [("2023-03-22 20:31:00", "93")]
    assert readings(fixture_db, "17031", "2023-03-22 20:15", "2023-03-22 20:45") == [
        ("2023-03-22 20:15", 125, False, False),
        ("2023-03-22 20:30", 93, False, False),
        ("2023-03-22 20:45", 350, False, False),
    ]


def test_dropout_at_new_year(fixture_db) -> None:
    """The midnight dropout belongs to 2023 but the reading before it to 2022 (D-026)."""
    rows = query(
        fixture_db,
        f"""
        SELECT strftime(reading_time, '%Y-%m-%d %H:%M'), customers_out, year
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = '22095' AND is_dropout
        ORDER BY reading_time
        """,
    )
    assert rows == [("2022-12-30 17:00", 3, 2022), ("2023-01-01 00:00", 2, 2023)]


def test_polk_overcount(fixture_db) -> None:
    """Above the 11,122 customers is overcount (D-024), above twice that implausible (D-028)."""
    rows = query(
        fixture_db,
        f"""
        SELECT MIN(customers_out) FILTER (WHERE is_overcount),
               MAX(customers_out) FILTER (WHERE NOT is_overcount AND NOT is_implausible),
               MIN(customers_out) FILTER (WHERE is_implausible),
               MAX(customers_out)
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = '48373'
        """,
    )
    assert rows == [(11413, 10967, 22462, 26132)]


def test_denominators(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT fips_code, customers, denominator_source
        FROM {SCHEMA}.dim_county_customers
        ORDER BY fips_code
        """,
    )
    assert rows == [
        ("04003", 81291, "eaglei_2024"),
        # The full run moves Hillsborough to its MCC count of 998,906 through the EIA-861 state
        # referee (D-058), which needs every Florida county.
        ("12057", 735451, "eaglei_2024"),
        # No 2024 readings in the sample, so MCC is the fallback. The full run uses 2024.
        ("17031", 2162007, "mcc_fallback"),
        ("20147", 3119, "eaglei_2024"),
        ("22095", 22092, "mcc_fallback"),
        ("48201", 1827686, "mcc_evidence"),
        ("48373", 11122, "mcc_evidence"),
        ("72000", None, "none"),
    ]


def test_feed_gaps(fixture_db) -> None:
    """Only the 2024-10-17 18:30 gap of the full run falls inside a sample window (D-038)."""
    rows = query(
        fixture_db,
        f"""
        SELECT strftime(slot_time, '%Y-%m-%d %H:%M')
        FROM {SCHEMA}.gold_collection_runs
        WHERE is_feed_gap AND (
            slot_time BETWEEN TIMESTAMP '2022-12-30 06:00' AND TIMESTAMP '2023-01-02 05:45'
            OR slot_time BETWEEN TIMESTAMP '2023-03-22 18:00' AND TIMESTAMP '2023-03-22 22:45'
            OR slot_time BETWEEN TIMESTAMP '2024-07-03 18:00' AND TIMESTAMP '2024-07-04 03:45'
            OR slot_time BETWEEN TIMESTAMP '2024-07-07 12:00' AND TIMESTAMP '2024-07-19 23:45'
            OR slot_time BETWEEN TIMESTAMP '2024-10-09 06:00' AND TIMESTAMP '2024-10-20 05:45'
        )
        """,
    )
    assert rows == [("2024-10-17 18:30",)]


def test_thresholds(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"SELECT fips_code, event_threshold FROM {SCHEMA}.gold_event_thresholds ORDER BY fips_code",
    )
    assert rows == [
        ("04003", 163),
        ("12057", 1471),
        ("17031", 4325),
        ("20147", 100),
        ("22095", 100),
        ("48201", 3656),
        ("48373", 100),
        ("72000", 100),
    ]


# event_id, start, end, hours, peak, customer-hours, spans_feed_gap, spans_dropout
EVENTS = [
    ("04003-202407032245", "2024-07-03 22:45", "2024-07-03 23:30", 0.75, 347, 252.25, False, False),
    # Hillsborough's lower threshold here starts Milton at 16:00, not 17:30, and folds in the
    # 2024-10-18 12:45 event, so the full run's 208.5 hours become 223.25.
    ("12057-202410091245", "2024-10-09 12:45", "2024-10-09 13:00", 0.25, 1976, 494.0, False, False),
    (
        "12057-202410091600",
        "2024-10-09 16:00",
        "2024-10-18 23:15",
        223.25,
        520308,
        36444155.75,
        True,
        True,
    ),
    (
        "12057-202410191545",
        "2024-10-19 15:45",
        "2024-10-19 17:30",
        1.75,
        3591,
        4160.75,
        False,
        False,
    ),
    ("12057-202410200245", "2024-10-20 02:45", "2024-10-20 03:00", 0.25, 2056, 514.0, False, False),
    (
        "22095-202212301400",
        "2022-12-30 14:00",
        "2023-01-01 02:00",
        36.0,
        3754,
        17839.5,
        False,
        True,
    ),
    ("22095-202301011745", "2023-01-01 17:45", "2023-01-01 23:00", 5.25, 131, 672.5, False, False),
    (
        "48201-202407081415",
        "2024-07-08 14:15",
        "2024-07-19 05:30",
        255.25,
        1660703,
        137447054.25,
        False,
        True,
    ),
    ("48201-202407190715", "2024-07-19 07:15", "2024-07-19 09:00", 1.75, 5178, 6406.5, False, True),
    (
        "48201-202407191130",
        "2024-07-19 11:30",
        "2024-07-19 20:00",
        8.5,
        6476,
        36026.75,
        False,
        True,
    ),
    (
        "48201-202407192230",
        "2024-07-19 22:30",
        "2024-07-19 23:00",
        0.5,
        3831,
        1903.25,
        False,
        False,
    ),
    ("48373-202407071900", "2024-07-07 19:00", "2024-07-08 00:00", 5.0, 978, 2217.0, False, False),
    (
        "48373-202407081300",
        "2024-07-08 13:00",
        "2024-07-14 14:45",
        145.75,
        22078,
        534129.25,
        False,
        True,
    ),
    ("48373-202407150700", "2024-07-15 07:00", "2024-07-15 16:00", 9.0, 247, 1308.25, False, False),
    ("48373-202407161545", "2024-07-16 15:45", "2024-07-16 16:00", 0.25, 295, 73.75, False, False),
    ("48373-202407161730", "2024-07-16 17:30", "2024-07-16 17:45", 0.25, 109, 27.25, False, False),
    ("48373-202407171145", "2024-07-17 11:45", "2024-07-17 12:45", 1.0, 934, 934.0, False, False),
    ("48373-202407171915", "2024-07-17 19:15", "2024-07-17 19:30", 0.25, 937, 234.25, False, False),
    ("48373-202407181215", "2024-07-18 12:15", "2024-07-18 14:45", 2.5, 778, 1785.0, False, False),
    ("48373-202407190645", "2024-07-19 06:45", "2024-07-19 11:30", 4.75, 289, 1232.0, False, False),
]


def test_events(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT event_id, strftime(event_start, '%Y-%m-%d %H:%M'),
               strftime(event_end, '%Y-%m-%d %H:%M'), duration_hours, peak_customers_out,
               customer_hours_lost, spans_feed_gap, spans_dropout
        FROM {SCHEMA}.gold_outage_events
        ORDER BY event_id
        """,
    )
    assert rows == EVENTS


def test_storm_matches(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT event_id, storm_event_type, storm_event_id, overlap_hours, candidate_storms
        FROM {SCHEMA}.gold_event_storm_match
        WHERE storm_event_type <> 'unmatched'
        ORDER BY event_id
        """,
    )
    # Harris stays unmatched as in the full run, because NWS Houston filed no July 2024 events.
    assert rows == [
        ("12057-202410091600", "Hurricane (Typhoon)", 1221579, 21.0, 4),
        ("22095-202212301400", "Thunderstorm Wind", 1071292, 1.0, 1),
    ]


def test_storm_events(fixture_db) -> None:
    kept = query(
        fixture_db,
        f"""
        SELECT event_id, fips_code, event_type, cz_type, strftime(begin_utc, '%Y-%m-%d %H:%M')
        FROM {SCHEMA}.silver_storm_events
        ORDER BY event_id
        """,
    )
    assert kept == [
        (1071292, "22095", "Thunderstorm Wind", "C", "2022-12-30 14:05"),
        (1221579, "12057", "Hurricane (Typhoon)", "Z", "2024-10-09 15:00"),
        (1221580, "12057", "Hurricane (Typhoon)", "Z", "2024-10-09 18:00"),
        (1223911, "12057", "Hurricane (Typhoon)", "Z", "2024-10-09 21:47"),
        (1223913, "12057", "Storm Surge/Tide", "Z", "2024-10-09 21:15"),
    ]
    excluded = query(
        fixture_db, f"SELECT event_id, reason FROM {SCHEMA}.silver_storm_events_excluded"
    )
    assert excluded == [(1209175, "marine_zone")]


def test_oe417_incidents(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT incident_id, state_abbr, state_count, strftime(start_utc, '%Y-%m-%d %H:%M'),
               assumed_time_zone, times_approximate, customers_affected
        FROM {SCHEMA}.silver_oe417
        ORDER BY incident_id, state_abbr
        """,
    )
    # One incident across four states gives four rows with the same incident values (D-064).
    # LUMA Energy maps to Puerto Rico through data/reference/oe417_utility_states.csv (D-080).
    chicago, new_york = "America/Chicago", "America/New_York"
    assert rows == [
        ("2022-0363", "AL", 4, "2022-12-22 15:04", chicago, True, None),
        ("2022-0363", "KY", 4, "2022-12-22 15:04", chicago, True, None),
        ("2022-0363", "MS", 4, "2022-12-22 15:04", chicago, True, None),
        ("2022-0363", "TN", 4, "2022-12-22 15:04", chicago, True, None),
        ("2023-0333", "PR", 1, "2023-12-15 17:53", "America/Puerto_Rico", False, 126197),
        ("2024-0423", "TX", 1, "2024-07-08 15:00", chicago, True, 117788),
        ("2024-0425", "TX", 1, "2024-07-09 01:56", chicago, True, None),
        ("2024-0560", "FL", 1, "2024-10-09 23:00", new_york, True, 440000),
        ("2024-0561", "FL", 1, "2024-10-10 00:00", new_york, True, 66100),
        ("2024-0562", "FL", 1, "2024-10-10 00:47", new_york, True, 66100),
        ("2024-0563", "FL", 1, "2024-10-10 04:15", new_york, True, 88403),
        ("2024-0571", "FL", 1, "2024-10-14 15:15", new_york, True, 0),
    ]


def test_oe417_check(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT state_abbr, outage_date, oe417_incidents, oe417_max_customers, eaglei_top_event_id,
               is_eaglei_large, confirmed_by_eaglei, agreement
        FROM {SCHEMA}.gold_oe417_check
        ORDER BY state_abbr, outage_date
        """,
    )
    # 2024-10-10 has no large sample event of its own. The day before confirms it (D-075).
    assert rows == [
        ("FL", date(2024, 10, 9), 1, 440000, "12057-202410091600", True, True, "both"),
        ("FL", date(2024, 10, 10), 3, 88403, None, False, True, "both"),
        ("TX", date(2024, 7, 8), 1, 117788, "48201-202407081415", True, True, "both"),
    ]


def test_county_reliability(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT year, fips_code, events, customer_hours_lost, customer_hours_per_1000, rank_in_year
        FROM {SCHEMA}.gold_county_reliability
        ORDER BY year, fips_code
        """,
    )
    assert rows == [
        (2022, "20147", 0, 0.0, 0.0, 2),
        (2022, "22095", 1, 17839.5, 807.51, 1),
        (2023, "17031", 0, 0.0, 0.0, 2),
        (2023, "20147", 0, 0.0, 0.0, 2),
        (2023, "22095", 1, 672.5, 30.441, 1),
        (2024, "04003", 1, 252.25, 3.103, 4),
        (2024, "12057", 4, 36449324.5, 49560.507, 2),
        (2024, "20147", 0, 0.0, 0.0, 5),
        (2024, "48201", 4, 137491390.75, 75227.031, 1),
        (2024, "48373", 9, 541940.75, 48726.915, 3),
    ]


def test_state_reliability(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT year, state_abbr, counties_reporting, events, customers, customer_hours_lost,
               rank_in_year
        FROM {SCHEMA}.gold_state_reliability
        WHERE year = 2024
        ORDER BY state_abbr
        """,
    )
    assert rows == [
        (2024, "AZ", 1, 1, 81291, 252.25, 3),
        (2024, "FL", 1, 4, 735451, 36449324.5, 2),
        (2024, "KS", 1, 0, 3119, 0.0, 4),
        (2024, "TX", 2, 13, 1838808, 138033331.5, 1),
    ]


def test_utility_ranks(fixture_db) -> None:
    """Rank 1 is the highest SAIDI within the year, reporting standard and size band (D-074)."""
    rows = query(
        fixture_db,
        f"""
        SELECT utility_name, reporting_standard, size_band, saidi_without_med, saidi_without_med_rank
        FROM {SCHEMA}.gold_utility_reliability
        WHERE customers >= 500000
        ORDER BY customers DESC
        """,
    )
    assert rows == [
        ("Florida Power & Light Co", "IEEE", "1M and over", 45.69, 2),
        ("Duke Energy Florida, LLC", "IEEE", "1M and over", 83.51, 1),
        ("Tampa Electric Co", "IEEE", "100k to 1M", 70.14, 3),
        ("JEA", "Other", "100k to 1M", 74.84, 1),
    ]


def test_footnotes(fixture_db) -> None:
    rows = query(
        fixture_db,
        f"""
        SELECT check_name, year, value
        FROM {SCHEMA}.gold_quality_results
        WHERE check_type = 'footnote' AND value > 0
        ORDER BY check_name, year
        """,
    )
    assert rows == [("oe417_major_incidents", 2024, 5), ("storm_events_marine_zone", 2024, 1)]
