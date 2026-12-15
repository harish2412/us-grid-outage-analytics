"""Run sql/databricks/03_gold_events.sql in DuckDB and check the outage events it builds.

Two runs, in order:
  1. Synthetic silver readings with a known expected event list (always run first).
  2. With --real, the silver tables that test_silver_duckdb.py --all-years keeps in
     data/raw/_duckdb_tmp/silver_test.duckdb, using the share in config/pipeline.yml.

DuckDB stands in for Databricks. The gold SQL runs unchanged, with two DuckDB macros that give
generate_series and unnest their Databricks names, SEQUENCE and EXPLODE.

Usage:
    uv run python scripts/test_gold_events_duckdb.py
    uv run python scripts/test_gold_events_duckdb.py --real
"""

from __future__ import annotations

import argparse
import copy
import sys
import time
from pathlib import Path

import duckdb
from sql_params import PROJECT_ROOT, load_config, render_sql, split_statements
from test_silver_duckdb import DUCKDB_SHIMS, SCHEMA, connect, print_table

GOLD_SQL = PROJECT_ROOT / "sql" / "databricks" / "03_gold_events.sql"
EVENT_FIELDS = [
    "start",
    "end",
    "hours",
    "peak",
    "customer_hours",
    "customer_hours_raw",
    "feed_gap",
    "dropout",
    "implausible",
]


def silver_database(cfg: dict) -> Path:
    return PROJECT_ROOT / cfg["duckdb"]["temp_directory"] / "silver_test.duckdb"


def run_gold(con: duckdb.DuckDBPyConnection, cfg: dict, verbose: bool = False) -> None:
    for shim in DUCKDB_SHIMS:
        con.execute(shim)
    for stmt in split_statements(render_sql(GOLD_SQL, cfg)):
        started = time.perf_counter()
        con.execute(stmt)
        if verbose:
            first_line = " ".join(stmt.split())[:80]
            print(f"  {time.perf_counter() - started:6.1f}s  {first_line}")


# Synthetic day. The filler county reports a zero in every slot except the nationwide feed gap,
# so a slot missing for any other county is a county-level gap, as in the real data.
DAY = "2024-03-01"
FEED_GAP = ("12:00", "13:45")
TEST_SHARE = 0.0025
TEST_FLOOR = 100
# Empty runs up to one hour are bridged here, so both sides of the limit fit in one day (D-104).
TEST_EMPTY_HOURS = 1

# fips: county, state, state_abbr, census_region, fema_region, customers
COUNTIES = {
    "01001": ("Filler", "Alabama", "AL", "South", 4, 25000),
    "48001": ("Threshold boundary", "Texas", "TX", "South", 6, 200000),
    "48003": ("Floor of 100", "Texas", "TX", "South", 6, 10000),
    "48005": ("Gap of exactly one hour", "Texas", "TX", "South", 6, 200000),
    "48007": ("Low readings count as gap", "Texas", "TX", "South", 6, 200000),
    "48009": ("Gap just over one hour", "Texas", "TX", "South", 6, 200000),
    "48011": ("Explicit zero ends event", "Texas", "TX", "South", 6, 200000),
    "48013": ("Dropout zero does not end event", "Texas", "TX", "South", 6, 200000),
    "48015": ("Feed gap bridged", "Texas", "TX", "South", 6, 200000),
    "48017": ("Feed gap plus 4 missing slots", "Texas", "TX", "South", 6, 200000),
    "48019": ("Feed gap plus 5 missing slots", "Texas", "TX", "South", 6, 200000),
    "48021": ("Dropouts skipped", "Texas", "TX", "South", 6, 200000),
    "48023": ("Dropouts plus 4 missing slots", "Texas", "TX", "South", 6, 200000),
    "48025": ("Implausible reading excluded", "Texas", "TX", "South", 6, 200000),
    "48027": ("Long implausible run skipped", "Texas", "TX", "South", 6, 200000),
    "48029": ("Spike excluded", "Texas", "TX", "South", 6, 200000),
    "48031": ("Cap at the denominator", "Texas", "TX", "South", 6, 1000),
    "48033": ("Under the ranking floor", "Texas", "TX", "South", 6, 800),
    "48035": ("Frozen feed", "Texas", "TX", "South", 6, 100000),
    "48037": ("Empty run bridged", "Texas", "TX", "South", 6, 200000),
    "48039": ("Empty run too long", "Texas", "TX", "South", 6, 200000),
    "48041": ("Empty slots plus 4 missing slots", "Texas", "TX", "South", 6, 200000),
    "48043": ("Restored after the event ends", "Texas", "TX", "South", 6, 200000),
    "48045": ("T90 not reached before the next event", "Texas", "TX", "South", 6, 200000),
    "48047": ("Plateau excluded", "Texas", "TX", "South", 6, 200000),
    "02063": ("No denominator", "Alaska", "AK", "West", 10, None),
    "72127": ("San Juan", "Puerto Rico", "PR", "Territory", 2, 800000),
}

# Readings: county, time, customers_out, flag (None for a valid reading).
READINGS = [
    ("48001", "00:00", 499, None),
    ("48001", "00:15", 500, None),
    ("48001", "00:30", 501, None),
    ("48001", "00:45", 499, None),
    ("48003", "01:00", 99, None),
    ("48003", "01:15", 100, None),
    ("48005", "02:00", 1000, None),
    ("48005", "03:15", 1000, None),
    ("48007", "02:00", 1000, None),
    ("48007", "02:15", 400, None),
    ("48007", "02:30", 400, None),
    ("48007", "02:45", 400, None),
    ("48007", "03:00", 400, None),
    ("48007", "03:15", 1000, None),
    ("48009", "02:00", 1000, None),
    ("48009", "03:30", 1000, None),
    ("48011", "02:00", 1000, None),
    ("48011", "02:15", 0, None),
    ("48011", "02:30", 1000, None),
    ("48013", "02:00", 1000, None),
    ("48013", "02:15", 0, "is_dropout"),
    ("48013", "02:30", 1000, None),
    ("48015", "11:00", 1000, None),
    ("48015", "11:15", 1000, None),
    ("48015", "11:30", 1000, None),
    ("48015", "11:45", 1000, None),
    ("48015", "14:00", 1000, None),
    ("48017", "11:45", 1000, None),
    ("48017", "15:00", 1000, None),
    ("48019", "11:45", 1000, None),
    ("48019", "15:15", 1000, None),
    ("48021", "06:00", 1000, None),
    ("48021", "06:15", 10, "is_dropout"),
    ("48021", "06:30", 10, "is_dropout"),
    ("48021", "06:45", 10, "is_dropout"),
    ("48021", "07:00", 10, "is_dropout"),
    ("48021", "07:15", 10, "is_dropout"),
    ("48021", "07:30", 1000, None),
    ("48023", "06:00", 1000, None),
    ("48023", "06:15", 10, "is_dropout"),
    ("48023", "06:30", 10, "is_dropout"),
    ("48023", "07:45", 1000, None),
    ("48025", "08:00", 1000, None),
    ("48025", "08:15", 450000, "is_implausible"),
    ("48025", "08:30", 2000, None),
    ("48027", "08:00", 1000, None),
    *[
        ("48027", f"{8 + m // 60:02d}:{m % 60:02d}", 450000, "is_implausible")
        for m in range(15, 121, 15)
    ],
    ("48027", "10:15", 1000, None),
    ("48029", "09:00", 1000, None),
    ("48029", "09:15", 300000, "is_spike"),
    ("48029", "09:30", 1000, None),
    ("48047", "04:00", 1000, None),
    ("48047", "04:15", 300000, "is_plateau"),
    ("48047", "04:30", 300000, "is_plateau"),
    ("48047", "04:45", 1000, None),
    ("48031", "10:00", 1500, "is_overcount"),
    ("48031", "10:15", 800, None),
    ("48033", "10:00", 500, None),
    ("48035", "16:00", 300, None),
    ("48035", "16:15", 400, None),
    *[("48035", f"{16 + m // 60:02d}:{m % 60:02d}", 450, None) for m in range(30, 391, 15)],
    ("48035", "22:45", 420, None),
    ("48037", "17:00", 1000, None),
    ("48037", "18:15", 1000, None),
    ("48039", "17:00", 1000, None),
    ("48039", "18:30", 1000, None),
    ("48041", "19:00", 1000, None),
    ("48041", "20:45", 1000, None),
    ("48043", "20:00", 2000, None),
    ("48043", "20:15", 1000, None),
    ("48043", "20:30", 400, None),
    ("48043", "20:45", 300, None),
    ("48043", "21:00", 150, None),
    ("48045", "21:00", 2000, None),
    *[("48045", t, 400, None) for t in ("21:15", "21:30", "21:45", "22:00", "22:15")],
    ("48045", "22:30", 2000, None),
    ("02063", "10:00", 300, None),
    ("72127", "10:00", 5000, None),
]

# Slots where a county reported only empty values (silver_empty_slots).
EMPTY_SLOTS = [
    *[("48037", t) for t in ("17:15", "17:30", "17:45", "18:00")],
    *[("48039", t) for t in ("17:15", "17:30", "17:45", "18:00", "18:15")],
    ("48041", "19:15"),
    ("48041", "19:30"),
]

# Expected events per county, in EVENT_FIELDS order.
EXPECTED_EVENTS = {
    "48001": [("00:15", "00:45", 0.5, 501, 250.25, 250.25, False, False, False)],
    "48003": [("01:15", "01:30", 0.25, 100, 25.0, 25.0, False, False, False)],
    "48005": [("02:00", "03:30", 1.5, 1000, 500.0, 500.0, False, False, False)],
    "48007": [("02:00", "03:30", 1.5, 1000, 500.0, 500.0, False, False, False)],
    "48009": [
        ("02:00", "02:15", 0.25, 1000, 250.0, 250.0, False, False, False),
        ("03:30", "03:45", 0.25, 1000, 250.0, 250.0, False, False, False),
    ],
    "48011": [
        ("02:00", "02:15", 0.25, 1000, 250.0, 250.0, False, False, False),
        ("02:30", "02:45", 0.25, 1000, 250.0, 250.0, False, False, False),
    ],
    "48013": [("02:00", "02:45", 0.75, 1000, 500.0, 500.0, False, True, False)],
    "48015": [("11:00", "14:15", 3.25, 1000, 1250.0, 1250.0, True, False, False)],
    "48017": [("11:45", "15:15", 3.5, 1000, 500.0, 500.0, True, False, False)],
    "48019": [
        ("11:45", "12:00", 0.25, 1000, 250.0, 250.0, False, False, False),
        ("15:15", "15:30", 0.25, 1000, 250.0, 250.0, False, False, False),
    ],
    "48021": [("06:00", "07:45", 1.75, 1000, 500.0, 500.0, False, True, False)],
    "48023": [("06:00", "08:00", 2.0, 1000, 500.0, 500.0, False, True, False)],
    "48025": [("08:00", "08:45", 0.75, 2000, 750.0, 750.0, False, False, True)],
    "48027": [("08:00", "10:30", 2.5, 1000, 500.0, 500.0, False, False, True)],
    "48029": [("09:00", "09:45", 0.75, 1000, 500.0, 500.0, False, False, False)],
    "48047": [("04:00", "05:00", 1.0, 1000, 500.0, 500.0, False, False, False)],
    "48031": [("10:00", "10:30", 0.5, 1500, 450.0, 575.0, False, False, False)],
    "48033": [("10:00", "10:15", 0.25, 500, 125.0, 125.0, False, False, False)],
    "48035": [("16:00", "23:00", 7.0, 450, 3092.5, 3092.5, False, False, False)],
    "48037": [("17:00", "18:30", 1.5, 1000, 500.0, 500.0, False, False, False)],
    "48039": [
        ("17:00", "17:15", 0.25, 1000, 250.0, 250.0, False, False, False),
        ("18:30", "18:45", 0.25, 1000, 250.0, 250.0, False, False, False),
    ],
    "48041": [("19:00", "21:00", 2.0, 1000, 500.0, 500.0, False, False, False)],
    "48043": [("20:00", "20:30", 0.5, 2000, 750.0, 750.0, False, False, False)],
    "48045": [
        ("21:00", "21:15", 0.25, 2000, 500.0, 500.0, False, False, False),
        ("22:30", "22:45", 0.25, 2000, 500.0, 500.0, False, False, False),
    ],
    "02063": [("10:00", "10:15", 0.25, 300, 75.0, 75.0, False, False, False)],
    "72127": [("10:00", "10:15", 0.25, 5000, 1250.0, 1250.0, False, False, False)],
}

# Bridged empty hours per event. Every other event has none.
EXPECTED_EMPTY_HOURS = {"48037": [1.0], "48039": [0.0, 0.0], "48041": [0.5]}

# Peak, restored time, hours and restored_by of each event (D-131). A missing slot inside an
# event is a gap (48005, 48041), flagged readings and empty slots never count (48013, 48021,
# 48039), and the search stops at the county's next event (48039, 48045).
EXPECTED_T90 = {
    "48001": [("00:30", "01:00", 0.5, "no_reading")],
    "48005": [("02:00", "03:30", 1.5, "no_reading")],
    "48011": [("02:00", "02:15", 0.25, "low_reading"), ("02:30", "02:45", 0.25, "no_reading")],
    "48013": [("02:00", "02:45", 0.75, "no_reading")],
    "48015": [("11:00", "14:15", 3.25, "no_reading")],
    "48021": [("06:00", "07:45", 1.75, "no_reading")],
    "48035": [("16:30", "23:00", 6.5, "no_reading")],
    "48039": [("17:00", None, None, None), ("18:30", "18:45", 0.25, "no_reading")],
    "48041": [("19:00", "21:00", 2.0, "no_reading")],
    "48043": [("20:00", "21:00", 1.0, "low_reading")],
    "48045": [("21:00", None, None, None), ("22:30", "22:45", 0.25, "no_reading")],
}
# Where the search stopped for the events that never reach T90.
EXPECTED_SEARCH_END = {"48039-202403011700": "18:30", "48045-202403012100": "22:30"}

EXPECTED_THRESHOLDS = {
    "01001": 100,
    "48001": 500,
    "48003": 100,
    "48031": 100,
    "48033": 100,
    "02063": 100,
    "72127": 2000,
}

# fips: ranking_eligible, peak_out_per_1000, customer_hours_per_1000
EXPECTED_RANKING = {
    "48001": (True, 2.505, 1.251),
    "48031": (True, 1000.0, 450.0),
    "48033": (False, 625.0, 156.25),
    "02063": (False, None, None),
    "72127": (False, 6.25, 1.563),
}

# fips: flat_reading_hours. An unchanged value stays one run across bridged gaps, feed gaps and
# skipped flagged readings, because only qualifying readings are compared.
EXPECTED_FLAT = {
    "48001": 0.25,
    "48005": 1.5,
    "48015": 3.25,
    "48025": 0.25,
    "48029": 0.75,
    "48047": 1.0,
    "48035": 6.25,
}


def slot_times() -> list[str]:
    return [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 15, 30, 45)]


def load_synthetic_silver(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {SCHEMA}.silver_outages (
            fips_code VARCHAR, county VARCHAR, state VARCHAR, state_abbr VARCHAR,
            census_region VARCHAR, census_division VARCHAR, fema_region INTEGER,
            pr_region VARCHAR, reading_time TIMESTAMP, customers_out INTEGER,
            total_customers INTEGER, year INTEGER, source_file VARCHAR,
            is_dropout BOOLEAN, is_spike BOOLEAN, is_implausible BOOLEAN, is_plateau BOOLEAN,
            is_overcount BOOLEAN
        )
        """
    )
    filler = [("01001", t, 0, None) for t in slot_times() if not FEED_GAP[0] <= t <= FEED_GAP[1]]
    rows = []
    for fips, t, value, flag in filler + READINGS:
        county, state, abbr, region, fema, customers = COUNTIES[fips]
        flags = [
            flag == name
            for name in ("is_dropout", "is_spike", "is_implausible", "is_plateau", "is_overcount")
        ]
        rows.append(
            (
                fips,
                county,
                state,
                abbr,
                region,
                region,
                fema,
                county if abbr == "PR" else None,
                f"{DAY} {t}:00",
                value,
                customers,
                2024,
                "synthetic.csv",
                *flags,
            )
        )
    placeholders = ", ".join("?" for _ in rows[0])
    con.executemany(f"INSERT INTO {SCHEMA}.silver_outages VALUES ({placeholders})", rows)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {SCHEMA}.silver_empty_slots (
            fips_code VARCHAR, state_abbr VARCHAR, reading_time TIMESTAMP, year INTEGER,
            source_file VARCHAR
        )
        """
    )
    con.executemany(
        f"INSERT INTO {SCHEMA}.silver_empty_slots VALUES (?, ?, ?, 2024, 'synthetic.csv')",
        [(fips, COUNTIES[fips][2], f"{DAY} {t}:00") for fips, t in EMPTY_SLOTS],
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {SCHEMA}.dim_county_customers (
            fips_code VARCHAR, customers INTEGER, denominator_source VARCHAR, has_denominator BOOLEAN
        )
        """
    )
    con.executemany(
        f"INSERT INTO {SCHEMA}.dim_county_customers VALUES (?, ?, ?, ?)",
        [
            (fips, c[5], "synthetic" if c[5] else "none", c[5] is not None)
            for fips, c in COUNTIES.items()
        ],
    )


def check_collection_runs(con: duckdb.DuckDBPyConnection) -> list[str]:
    failures = []
    slots, gaps, max_run, gap_with_run, reporting_in_gap = con.execute(
        f"""
        SELECT COUNT(*), COUNT_IF(is_feed_gap), MAX(run_index),
               COUNT_IF(is_feed_gap AND run_index IS NOT NULL),
               SUM(counties_reporting) FILTER (WHERE is_feed_gap)
        FROM {SCHEMA}.gold_collection_runs
        """
    ).fetchone()
    if (slots, gaps, max_run, gap_with_run, reporting_in_gap) != (96, 8, 88, 0, 0):
        failures.append(
            f"collection runs: {slots} slots, {gaps} gaps, max run_index {max_run}, "
            f"{gap_with_run} gap slots with a run_index, {reporting_in_gap} readings in gaps"
        )
    after_gap = con.execute(
        f"SELECT run_index FROM {SCHEMA}.gold_collection_runs WHERE slot_time = '{DAY} 14:00:00'"
    ).fetchone()[0]
    if after_gap != 49:
        failures.append(f"run_index after the feed gap is {after_gap}, expected 49")
    return failures


def check_restoration(con: duckdb.DuckDBPyConnection) -> list[str]:
    failures = []
    rows = con.execute(
        f"""
        SELECT e.fips_code, e.event_id, r.event_id IS NULL, strftime(r.peak_at, '%H:%M'),
               strftime(r.restored_at, '%H:%M'), r.t90_hours, r.restored_by, r.t90_reached,
               strftime(r.search_end, '%H:%M')
        FROM {SCHEMA}.gold_outage_events AS e
        LEFT JOIN {SCHEMA}.gold_event_restoration AS r
            ON e.event_id = r.event_id
        ORDER BY e.fips_code, e.event_start
        """
    ).fetchall()
    actual: dict[str, list[tuple]] = {}
    for fips, event_id, missing, peak, restored, hours, by, reached, search_end in rows:
        if missing:
            failures.append(f"event {event_id} has no restoration row")
            continue
        if reached != (restored is not None):
            failures.append(f"event {event_id}: t90_reached {reached} with restored_at {restored}")
        if event_id in EXPECTED_SEARCH_END and search_end != EXPECTED_SEARCH_END[event_id]:
            failures.append(f"event {event_id}: search_end {search_end}")
        actual.setdefault(fips, []).append((peak, restored, hours, by))
    for fips, want in EXPECTED_T90.items():
        if actual.get(fips) != want:
            failures.append(
                f"T90 {fips} {COUNTIES[fips][0]}: got {actual.get(fips)}, expected {want}"
            )
    return failures


def run_synthetic(cfg: dict) -> bool:
    print("== Synthetic tests ==")
    test_cfg = copy.deepcopy(cfg)
    test_cfg["eaglei"]["events"]["threshold_share"] = TEST_SHARE
    test_cfg["eaglei"]["events"]["min_customers"] = TEST_FLOOR
    test_cfg["eaglei"]["events"]["max_bridged_empty_hours"] = TEST_EMPTY_HOURS
    con = connect(test_cfg, None)
    load_synthetic_silver(con)
    run_gold(con, test_cfg)

    failures = check_collection_runs(con)

    thresholds = dict(
        con.execute(
            f"SELECT fips_code, event_threshold FROM {SCHEMA}.gold_event_thresholds"
        ).fetchall()
    )
    for fips, want in EXPECTED_THRESHOLDS.items():
        if thresholds.get(fips) != want:
            failures.append(f"threshold {fips}: {thresholds.get(fips)}, expected {want}")

    rows = con.execute(
        f"""
        SELECT fips_code, strftime(event_start, '%H:%M'), strftime(event_end, '%H:%M'),
               duration_hours, peak_customers_out, customer_hours_lost, customer_hours_lost_raw,
               spans_feed_gap, spans_dropout, implausible_readings
        FROM {SCHEMA}.gold_outage_events
        ORDER BY fips_code, event_start
        """
    ).fetchall()
    actual: dict[str, list[tuple]] = {}
    for row in rows:
        actual.setdefault(row[0], []).append(tuple(row[1:]))
    for fips in sorted(set(actual) | set(EXPECTED_EVENTS)):
        got, want = actual.get(fips, []), EXPECTED_EVENTS.get(fips, [])
        if got != want:
            failures.append(f"{fips} {COUNTIES[fips][0]}: got {got}, expected {want}")

    ranking = {
        r[0]: tuple(r[1:])
        for r in con.execute(
            f"""
            SELECT fips_code, ranking_eligible, peak_out_per_1000, customer_hours_per_1000
            FROM {SCHEMA}.gold_outage_events
            """
        ).fetchall()
    }
    for fips, want in EXPECTED_RANKING.items():
        if ranking.get(fips) != want:
            failures.append(
                f"ranking {fips} {COUNTIES[fips][0]}: {ranking.get(fips)}, expected {want}"
            )

    flat = dict(
        con.execute(
            f"SELECT fips_code, flat_reading_hours FROM {SCHEMA}.gold_outage_events"
        ).fetchall()
    )
    for fips, want in EXPECTED_FLAT.items():
        if flat.get(fips) != want:
            failures.append(
                f"flat hours {fips} {COUNTIES[fips][0]}: {flat.get(fips)}, expected {want}"
            )

    empty_hours: dict[str, list[float]] = {}
    for fips, hours in con.execute(
        f"SELECT fips_code, empty_hours FROM {SCHEMA}.gold_outage_events ORDER BY fips_code, event_start"
    ).fetchall():
        empty_hours.setdefault(fips, []).append(hours)
    for fips, hours in empty_hours.items():
        want = EXPECTED_EMPTY_HOURS.get(fips, [0.0] * len(hours))
        if hours != want:
            failures.append(f"empty hours {fips} {COUNTIES[fips][0]}: {hours}, expected {want}")

    failures += check_restoration(con)

    event_id = con.execute(
        f"SELECT event_id FROM {SCHEMA}.gold_outage_events WHERE fips_code = '48005'"
    ).fetchone()[0]
    if event_id != "48005-202403010200":
        failures.append(f"event_id {event_id}, expected 48005-202403010200")
    pr_region = con.execute(
        f"SELECT pr_region FROM {SCHEMA}.gold_outage_events WHERE fips_code = '72127'"
    ).fetchone()[0]
    if pr_region != "San Juan":
        failures.append(f"pr_region {pr_region}, expected San Juan")

    if failures:
        print(f"  FAILED: {len(failures)} problems")
        for failure in failures:
            print(f"  - {failure}")
    else:
        events = sum(len(v) for v in EXPECTED_EVENTS.values())
        print(
            f"  passed: {len(EXPECTED_EVENTS)} counties, {events} events, "
            f"{len(EXPECTED_THRESHOLDS)} thresholds, {len(EXPECTED_FLAT)} flat runs, "
            f"T90 in {len(EXPECTED_T90)} counties and the collection runs as expected"
        )
    print()
    con.close()
    return not failures


def report(con: duckdb.DuckDBPyConnection, events_cfg: dict) -> None:
    floor = events_cfg["min_customers"]
    flat_hours = events_cfg["flat_reading_flag_hours"]
    print("Collection runs (D-038)")
    rows = con.execute(
        f"""
        SELECT year, COUNT(*), COUNT_IF(is_feed_gap), MAX(run_index)
        FROM {SCHEMA}.gold_collection_runs
        GROUP BY year
        ORDER BY year
        """
    ).fetchall()
    print_table(["year", "slots", "feed gap slots", "last run_index"], rows)

    print("Thresholds (D-039)")
    rows = con.execute(
        f"""
        SELECT ANY_VALUE(threshold_share), COUNT(*), COUNT_IF(event_threshold = {floor}),
               MAX(event_threshold)
        FROM {SCHEMA}.gold_event_thresholds
        WHERE fips_code <> '72000'
        """
    ).fetchall()
    print_table(["share", "counties", "at the floor", "largest threshold"], rows)

    print("Events per start year (D-040 to D-042)")
    rows = con.execute(
        f"""
        SELECT year, COUNT(*),
               ROUND(MEDIAN(duration_hours), 2),
               ROUND(QUANTILE_CONT(duration_hours, 0.95), 2),
               CAST(ROUND(SUM(customer_hours_lost)) AS BIGINT),
               CAST(ROUND(SUM(customer_hours_lost_raw - customer_hours_lost)) AS BIGINT),
               COUNT_IF(spans_feed_gap), COUNT_IF(spans_dropout), COUNT_IF(implausible_readings),
               COUNT_IF(NOT ranking_eligible), COUNT_IF(flat_reading_hours > {flat_hours})
        FROM {SCHEMA}.gold_outage_events
        GROUP BY year
        ORDER BY year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "events",
            "median h",
            "p95 h",
            "customer-hours",
            "removed by cap",
            "span feed gap",
            "span dropout",
            "implausible",
            "not rankable",
            f"flat > {flat_hours} h",
        ],
        rows,
    )

    print(f"Longest unchanged readings, possible frozen feeds (D-044, flag above {flat_hours} h)")
    rows = con.execute(
        f"""
        SELECT county, state_abbr, strftime(event_start, '%Y-%m-%d %H:%M'),
               ROUND(duration_hours, 1), ROUND(flat_reading_hours, 1), peak_customers_out
        FROM {SCHEMA}.gold_outage_events
        ORDER BY flat_reading_hours DESC
        LIMIT 8
        """
    ).fetchall()
    print_table(
        ["county", "state", "start", "event h", "flat h", "peak"],
        rows,
    )

    print("10 largest events by customer-hours lost (UTC)")
    rows = con.execute(
        f"""
        SELECT county, state_abbr, strftime(event_start, '%Y-%m-%d %H:%M'),
               strftime(event_end, '%Y-%m-%d %H:%M'), ROUND(duration_hours, 1),
               peak_customers_out, CAST(ROUND(customer_hours_lost) AS BIGINT),
               ROUND(customer_hours_per_1000), ranking_eligible
        FROM {SCHEMA}.gold_outage_events
        ORDER BY customer_hours_lost DESC
        LIMIT 10
        """
    ).fetchall()
    print_table(
        [
            "county",
            "state",
            "start",
            "end",
            "hours",
            "peak",
            "customer-hours",
            "per 1,000",
            "rankable",
        ],
        rows,
    )


def run_real(cfg: dict) -> int:
    database = silver_database(cfg)
    if not database.exists():
        print(
            f"{database.relative_to(PROJECT_ROOT).as_posix()} is missing. "
            "Build it with: uv run python scripts/test_silver_duckdb.py --all-years"
        )
        return 1
    share = cfg["eaglei"]["events"]["threshold_share"]
    print(f"== Silver test database, share {share:.2%} ==")
    con = connect(cfg, database)
    run_gold(con, cfg, verbose=True)
    print()
    report(con, cfg["eaglei"]["events"])
    con.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--real",
        action="store_true",
        help="also build gold on the kept silver test database",
    )
    args = parser.parse_args()
    cfg = load_config()
    if not run_synthetic(cfg):
        return 1
    if args.real:
        return run_real(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
