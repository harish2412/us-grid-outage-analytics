"""Run sql/databricks/05_gold_storms_reliability.sql in DuckDB and check what it builds.

Two runs, in order:
  1. Synthetic inputs with a known expected result for every rule (always run first).
  2. With --real, the tables kept in data/raw/_duckdb_tmp/silver_test.duckdb, with the settings in
     config/pipeline.yml. Build them first with test_silver_duckdb.py --all-years,
     test_gold_events_duckdb.py --real and test_sources_duckdb.py --real.

DuckDB stands in for Databricks. unix_seconds becomes a macro over epoch.

Usage:
    uv run python scripts/test_gold_storms_reliability_duckdb.py
    uv run python scripts/test_gold_storms_reliability_duckdb.py --real
"""

from __future__ import annotations

import argparse
import copy
import math
import sys
import time
from datetime import datetime, timedelta

import duckdb
import quality
from sql_params import PROJECT_ROOT, load_config, render_sql, split_statements
from test_gold_events_duckdb import silver_database
from test_silver_duckdb import SCHEMA, connect, load_reference_bronze, print_table
from test_sources_duckdb import compare

GOLD_SQL = PROJECT_ROOT / "sql" / "databricks" / "05_gold_storms_reliability.sql"
DUCKDB_SHIMS = [
    "CREATE OR REPLACE TEMP MACRO unix_seconds(ts) AS CAST(epoch(ts) AS BIGINT)",
]
TS = "%Y-%m-%d %H:%M"
MAJOR = "Loss of electric service to more than 50,000 customers for 1 hour or more"
NOAA_FILE = "StormEvents_details-ftp_v1.0_d{year}_c20261119.csv.gz"


def run_gold_storms(con: duckdb.DuckDBPyConnection, cfg: dict, verbose: bool = False) -> None:
    for shim in DUCKDB_SHIMS:
        con.execute(shim)
    for stmt in split_statements(render_sql(GOLD_SQL, cfg)):
        started = time.perf_counter()
        con.execute(stmt)
        if verbose:
            print(f"  {time.perf_counter() - started:6.1f}s  {' '.join(stmt.split())[:80]}")


def run_footnotes(con: duckdb.DuckDBPyConnection, cfg: dict) -> str:
    """Write the D-076 footnote counts the way a quality run does and return its run time."""
    run_started_at = quality.run_timestamp()
    checks = quality.sections(cfg, run_started_at)
    for stmt in checks["setup"] + checks["footnotes"]:
        con.execute(stmt)
    return run_started_at


def footnote_filter(run_started_at: str) -> str:
    return f"run_started_at = TIMESTAMP '{run_started_at}' AND check_type = 'footnote'"


# The synthetic run pins its own settings, so tuning config never breaks it.
TEST_MATCH = {
    "lead_hours": 0,
    "lag_hours": 1,
    "severity_order": [
        "Hurricane (Typhoon)",
        "Thunderstorm Wind",
        "High Wind",
        "Tornado",
        "Flash Flood",
        "Heavy Rain",
        "Hail",
    ],
    "no_timing_signal": ["Drought"],
    "no_grid_damage": ["Funnel Cloud"],
}
TEST_OE417 = {"min_eaglei_customers": 50000, "tolerance_days": 1}

# fips: county, state, state_abbr, census_region, fema_region, customers (None for no denominator)
COUNTIES = {
    "48001": ("Severity beats overlap", "Texas", "TX", "South", 6, 100000),
    "48003": ("Larger overlap wins", "Texas", "TX", "South", 6, 100000),
    "48005": ("Lower storm id wins a tie", "Texas", "TX", "South", 6, 100000),
    "48007": ("Starts 30 minutes after the storm", "Texas", "TX", "South", 6, 100000),
    "48009": ("Starts 75 minutes after the storm", "Texas", "TX", "South", 6, 100000),
    "48011": ("Storm begins at the event end", "Texas", "TX", "South", 6, 100000),
    "48013": ("Left-out types only", "Texas", "TX", "South", 6, 100000),
    "48015": ("Storm row not covered", "Texas", "TX", "South", 6, 100000),
    "48017": ("Type in no list", "Texas", "TX", "South", 6, 100000),
    "48201": ("Large day without OE-417", "Texas", "TX", "South", 6, 1800000),
    "13001": ("Tie A", "Georgia", "GA", "South", 4, 10000),
    "13003": ("Tie B", "Georgia", "GA", "South", 4, 20000),
    "13005": ("Top", "Georgia", "GA", "South", 4, 2000),
    "13007": ("No event", "Georgia", "GA", "South", 4, 5000),
    "13009": ("Under 1,000 customers", "Georgia", "GA", "South", 4, 800),
    "13011": ("No denominator", "Georgia", "GA", "South", 4, None),
    "13013": ("Reports in 2024 only", "Georgia", "GA", "South", 4, 3000),
    "72127": ("San Juan", "Puerto Rico", "PR", "Territory", 2, 600000),
    "72013": ("Arecibo", "Puerto Rico", "PR", "Territory", 2, 400000),
    "72031": ("Carolina", "Puerto Rico", "PR", "Territory", 2, 150000),
    "12103": ("Two events one day", "Florida", "FL", "South", 4, 500000),
    "12057": ("Same day", "Florida", "FL", "South", 4, 600000),
    "37021": ("Day after OE-417", "North Carolina", "NC", "South", 4, 150000),
    "45045": ("Multi-state incident", "South Carolina", "SC", "South", 4, 300000),
    "22071": ("Two days after OE-417", "Louisiana", "LA", "South", 6, 200000),
    "22033": ("Peak above denominator", "Louisiana", "LA", "South", 6, 30000),
    "28049": ("Just under the size", "Mississippi", "MS", "South", 4, 100000),
    "13015": ("Reports every year", "Georgia", "GA", "South", 4, 4000),
    "09003": ("Old county before the switch", "Connecticut", "CT", "Northeast", 1, 300000),
    "09110": ("Region after the switch", "Connecticut", "CT", "Northeast", 1, 600000),
}
# Smaller than the three regions added up, so the island cap binds.
PR_ISLAND = 900000
PR_THRESHOLDS = {"72127": 1200, "72013": 800, "72031": 300}

# Events: county, start, end (UTC, exclusive), peak, customer-hours. None means peak times hours,
# capped at the denominator.
EVENTS = [
    ("48001", "2024-05-01 10:00", "2024-05-01 14:00", 1000, None),
    ("48003", "2024-05-01 10:00", "2024-05-01 14:00", 1000, None),
    ("48005", "2024-05-01 10:00", "2024-05-01 12:00", 1000, None),
    ("48007", "2024-05-01 10:30", "2024-05-01 11:00", 1000, None),
    ("48009", "2024-05-01 11:15", "2024-05-01 12:00", 1000, None),
    ("48011", "2024-05-01 10:00", "2024-05-01 11:00", 1000, None),
    ("48013", "2024-05-01 10:00", "2024-05-01 12:00", 1000, None),
    ("48015", "2024-05-01 10:00", "2024-05-01 12:00", 1000, None),
    ("48017", "2024-05-01 10:00", "2024-05-01 12:00", 1000, None),
    ("72127", "2022-09-18 10:00", "2022-09-18 20:00", 5000, None),
    ("72031", "2022-09-18 11:00", "2022-09-18 15:00", 3000, None),
    # Crosses New Year, so all four readings count in 2022.
    ("72127", "2022-12-31 23:30", "2023-01-01 00:30", 10000, None),
    # Only qualifying readings count, so the hours are (600,000 capped + 2,000) and
    # (350,000 + 1,000) times 0.25 h.
    ("72127", "2023-06-01 10:00", "2023-06-01 10:45", 700000, 150500.0),
    ("72013", "2023-06-01 10:00", "2023-06-01 10:45", 350000, 87750.0),
    ("72127", "2024-09-01 10:00", "2024-09-01 12:00", 4000, None),
    ("13001", "2023-04-01 10:00", "2023-04-01 15:00", 1000, None),
    ("13003", "2023-04-01 10:00", "2023-04-01 15:00", 2000, None),
    ("13005", "2023-04-01 10:00", "2023-04-01 13:00", 1000, None),
    ("13009", "2023-04-01 10:00", "2023-04-01 12:30", 800, None),
    ("13011", "2023-04-01 10:00", "2023-04-01 14:00", 100, None),
    ("12103", "2024-10-10 00:00", "2024-10-10 06:00", 300000, None),
    ("12103", "2024-10-10 12:00", "2024-10-10 14:00", 50000, None),
    ("12057", "2024-10-10 01:00", "2024-10-10 05:00", 200000, None),
    ("37021", "2024-09-28 03:00", "2024-09-28 09:00", 80000, None),
    ("45045", "2024-09-27 08:00", "2024-09-27 20:00", 270000, None),
    ("22071", "2024-08-01 06:00", "2024-08-01 08:00", 5000, None),
    ("22071", "2024-08-03 06:00", "2024-08-03 10:00", 60000, None),
    ("22033", "2024-08-03 07:00", "2024-08-03 09:00", 45000, None),
    ("28049", "2024-07-01 10:00", "2024-07-01 12:00", 49999, None),
    ("48201", "2024-05-16 00:00", "2024-05-16 10:00", 500000, None),
    # Both Connecticut rows of the switch year stay out of the ranks and the cohort (D-105).
    ("09003", "2025-03-01 10:00", "2025-03-01 12:00", 1000, None),
    ("09110", "2025-07-01 10:00", "2025-07-01 12:00", 2000, None),
]
# Events with bridged empty slots (D-104): event id, empty hours.
EMPTY_HOURS = {"48201-202405160000": 1.5}


def every_slot(fips: str, start: str, end: str, value: int) -> list[tuple]:
    t, stop = datetime.strptime(start, TS), datetime.strptime(end, TS)
    rows = []
    while t < stop:
        rows.append((fips, t.strftime(TS), value, None))
        t += timedelta(minutes=15)
    return rows


# Puerto Rico readings: county, time, customers_out, flag. Other counties get one reading at
# each event start, which is all the county tables need.
PR_READINGS = [
    *every_slot("72127", "2022-09-18 10:00", "2022-09-18 20:00", 5000),
    *every_slot("72031", "2022-09-18 11:00", "2022-09-18 15:00", 3000),
    *every_slot("72127", "2022-12-31 23:30", "2023-01-01 00:30", 10000),
    ("72127", "2023-06-01 10:00", 700000, None),
    ("72127", "2023-06-01 10:15", 1000, None),
    ("72127", "2023-06-01 10:30", 2000, None),
    ("72013", "2023-06-01 10:00", 350000, None),
    ("72013", "2023-06-01 10:15", 50000, "is_dropout"),
    ("72013", "2023-06-01 10:30", 1000, None),
    *every_slot("72127", "2024-09-01 10:00", "2024-09-01 12:00", 4000),
]
ZERO_READINGS = [
    ("13007", "2023-03-01 00:00", 0, None),
    ("13013", "2024-03-01 00:00", 0, None),
    ("13015", "2022-03-01 00:00", 0, None),
    ("13015", "2023-03-01 00:00", 0, None),
    ("13015", "2024-03-01 00:00", 0, None),
    ("13015", "2025-03-01 00:00", 0, None),
]

# Storms: event id, type, begin and end (UTC), eaglei_fips, eaglei_fips_alt, approximate,
# covered, NOAA file year. Episode ids are the event id plus 1000.
STORMS = [
    (101, "Flash Flood", "2024-05-01 09:00", "2024-05-01 14:00", "48001", None, False, True, 2024),
    (
        102,
        "Thunderstorm Wind",
        "2024-05-01 12:00",
        "2024-05-01 12:00",
        "48001",
        None,
        False,
        True,
        2024,
    ),
    (103, "High Wind", "2024-05-01 10:00", "2024-05-01 11:00", "48003", None, False, True, 2024),
    (104, "High Wind", "2024-05-01 11:00", "2024-05-01 13:30", "48003", None, False, True, 2024),
    (106, "Tornado", "2024-05-01 10:30", "2024-05-01 10:30", "48005", None, False, True, 2024),
    (105, "Tornado", "2024-05-01 10:30", "2024-05-01 10:30", "48005", None, False, True, 2024),
    (107, "Hail", "2024-05-01 09:50", "2024-05-01 10:00", "48007", None, False, True, 2024),
    (108, "Hail", "2024-05-01 09:50", "2024-05-01 10:00", "48009", None, False, True, 2024),
    (
        109,
        "Thunderstorm Wind",
        "2024-05-01 11:00",
        "2024-05-01 11:20",
        "48011",
        None,
        False,
        True,
        2024,
    ),
    (110, "Drought", "2024-04-01 00:00", "2024-06-30 23:59", "48013", None, False, True, 2024),
    (111, "Funnel Cloud", "2024-05-01 10:30", "2024-05-01 10:30", "48013", None, False, True, 2024),
    (
        112,
        "Thunderstorm Wind",
        "2024-05-01 10:30",
        "2024-05-01 10:30",
        "48015",
        None,
        False,
        False,
        2024,
    ),
    (113, "Marine Hail", "2024-05-01 10:30", "2024-05-01 10:30", "48017", None, False, True, 2024),
    # Two municipios of the San Juan region: one storm, one candidate per region.
    (
        114,
        "Flash Flood",
        "2022-09-18 08:00",
        "2022-09-18 18:00",
        "72127",
        "72031",
        True,
        True,
        2022,
    ),
    (
        114,
        "Flash Flood",
        "2022-09-18 08:00",
        "2022-09-18 18:00",
        "72127",
        "72031",
        True,
        True,
        2022,
    ),
    (115, "Heavy Rain", "2024-09-01 09:00", "2024-09-01 11:00", "72127", None, False, True, 2024),
    (
        116,
        "Thunderstorm Wind",
        "2022-06-01 10:00",
        "2022-06-01 10:30",
        "31087",
        None,
        False,
        False,
        2022,
    ),
    (
        117,
        "Thunderstorm Wind",
        "2025-07-01 09:00",
        "2025-07-01 11:00",
        "09110",
        None,
        True,
        True,
        2025,
    ),
]
# Excluded NOAA events: event id, reason, file year.
EXCLUDED = [
    (9001, "marine_zone", 2024),
    (9002, "marine_zone", 2024),
    (9003, "outside_eaglei_area", 2022),
    (9004, "zone_not_found", 2024),
]

# EIA-861: year, utility, standard, customers, band, SAIDI with, SAIFI with, SAIDI without,
# SAIFI without (with and without major event days).
UTILITIES = [
    (2024, 1, "IEEE", 5000, "Under 10k", 300.0, 2.0, 200.0, 1.0),
    (2024, 2, "IEEE", 6000, "Under 10k", 150.0, 3.0, 100.0, 2.0),
    (2024, 3, "IEEE", 7000, "Under 10k", 300.0, 1.0, None, 0.5),
    (2024, 4, "IEEE", 8000, "Under 10k", None, 1.5, 50.0, None),
    (2024, 5, "Other", 9000, "Under 10k", 500.0, 5.0, 400.0, 4.0),
    (2024, 6, "IEEE", 50000, "10k to 100k", 100.0, 1.0, 80.0, 0.8),
    (2024, 7, "IEEE", None, None, 999.0, 9.0, 999.0, 9.0),
    (2023, 8, "IEEE", 4000, "Under 10k", 50.0, 0.5, 40.0, 0.4),
]
BAND_RANKS = {"Under 10k": 1, "10k to 100k": 2}

# OE-417 rows, one per incident and state: incident, year, start UTC, state, states named,
# alert criteria, customers.
OE417 = [
    ("2024-0100", 2024, "2024-10-10 02:00", "FL", 1, MAJOR, 400000),
    ("2024-0101", 2024, "2024-10-10 20:00", "FL", 1, MAJOR.upper(), 150000),
    ("2024-0090", 2024, "2024-09-27 12:00", "NC", 2, MAJOR, 169012),
    ("2024-0090", 2024, "2024-09-27 12:00", "SC", 2, MAJOR, 169012),
    ("2024-0080", 2024, "2024-08-01 23:30", "LA", 1, MAJOR, 120000),
    (
        "2024-0010",
        2024,
        "2024-01-10 10:00",
        "SC",
        1,
        "Public appeal to reduce the use of electricity",
        60000,
    ),
    ("2024-0011", 2024, None, None, 0, MAJOR, 70000),
    ("2024-0012", 2024, None, "OK", 1, MAJOR, 80000),
]

# event_id: storm type, severity rank, storm id, episode id, overlap hours, candidates,
# approximate. Every other event must be unmatched.
UNMATCHED = ("unmatched", None, None, None, None, 0, False)
EXPECTED_MATCHES = {
    "48001-202405011000": ("Thunderstorm Wind", 2, 102, 1102, 1.0, 2, False),
    "48003-202405011000": ("High Wind", 3, 104, 1104, 3.0, 2, False),
    "48005-202405011000": ("Tornado", 4, 105, 1105, 1.0, 2, False),
    "48007-202405011030": ("Hail", 7, 107, 1107, 0.5, 1, False),
    "48009-202405011115": UNMATCHED,
    "48011-202405011000": UNMATCHED,
    "48013-202405011000": UNMATCHED,
    "48015-202405011000": UNMATCHED,
    "48017-202405011000": UNMATCHED,
    "72127-202209181000": ("Flash Flood", 5, 114, 1114, 9.0, 1, True),
    "72031-202209181100": ("Flash Flood", 5, 114, 1114, 4.0, 1, True),
    "72127-202409011000": ("Heavy Rain", 6, 115, 1115, 2.0, 1, False),
    "09003-202503011000": UNMATCHED,
    "09110-202507011000": ("Thunderstorm Wind", 2, 117, 1117, 2.0, 1, True),
}
MATCHED_EVENTS = 8

# (year, fips): events, customer-hours, customers, per 1,000, rankable, rank.
EXPECTED_COUNTY = {
    (2023, "13005"): (1, 3000.0, 2000, 1500.0, True, 1),
    (2023, "13001"): (1, 5000.0, 10000, 500.0, True, 2),
    (2023, "13003"): (1, 10000.0, 20000, 500.0, True, 2),
    (2023, "13007"): (0, 0.0, 5000, 0.0, True, 4),
    (2023, "13009"): (1, 2000.0, 800, 2500.0, False, None),
    (2023, "13011"): (1, 400.0, None, None, False, None),
    (2024, "13013"): (0, 0.0, 3000, 0.0, True, 18),
    (2022, "72127"): (2, 60000.0, 600000, 100.0, False, None),
    (2023, "72127"): (1, 150500.0, 600000, 250.833, False, None),
    (2024, "72127"): (1, 8000.0, 600000, 13.333, False, None),
    (2022, "72031"): (1, 12000.0, 150000, 80.0, False, None),
    (2023, "72013"): (1, 87750.0, 400000, 219.375, False, None),
    (2022, "13015"): (0, 0.0, 4000, 0.0, True, 1),
    (2023, "13015"): (0, 0.0, 4000, 0.0, True, 4),
    (2024, "13015"): (0, 0.0, 4000, 0.0, True, 18),
    (2025, "13015"): (0, 0.0, 4000, 0.0, True, 1),
    (2025, "09003"): (1, 2000.0, 300000, 6.667, False, None),
    (2025, "09110"): (1, 4000.0, 600000, 6.667, False, None),
}
# (year, fips): geography_change, in_fixed_cohort, for every row with either set. 13015 is the
# only county that reports in all four years.
EXPECTED_GEOGRAPHY = {
    (2022, "13015"): (None, True),
    (2023, "13015"): (None, True),
    (2024, "13015"): (None, True),
    (2025, "13015"): (None, True),
    (2025, "09003"): ("superseded", False),
    (2025, "09110"): ("replacement", False),
}
# (year, county_set): counties reporting, with a denominator, customers, events, customer-hours,
# per 1,000. Connecticut adds the old county's events but counts its customers once.
EXPECTED_YEAR_TOTALS = {
    (2022, "fixed_cohort"): (1, 1, 4000, 0, 0.0, 0.0),
    (2023, "fixed_cohort"): (1, 1, 4000, 0, 0.0, 0.0),
    (2024, "fixed_cohort"): (1, 1, 4000, 0, 0.0, 0.0),
    (2025, "fixed_cohort"): (1, 1, 4000, 0, 0.0, 0.0),
    (2025, "all_counties"): (3, 3, 604000, 2, 6000.0, 9.934),
}

# (year, state): counties reporting, with a denominator, events, customers, customer-hours,
# per 1,000, rank. Georgia leaves out 13011 (no denominator) and, in 2023, 13013 (not
# reporting). Puerto Rico caps each slot at the island total. In 2023 the 10:00 slot adds up
# to 1,050,000 and counts 900,000. The 10:30 slot adds 3,000. The below-threshold and dropout
# readings at 10:15 count nothing.
EXPECTED_STATE = {
    (2023, "GA"): (7, 6, 5, 41800, 20000.0, 478.469, 1),
    (2024, "GA"): (2, 2, 0, 7000, 0.0, 0.0, 8),
    (2025, "CT"): (2, 2, 2, 600000, 6000.0, 10.0, 1),
    (2022, "PR"): (2, 2, 3, 900000, 72000.0, 80.0, 1),
    (2023, "PR"): (2, 2, 2, 900000, 225750.0, 250.833, 2),
    (2024, "PR"): (1, 1, 1, 900000, 8000.0, 8.889, 7),
}
EXPECTED_STATES_2024 = [
    ("SC", 10800.0, 1),
    ("NC", 3200.0, 2),
    ("FL", 2454.545, 3),
    ("TX", 1858.611, 4),
    ("LA", 1347.826, 5),
    ("MS", 999.98, 6),
    ("PR", 8.889, 7),
    ("GA", 0.0, 8),
]

# (year, utility): SAIDI with, SAIFI with, SAIDI without, SAIFI without ranks. Ties share a
# rank, and a missing value gets no rank and moves no other rank.
EXPECTED_UTILITY_RANKS = {
    (2024, 1): (1, 2, 1, 2),
    (2024, 2): (3, 1, 2, 1),
    (2024, 3): (1, 4, None, 3),
    (2024, 4): (None, 3, 3, None),
    (2024, 5): (1, 1, 1, 1),
    (2024, 6): (1, 1, 1, 1),
    (2024, 7): (None, None, None, None),
    (2023, 8): (1, 1, 1, 1),
}

# (state, UTC date): OE-417 incidents, first incident, largest customer count, states named,
# EAGLE-I events, EAGLE-I customers, largest event, OE-417 major, EAGLE-I large, confirmed by
# EAGLE-I, reported in OE-417, agreement. The non-major SC incident, the incidents with no state
# or no start and the MS day just under 50,000 have no row.
EXPECTED_OE417_CHECK = {
    ("FL", "2024-10-10"): (
        2,
        "2024-0100",
        400000,
        1,
        3,
        500000,
        "12103-202410100000",
        True,
        True,
        True,
        True,
        "both",
    ),
    ("NC", "2024-09-27"): (
        1,
        "2024-0090",
        169012,
        2,
        None,
        None,
        None,
        True,
        False,
        True,
        None,
        "both",
    ),
    ("NC", "2024-09-28"): (
        None,
        None,
        None,
        None,
        1,
        80000,
        "37021-202409280300",
        False,
        True,
        None,
        True,
        "both",
    ),
    ("SC", "2024-09-27"): (
        1,
        "2024-0090",
        169012,
        2,
        1,
        270000,
        "45045-202409270800",
        True,
        True,
        True,
        True,
        "both",
    ),
    ("LA", "2024-08-01"): (
        1,
        "2024-0080",
        120000,
        1,
        1,
        5000,
        "22071-202408010600",
        True,
        False,
        False,
        None,
        "oe417_only",
    ),
    ("LA", "2024-08-03"): (
        None,
        None,
        None,
        None,
        2,
        90000,
        "22071-202408030600",
        False,
        True,
        None,
        False,
        "eaglei_only",
    ),
    ("TX", "2024-05-16"): (
        None,
        None,
        None,
        None,
        1,
        500000,
        "48201-202405160000",
        False,
        True,
        None,
        False,
        "eaglei_only",
    ),
    ("PR", "2023-06-01"): (
        None,
        None,
        None,
        None,
        2,
        900000,
        "72127-202306011000",
        False,
        True,
        None,
        False,
        "eaglei_only",
    ),
}

EXPECTED_QUALITY = {
    ("storm_events_marine_zone", 2022): 0,
    ("storm_events_marine_zone", 2024): 2,
    ("storm_events_outside_eaglei_area", 2022): 1,
    ("storm_events_outside_eaglei_area", 2024): 0,
    ("storm_events_zone_not_found", 2022): 0,
    ("storm_events_zone_not_found", 2024): 1,
    ("storm_rows_not_covered", 2022): 1,
    ("storm_rows_not_covered", 2024): 1,
    ("storm_rows_no_timing_signal", 2022): 0,
    ("storm_rows_no_timing_signal", 2024): 1,
    ("storm_rows_no_grid_damage", 2022): 0,
    ("storm_rows_no_grid_damage", 2024): 1,
    ("storm_rows_type_not_listed", 2022): 0,
    ("storm_rows_type_not_listed", 2024): 1,
    ("outage_events_matched_approximate", 2022): 2,
    ("outage_events_matched_approximate", 2023): 0,
    ("outage_events_matched_approximate", 2024): 0,
    ("outage_events_matched_approximate", 2025): 1,
    ("storm_events_marine_zone", 2025): 0,
    ("storm_events_outside_eaglei_area", 2025): 0,
    ("storm_events_zone_not_found", 2025): 0,
    ("storm_rows_not_covered", 2025): 0,
    ("storm_rows_no_timing_signal", 2025): 0,
    ("storm_rows_no_grid_damage", 2025): 0,
    ("storm_rows_type_not_listed", 2025): 0,
    ("outage_events_with_empty_slots", 2022): 0,
    ("outage_events_with_empty_slots", 2023): 0,
    ("outage_events_with_empty_slots", 2024): 1,
    ("outage_events_with_empty_slots", 2025): 0,
    ("county_rows_geography_change", 2022): 0,
    ("county_rows_geography_change", 2023): 0,
    ("county_rows_geography_change", 2024): 0,
    ("county_rows_geography_change", 2025): 2,
    ("fixed_cohort_counties", 2022): 1,
    ("fixed_cohort_counties", 2023): 1,
    ("fixed_cohort_counties", 2024): 1,
    ("fixed_cohort_counties", 2025): 1,
    ("oe417_major_incidents", 2024): 6,
    ("oe417_major_no_state", 2024): 1,
    ("oe417_major_no_start", 2024): 1,
}


def parse(value: str | None) -> datetime | None:
    return datetime.strptime(value, TS) if value else None


def event_id(fips: str, start: str) -> str:
    return f"{fips}-{start.replace('-', '').replace(' ', '').replace(':', '')}"


def load_table(con: duckdb.DuckDBPyConnection, table: str, columns: str, rows: list[tuple]) -> None:
    con.execute(f"CREATE OR REPLACE TABLE {SCHEMA}.{table} ({columns})")
    placeholders = ", ".join("?" for _ in rows[0])
    con.executemany(f"INSERT INTO {SCHEMA}.{table} VALUES ({placeholders})", rows)


def load_synthetic(con: duckdb.DuckDBPyConnection) -> None:
    events = []
    for fips, start, end, peak, hours in EVENTS:
        customers = COUNTIES[fips][5]
        if hours is None:
            duration = (parse(end) - parse(start)).total_seconds() / 3600
            hours = min(peak, customers or peak) * duration
        events.append(
            (
                event_id(fips, start),
                fips,
                COUNTIES[fips][2],
                int(start[:4]),
                parse(start),
                parse(end),
                peak,
                hours,
                customers,
                EMPTY_HOURS.get(event_id(fips, start), 0.0),
            )
        )
    load_table(
        con,
        "gold_outage_events",
        "event_id VARCHAR, fips_code VARCHAR, state_abbr VARCHAR, year INTEGER, "
        "event_start TIMESTAMP, event_end TIMESTAMP, peak_customers_out INTEGER, "
        "customer_hours_lost DOUBLE, county_customers INTEGER, empty_hours DOUBLE",
        events,
    )
    # The footnotes read T90 (D-131), which this synthetic run does not build.
    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.gold_event_restoration "
        "(event_id VARCHAR, year INTEGER, t90_reached BOOLEAN)"
    )
    load_reference_bronze(con, None)

    starts = [(fips, start, peak, None) for fips, start, _, peak, _ in EVENTS if fips[:2] != "72"]
    readings = []
    for fips, t, value, flag in starts + PR_READINGS + ZERO_READINGS:
        county, state, abbr, region, fema, _ = COUNTIES[fips]
        readings.append(
            (
                fips,
                county,
                state,
                abbr,
                region,
                fema,
                county if abbr == "PR" else None,
                parse(t),
                value,
                int(t[:4]),
                flag == "is_dropout",
                flag == "is_spike",
                flag == "is_implausible",
                flag == "is_plateau",
            )
        )
    load_table(
        con,
        "silver_outages",
        "fips_code VARCHAR, county VARCHAR, state VARCHAR, state_abbr VARCHAR, "
        "census_region VARCHAR, fema_region INTEGER, pr_region VARCHAR, reading_time TIMESTAMP, "
        "customers_out INTEGER, year INTEGER, is_dropout BOOLEAN, is_spike BOOLEAN, "
        "is_implausible BOOLEAN, is_plateau BOOLEAN",
        readings,
    )

    dim = [
        (fips, c[5], "synthetic" if c[5] else "none", c[5] is not None)
        for fips, c in COUNTIES.items()
    ]
    load_table(
        con,
        "dim_county_customers",
        "fips_code VARCHAR, customers INTEGER, denominator_source VARCHAR, has_denominator BOOLEAN",
        dim + [("72000", PR_ISLAND, "pr_island_2024", True)],
    )
    load_table(
        con,
        "gold_event_thresholds",
        "fips_code VARCHAR, event_threshold INTEGER",
        [(fips, PR_THRESHOLDS.get(fips, 100)) for fips in COUNTIES],
    )

    load_table(
        con,
        "silver_storm_events",
        "event_id BIGINT, episode_id BIGINT, event_type VARCHAR, begin_utc TIMESTAMP, "
        "end_utc TIMESTAMP, eaglei_fips VARCHAR, eaglei_fips_alt VARCHAR, "
        "eaglei_match_approximate BOOLEAN, eaglei_covered BOOLEAN, source_file VARCHAR",
        [
            (
                storm,
                storm + 1000,
                kind,
                parse(begin),
                parse(end),
                fips,
                alt,
                approximate,
                covered,
                NOAA_FILE.format(year=year),
            )
            for storm, kind, begin, end, fips, alt, approximate, covered, year in STORMS
        ],
    )
    load_table(
        con,
        "silver_storm_events_excluded",
        "event_id BIGINT, reason VARCHAR, source_file VARCHAR",
        [(storm, reason, NOAA_FILE.format(year=year)) for storm, reason, year in EXCLUDED],
    )

    load_table(
        con,
        "silver_utility_reliability",
        "year INTEGER, utility_number INTEGER, utility_name VARCHAR, state_abbr VARCHAR, "
        "ownership VARCHAR, reporting_standard VARCHAR, customers BIGINT, size_band VARCHAR, "
        "size_band_rank INTEGER, saidi_with_med DOUBLE, saifi_with_med DOUBLE, "
        "saidi_without_med DOUBLE, saifi_without_med DOUBLE",
        [
            (
                year,
                number,
                f"Utility {number}",
                "GA",
                "Cooperative",
                standard,
                customers,
                band,
                BAND_RANKS.get(band),
                *metrics,
            )
            for year, number, standard, customers, band, *metrics in UTILITIES
        ],
    )
    load_table(
        con,
        "silver_oe417",
        "incident_id VARCHAR, year INTEGER, start_utc TIMESTAMP, state_abbr VARCHAR, "
        "state_count INTEGER, alert_criteria VARCHAR, customers_affected BIGINT",
        [(i, year, parse(start), *rest) for i, year, start, *rest in OE417],
    )


def test_config(cfg: dict) -> dict:
    test_cfg = copy.deepcopy(cfg)
    test_cfg["sources"]["noaa_storms"]["match"].update(TEST_MATCH)
    test_cfg["sources"]["oe417"]["check"].update(TEST_OE417)
    test_cfg["eaglei"]["cleaning"]["ranking_min_customers"] = 1000
    return test_cfg


def run_synthetic(cfg: dict) -> bool:
    print("== Synthetic tests ==")
    test_cfg = test_config(cfg)
    con = connect(test_cfg, None)
    load_synthetic(con)
    run_gold_storms(con, test_cfg)
    run_started_at = run_footnotes(con, test_cfg)
    failures: list[str] = []

    rows = con.execute(
        f"""
        SELECT event_id, storm_event_type, severity_rank, storm_event_id, storm_episode_id,
               overlap_hours, candidate_storms, match_approximate
        FROM {SCHEMA}.gold_event_storm_match
        """
    ).fetchall()
    matches = {r[0]: r[1:] for r in rows}
    compare("match", {k: matches.get(k) for k in EXPECTED_MATCHES}, EXPECTED_MATCHES, failures)
    matched = sum(1 for m in matches.values() if m[0] != "unmatched")
    if (len(matches), matched) != (len(EVENTS), MATCHED_EVENTS):
        failures.append(
            f"match rows {len(matches)} with {matched} matched, expected {len(EVENTS)} "
            f"with {MATCHED_EVENTS}"
        )

    rows = con.execute(
        f"""
        SELECT year, fips_code, events, customer_hours_lost, customers, customer_hours_per_1000,
               ranking_eligible, rank_in_year
        FROM {SCHEMA}.gold_county_reliability
        """
    ).fetchall()
    counties = {(r[0], r[1]): r[2:] for r in rows}
    compare("county", {k: counties.get(k) for k in EXPECTED_COUNTY}, EXPECTED_COUNTY, failures)
    reporting = {(int(start[:4]), fips) for fips, start, *_ in EVENTS}
    reporting |= {(int(t[:4]), fips) for fips, t, *_ in PR_READINGS + ZERO_READINGS}
    if set(counties) != reporting:
        failures.append(
            f"county rows: missing {sorted(reporting - set(counties))}, "
            f"unexpected {sorted(set(counties) - reporting)}"
        )

    rows = con.execute(
        f"""
        SELECT year, fips_code, geography_change, in_fixed_cohort
        FROM {SCHEMA}.gold_county_reliability
        WHERE geography_change IS NOT NULL OR in_fixed_cohort
        """
    ).fetchall()
    compare("geography", {r[:2]: r[2:] for r in rows}, EXPECTED_GEOGRAPHY, failures)

    rows = con.execute(
        f"""
        SELECT year, county_set, counties_reporting, counties_with_denominator, customers, events,
               customer_hours_lost, customer_hours_per_1000
        FROM {SCHEMA}.gold_year_totals
        """
    ).fetchall()
    totals = {r[:2]: r[2:] for r in rows}
    compare(
        "year totals",
        {k: totals.get(k) for k in EXPECTED_YEAR_TOTALS},
        EXPECTED_YEAR_TOTALS,
        failures,
    )

    rows = con.execute(
        f"""
        SELECT year, state_abbr, counties_reporting, counties_with_denominator, events, customers,
               customer_hours_lost, customer_hours_per_1000, rank_in_year
        FROM {SCHEMA}.gold_state_reliability
        ORDER BY year, rank_in_year, state_abbr
        """
    ).fetchall()
    states = {(r[0], r[1]): r[2:] for r in rows}
    compare("state", {k: states.get(k) for k in EXPECTED_STATE}, EXPECTED_STATE, failures)
    ranked_2024 = [(r[1], r[7], r[8]) for r in rows if r[0] == 2024]
    if ranked_2024 != EXPECTED_STATES_2024:
        failures.append(f"state ranks 2024: {ranked_2024}, expected {EXPECTED_STATES_2024}")

    rows = con.execute(
        f"""
        SELECT year, utility_number, saidi_with_med_rank, saifi_with_med_rank,
               saidi_without_med_rank, saifi_without_med_rank
        FROM {SCHEMA}.gold_utility_reliability
        """
    ).fetchall()
    compare("utility", {r[:2]: r[2:] for r in rows}, EXPECTED_UTILITY_RANKS, failures)

    rows = con.execute(
        f"""
        SELECT state_abbr, CAST(outage_date AS VARCHAR), oe417_incidents, oe417_first_incident,
               oe417_max_customers, oe417_states_named, eaglei_events, eaglei_customers,
               eaglei_top_event_id, is_oe417_major, is_eaglei_large, confirmed_by_eaglei,
               reported_in_oe417, agreement
        FROM {SCHEMA}.gold_oe417_check
        """
    ).fetchall()
    compare("oe417 check", {r[:2]: r[2:] for r in rows}, EXPECTED_OE417_CHECK, failures)

    rows = con.execute(
        f"SELECT check_name, year, value FROM {SCHEMA}.gold_quality_results "
        f"WHERE {footnote_filter(run_started_at)}"
    ).fetchall()
    compare("quality", {r[:2]: r[2] for r in rows}, EXPECTED_QUALITY, failures)

    if failures:
        print(f"  FAILED: {len(failures)} problems")
        for failure in failures:
            print(f"  - {failure}")
    else:
        print(
            f"  passed: {len(EXPECTED_MATCHES)} storm matches, {len(EXPECTED_COUNTY)} county rows, "
            f"{len(EXPECTED_STATE)} state rows and the 2024 state ranks, "
            f"{len(EXPECTED_UTILITY_RANKS)} utilities, {len(EXPECTED_OE417_CHECK)} OE-417 days "
            f"and {len(EXPECTED_QUALITY)} quality rows as expected"
        )
    print()
    con.close()
    return not failures


def report_matches(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    match_cfg = cfg["sources"]["noaa_storms"]["match"]
    print(
        f"Storm matches per event year (D-068 to D-071), window begin - {match_cfg['lead_hours']} h "
        f"to end + {match_cfg['lag_hours']} h"
    )
    rows = con.execute(
        f"""
        SELECT m.year, COUNT(*), COUNT_IF(m.storm_event_type <> 'unmatched'),
               ROUND(100.0 * COUNT_IF(m.storm_event_type <> 'unmatched') / COUNT(*), 2),
               ROUND(100.0 * SUM(e.customer_hours_lost) FILTER (WHERE m.storm_event_type <> 'unmatched')
                     / SUM(e.customer_hours_lost), 2),
               COUNT_IF(m.match_approximate)
        FROM {SCHEMA}.gold_event_storm_match AS m
        JOIN {SCHEMA}.gold_outage_events AS e USING (event_id)
        GROUP BY ROLLUP (m.year)
        ORDER BY m.year NULLS LAST
        """
    ).fetchall()
    print_table(["year", "events", "matched", "events %", "customer-hours %", "approximate"], rows)

    print("Matched events by storm type, all years")
    rows = con.execute(
        f"""
        SELECT m.storm_event_type, ANY_VALUE(m.severity_rank), COUNT(*),
               ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2),
               ROUND(100.0 * SUM(e.customer_hours_lost) / SUM(SUM(e.customer_hours_lost)) OVER (), 2)
        FROM {SCHEMA}.gold_event_storm_match AS m
        JOIN {SCHEMA}.gold_outage_events AS e USING (event_id)
        WHERE m.storm_event_type <> 'unmatched'
        GROUP BY m.storm_event_type
        ORDER BY 2
        """
    ).fetchall()
    print_table(
        ["storm type", "severity", "events", "% of matched", "% of matched customer-hours"], rows
    )

    print("10 largest events by customer-hours lost and their storm")
    rows = con.execute(
        f"""
        SELECT e.event_id, e.county, e.state_abbr, CAST(ROUND(e.customer_hours_lost) AS BIGINT),
               m.storm_event_type, m.storm_event_id, ROUND(m.overlap_hours, 2),
               m.candidate_storms, m.match_approximate
        FROM {SCHEMA}.gold_outage_events AS e
        JOIN {SCHEMA}.gold_event_storm_match AS m USING (event_id)
        ORDER BY e.customer_hours_lost DESC, e.event_id
        LIMIT 10
        """
    ).fetchall()
    print_table(
        [
            "event",
            "county",
            "state",
            "customer-hours",
            "storm type",
            "storm id",
            "overlap h",
            "candidates",
            "approximate",
        ],
        rows,
    )


def storm_tables(con: duckdb.DuckDBPyConnection, match_cfg: dict) -> None:
    """Storm and county pairs and the matched types, as 05 builds its candidates."""
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE storm_pairs AS
        SELECT event_id, event_type, begin_utc, end_utc, eaglei_fips AS fips_code
        FROM {SCHEMA}.silver_storm_events
        WHERE eaglei_covered
        UNION
        SELECT event_id, event_type, begin_utc, end_utc, eaglei_fips_alt
        FROM {SCHEMA}.silver_storm_events
        WHERE eaglei_covered AND eaglei_fips_alt IS NOT NULL
        """
    )
    con.execute(
        "CREATE OR REPLACE TEMP TABLE match_types (event_type VARCHAR, severity_rank INTEGER)"
    )
    con.executemany(
        "INSERT INTO match_types VALUES (?, ?)",
        [(name, rank) for rank, name in enumerate(match_cfg["severity_order"], start=1)],
    )


def window_join(lead: int, lag: int, shift_days: int) -> str:
    return f"""
        FROM {SCHEMA}.gold_outage_events AS e
        JOIN storm_pairs AS s
            ON s.fips_code = e.fips_code
           AND s.begin_utc + INTERVAL ({shift_days}) DAY - INTERVAL ({lead}) HOUR < e.event_end
           AND s.end_utc + INTERVAL ({shift_days}) DAY + INTERVAL ({lag}) HOUR > e.event_start
    """


def best_matches(lead: int, lag: int, severity_first: bool) -> str:
    """Query for the best matched-type storm per event, ranked severity first or overlap first."""
    overlap = (
        f"epoch(LEAST(e.event_end, s.end_utc + INTERVAL ({lag}) HOUR)) "
        f"- epoch(GREATEST(e.event_start, s.begin_utc - INTERVAL ({lead}) HOUR))"
    )
    order = (
        f"t.severity_rank, {overlap} DESC" if severity_first else f"{overlap} DESC, t.severity_rank"
    )
    return f"""
        SELECT e.event_id, e.event_end, e.customer_hours_lost, s.event_type, s.begin_utc
        {window_join(lead, lag, 0)}
        JOIN match_types AS t ON t.event_type = s.event_type
        QUALIFY ROW_NUMBER() OVER (PARTITION BY e.event_id ORDER BY {order}, s.event_id) = 1
    """


def lift_interval(real: int, moved: int, z: float) -> tuple[float, float]:
    """Interval for real / (moved / 2) on the log scale, with both counts treated as Poisson.

    moved adds up the matches of both moves. Outages in one storm are not independent, so the
    interval is if anything too narrow.
    """
    if not real or not moved:
        return math.nan, math.nan
    lift = 2 * real / moved
    half = z * math.sqrt(1 / real + 1 / moved)
    return lift * math.exp(-half), lift * math.exp(half)


def report_placebo(con: duckdb.DuckDBPyConnection, cfg: dict) -> tuple[list[str], list[str]]:
    """Real matches against storms moved placebo_shift_days earlier and later (D-069, D-120).

    Whatever still matches after the move is chance, so lift = real / placebo per type. The lists
    are locked, and a type only gets a warning when its whole interval lies across min_lift.
    """
    match_cfg = cfg["sources"]["noaa_storms"]["match"]
    lead, lag = int(match_cfg["lead_hours"]), int(match_cfg["lag_hours"])
    shift = int(match_cfg["placebo_shift_days"])
    min_lift = float(match_cfg["min_lift"])
    z = float(match_cfg["lift_interval_z"])
    years = [int(y) for y in cfg["eaglei"]["years"]]
    rules = {
        **{name: "match" for name in match_cfg["severity_order"]},
        **{name: "no_timing_signal" for name in match_cfg["no_timing_signal"]},
        **{name: "no_grid_damage" for name in match_cfg["no_grid_damage"]},
    }

    def by_type_year(shift_days: int) -> dict[tuple[str, int], int]:
        sql = (
            f"SELECT s.event_type, e.year, COUNT(DISTINCT e.event_id) "
            f"{window_join(lead, lag, shift_days)} GROUP BY s.event_type, e.year"
        )
        return {(name, year): n for name, year, n in con.execute(sql).fetchall()}

    def year_lift(name: str, year: int) -> str:
        moved = later.get((name, year), 0) + earlier.get((name, year), 0)
        return f"{2 * real.get((name, year), 0) / moved:.2f}" if moved else ""

    def matched_events(shift_days: int) -> int:
        sql = (
            f"SELECT COUNT(DISTINCT e.event_id) {window_join(lead, lag, shift_days)} "
            "JOIN match_types AS t ON t.event_type = s.event_type"
        )
        return con.execute(sql).fetchone()[0]

    real, later, earlier = by_type_year(0), by_type_year(shift), by_type_year(-shift)
    order = ["match", "no_timing_signal", "no_grid_damage", "not listed"]
    rows, warnings = [], []
    for name in sorted({key[0] for key in [*real, *later, *earlier]}):
        rule = rules.get(name, "not listed")
        n_real = sum(n for (t, _), n in real.items() if t == name)
        moved = sum(n for (t, _), n in [*later.items(), *earlier.items()] if t == name)
        lift = 2 * n_real / moved if moved else math.inf
        low, high = lift_interval(n_real, moved, z)
        rows.append(
            (
                name,
                rule,
                n_real,
                round(moved / 2, 1),
                round(lift, 3),
                round(low, 2),
                round(high, 2),
                *[year_lift(name, year) for year in years],
            )
        )
        if rule == "match" and high < min_lift:
            warnings.append(f"{name} is matched but its lift is {lift:.2f}, at most {high:.2f}")
        if rule == "no_timing_signal" and low > min_lift:
            warnings.append(f"{name} is left out but its lift is {lift:.2f}, at least {low:.2f}")
        if rule == "not listed":
            warnings.append(f"{name} is in no list in config")
    rows.sort(key=lambda r: (order.index(r[1]), -r[4]))
    print(
        f"Placebo check (D-069, D-120): events overlapped by each storm type, real and moved "
        f"{shift} days (mean of earlier and later), window begin - {lead} h to end + {lag} h. "
        f"low and high bound the lift at z = {z}"
    )
    print_table(
        ["storm type", "rule", "real", "placebo", "lift", "low", "high", *map(str, years)], rows
    )

    total = con.execute(f"SELECT COUNT(*) FROM {SCHEMA}.gold_outage_events").fetchone()[0]
    matched = matched_events(0)
    placebo = (matched_events(shift) + matched_events(-shift)) / 2
    print("Matched types together")
    print_table(
        ["events", "real", "real %", "placebo", "placebo %", "chance share"],
        [
            (
                total,
                matched,
                round(100 * matched / total, 2),
                round(placebo, 1),
                round(100 * placebo / total, 2),
                round(placebo / matched, 2),
            )
        ],
    )
    problems = []
    in_gold = con.execute(
        f"SELECT COUNT_IF(storm_event_type <> 'unmatched') FROM {SCHEMA}.gold_event_storm_match"
    ).fetchone()[0]
    if in_gold != matched:
        problems.append(
            f"gold_event_storm_match has {in_gold} matches, the placebo check {matched}"
        )
    return problems, warnings


def report_windows(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    match_cfg = cfg["sources"]["noaa_storms"]["match"]
    shift = int(match_cfg["placebo_shift_days"])
    total_events, total_hours = con.execute(
        f"SELECT COUNT(*), SUM(customer_hours_lost) FROM {SCHEMA}.gold_outage_events"
    ).fetchone()

    def matched(lead: int, lag: int, shift_days: int, all_types: bool) -> tuple[int, float]:
        type_join = "" if all_types else "JOIN match_types AS t ON t.event_type = s.event_type"
        return con.execute(
            f"""
            WITH m AS (
                SELECT DISTINCT e.event_id, e.customer_hours_lost
                {window_join(lead, lag, shift_days)}
                {type_join}
            )
            SELECT COUNT(*), COALESCE(SUM(customer_hours_lost), 0) FROM m
            """
        ).fetchone()

    rows = []
    for lead, lag in match_cfg["window_candidates"]:
        for all_types in (False, True):
            real = matched(lead, lag, 0, all_types)
            moved = zip(
                matched(lead, lag, shift, all_types),
                matched(lead, lag, -shift, all_types),
                strict=True,
            )
            placebo = [(a + b) / 2 for a, b in moved]
            after = None
            if not all_types:
                begins_after = con.execute(
                    f"""
                    WITH best AS ({best_matches(lead, lag, True)})
                    SELECT COUNT_IF(begin_utc >= event_end) FROM best
                    """
                ).fetchone()[0]
                after = round(100 * begins_after / real[0], 2)
            rows.append(
                (
                    f"begin - {lead} h to end + {lag} h",
                    "all" if all_types else "matched",
                    round(100 * real[0] / total_events, 2),
                    round(100 * placebo[0] / total_events, 2),
                    round(placebo[0] / real[0], 2),
                    round(100 * real[1] / total_hours, 2),
                    round(100 * placebo[1] / total_hours, 2),
                    after,
                )
            )
    print(
        f"Match windows (D-068): share of events and customer-hours matched, real and with storms "
        f"moved {shift} days. Matched types are the config lists, all is every type."
    )
    print_table(
        [
            "window",
            "types",
            "events %",
            "placebo events %",
            "chance share",
            "customer-hours %",
            "placebo customer-hours %",
            "best storm begins after the event %",
        ],
        rows,
    )


def report_order(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    match_cfg = cfg["sources"]["noaa_storms"]["match"]
    lead, lag = int(match_cfg["lead_hours"]), int(match_cfg["lag_hours"])
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE match_orders AS
        WITH by_overlap AS ({best_matches(lead, lag, False)})
        SELECT o.event_id, o.customer_hours_lost, o.event_type AS by_overlap,
               m.storm_event_type AS by_severity
        FROM by_overlap AS o
        JOIN {SCHEMA}.gold_event_storm_match AS m USING (event_id)
        """
    )
    print("Severity first against overlap first (D-070), configured window")
    rows = con.execute(
        """
        SELECT COUNT(*), COUNT_IF(by_overlap <> by_severity),
               ROUND(100.0 * SUM(customer_hours_lost) FILTER (WHERE by_overlap <> by_severity)
                     / SUM(customer_hours_lost), 1)
        FROM match_orders
        """
    ).fetchall()
    print_table(["matched events", "type changes", "% of matched customer-hours"], rows)
    rows = con.execute(
        """
        WITH severity AS (
            SELECT by_severity AS storm_type, COUNT(*) AS events, SUM(customer_hours_lost) AS hours
            FROM match_orders GROUP BY by_severity
        ),
        overlap AS (
            SELECT by_overlap AS storm_type, COUNT(*) AS events, SUM(customer_hours_lost) AS hours
            FROM match_orders GROUP BY by_overlap
        ),
        totals AS (
            SELECT SUM(customer_hours_lost) AS hours FROM match_orders
        )
        SELECT storm_type, s.events, ROUND(100 * s.hours / t.hours, 1), o.events,
               ROUND(100 * o.hours / t.hours, 1)
        FROM severity AS s
        FULL JOIN overlap AS o USING (storm_type)
        CROSS JOIN totals AS t
        ORDER BY COALESCE(s.hours, 0) DESC, storm_type
        LIMIT 10
        """
    ).fetchall()
    print("Ten types with the most matched customer-hours under severity first")
    print_table(
        [
            "storm type",
            "severity first events",
            "customer-hours %",
            "overlap first events",
            "customer-hours %",
        ],
        rows,
    )


# Three-year county averages from D-058 over 2022 to 2024, rounded to whole customer-hours per
# 1,000. Yancey was 168,700 before D-078 flagged its stuck feed on 2024-09-30.
D058_YEARS = (2022, 2024)
D058_COUNTY_TOP = [
    ("Yancey", "NC", 168600),
    ("Mitchell", "NC", 136431),
    ("Atkinson", "GA", 131822),
    ("Jeff Davis", "GA", 104832),
    ("St. John", "VI", 98059),
]
# NOAA events left out per file year (D-061, 2025 in D-102): marine zone, outside the area,
# zone not found.
D061_EXCLUDED = [
    (2022, 2989, 47, 5),
    (2023, 2994, 53, 12),
    (2024, 2561, 80, 14),
    (2025, 2418, 126, 15),
]
# Source gaps the findings cite (D-071, D-075).
HOUSTON_OFFICE = "HGX"
OE417_LAST_START_2024 = "2024-12-29"


def report_reliability(con: duckdb.DuckDBPyConnection) -> list[str]:
    problems = []
    print("County rows per year (D-072): every gold event counted once")
    rows = con.execute(
        f"""
        WITH events AS (
            SELECT year, COUNT(*) AS events, SUM(customer_hours_lost) AS customer_hours
            FROM {SCHEMA}.gold_outage_events
            GROUP BY year
        )
        SELECT c.year, COUNT(*), COUNT_IF(c.ranking_eligible), COUNT_IF(c.events = 0),
               COUNT_IF(c.customers IS NULL), SUM(c.events), ANY_VALUE(e.events),
               CAST(ROUND(SUM(c.customer_hours_lost)) AS BIGINT),
               CAST(ROUND(ANY_VALUE(e.customer_hours)) AS BIGINT)
        FROM {SCHEMA}.gold_county_reliability AS c
        JOIN events AS e USING (year)
        GROUP BY c.year
        ORDER BY c.year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "county rows",
            "rankable",
            "no event",
            "no denominator",
            "events",
            "gold events",
            "customer-hours",
            "gold customer-hours",
        ],
        rows,
    )
    if any(r[5] != r[6] or r[7] != r[8] for r in rows):
        problems.append("county events or customer-hours differ from gold_outage_events")

    print("Top 5 rankable counties per year")
    rows = con.execute(
        f"""
        SELECT year, rank_in_year, county, state_abbr, customers, events,
               CAST(ROUND(customer_hours_lost) AS BIGINT), ROUND(customer_hours_per_1000, 1),
               denominator_source
        FROM {SCHEMA}.gold_county_reliability
        WHERE rank_in_year <= 5
        ORDER BY year, rank_in_year, fips_code
        """
    ).fetchall()
    print_table(
        [
            "year",
            "rank",
            "county",
            "state",
            "customers",
            "events",
            "customer-hours",
            "per 1,000",
            "denominator",
        ],
        rows,
    )

    print("Cross-check with D-058: top 5 three-year averages per 1,000, rankable counties")
    rows = con.execute(
        f"""
        WITH averages AS (
            SELECT fips_code, ANY_VALUE(county) AS county, ANY_VALUE(state_abbr) AS state_abbr,
                   SUM(customer_hours_lost) * 1000 / 3 / ANY_VALUE(customers) AS per_1000
            FROM {SCHEMA}.gold_county_reliability
            WHERE ranking_eligible AND year BETWEEN {D058_YEARS[0]} AND {D058_YEARS[1]}
            GROUP BY fips_code
        )
        SELECT county, state_abbr, CAST(ROUND(per_1000) AS BIGINT)
        FROM averages
        ORDER BY per_1000 DESC
        LIMIT 5
        """
    ).fetchall()
    print_table(
        ["county", "state", "per 1,000", "D-058", "check"],
        [
            (*r, d[2], "ok" if r == d else "DIFF")
            for r, d in zip(rows, D058_COUNTY_TOP, strict=False)
        ],
    )
    if rows != D058_COUNTY_TOP:
        problems.append("county averages differ from D-058")

    print("Top 5 states per year (D-073)")
    rows = con.execute(
        f"""
        SELECT year, rank_in_year, state_abbr, counties_reporting, counties_with_denominator,
               customers, CAST(ROUND(customer_hours_lost) AS BIGINT),
               ROUND(customer_hours_per_1000, 1)
        FROM {SCHEMA}.gold_state_reliability
        WHERE rank_in_year <= 5
        ORDER BY year, rank_in_year, state_abbr
        """
    ).fetchall()
    print_table(
        [
            "year",
            "rank",
            "state",
            "counties",
            "with denominator",
            "customers",
            "customer-hours",
            "per 1,000",
        ],
        rows,
    )

    print("Puerto Rico per 1,000 customers: region caps against the island cap (D-033, D-073)")
    rows = con.execute(
        f"""
        WITH regions AS (
            SELECT year, SUM(customer_hours_lost) AS region_capped
            FROM {SCHEMA}.gold_county_reliability
            WHERE state_abbr = 'PR'
            GROUP BY year
        )
        SELECT s.year, s.customers, CAST(ROUND(r.region_capped) AS BIGINT),
               ROUND(r.region_capped * 1000 / s.customers, 1),
               CAST(ROUND(s.customer_hours_lost) AS BIGINT), ROUND(s.customer_hours_per_1000, 1),
               s.rank_in_year
        FROM {SCHEMA}.gold_state_reliability AS s
        JOIN regions AS r USING (year)
        WHERE s.state_abbr = 'PR'
        ORDER BY s.year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "island customers",
            "region-capped hours",
            "per 1,000",
            "island-capped hours",
            "per 1,000 (gold)",
            "rank",
        ],
        rows,
    )
    return problems


def report_utilities(con: duckdb.DuckDBPyConnection) -> list[str]:
    print("Utility rankings (D-074): rows per year, standard and band, with rank 1 on SAIDI")
    rows = con.execute(
        f"""
        WITH worst AS (
            SELECT year, reporting_standard, size_band, utility_name, state_abbr, saidi_with_med
            FROM {SCHEMA}.gold_utility_reliability
            WHERE saidi_with_med_rank = 1
            QUALIFY ROW_NUMBER() OVER (
                PARTITION BY year, reporting_standard, size_band ORDER BY utility_number, state_abbr
            ) = 1
        ),
        counts AS (
            SELECT year, reporting_standard, size_band, ANY_VALUE(size_band_rank) AS band_rank,
                   COUNT(*) AS band_rows, COUNT(saidi_with_med_rank) AS ranked_with,
                   COUNT(saidi_without_med_rank) AS ranked_without
            FROM {SCHEMA}.gold_utility_reliability
            WHERE size_band IS NOT NULL
            GROUP BY year, reporting_standard, size_band
        )
        SELECT c.year, c.reporting_standard, c.size_band, c.band_rows, c.ranked_with,
               c.ranked_without, w.utility_name, w.state_abbr, w.saidi_with_med
        FROM counts AS c
        LEFT JOIN worst AS w USING (year, reporting_standard, size_band)
        ORDER BY c.year, c.reporting_standard, c.band_rank
        """
    ).fetchall()
    print_table(
        [
            "year",
            "standard",
            "band",
            "rows",
            "ranked with MED",
            "ranked without MED",
            "rank 1 SAIDI with MED",
            "state",
            "minutes",
        ],
        rows,
    )
    gold = con.execute(f"SELECT COUNT(*) FROM {SCHEMA}.gold_utility_reliability").fetchone()[0]
    silver = con.execute(f"SELECT COUNT(*) FROM {SCHEMA}.silver_utility_reliability").fetchone()[0]
    return [] if gold == silver else [f"gold utility rows {gold}, silver {silver}"]


def report_oe417(con: duckdb.DuckDBPyConnection) -> None:
    print("OE-417 major incidents against large EAGLE-I days, by state and UTC day (D-075)")
    rows = con.execute(
        f"""
        SELECT year, COUNT_IF(is_oe417_major), COUNT_IF(confirmed_by_eaglei),
               ROUND(100.0 * COUNT_IF(confirmed_by_eaglei) / COUNT_IF(is_oe417_major), 1),
               COUNT_IF(is_eaglei_large), COUNT_IF(reported_in_oe417),
               ROUND(100.0 * COUNT_IF(reported_in_oe417) / COUNT_IF(is_eaglei_large), 1),
               COUNT_IF(agreement = 'both'), COUNT_IF(agreement = 'oe417_only'),
               COUNT_IF(agreement = 'eaglei_only')
        FROM {SCHEMA}.gold_oe417_check
        GROUP BY ROLLUP (year)
        ORDER BY year NULLS LAST
        """
    ).fetchall()
    print_table(
        [
            "year",
            "OE-417 days",
            "confirmed",
            "confirmed %",
            "EAGLE-I large days",
            "reported",
            "reported %",
            "both",
            "OE-417 only",
            "EAGLE-I only",
        ],
        rows,
    )

    print("Size on days both mark, single-state incidents with a customer count: EAGLE-I / OE-417")
    rows = con.execute(
        f"""
        WITH ratios AS (
            SELECT year, eaglei_customers / oe417_max_customers AS ratio
            FROM {SCHEMA}.gold_oe417_check
            WHERE is_oe417_major AND is_eaglei_large AND oe417_states_named = 1
              AND oe417_max_customers > 0
        )
        SELECT year, COUNT(*), ROUND(QUANTILE_CONT(ratio, 0.25), 2), ROUND(MEDIAN(ratio), 2),
               ROUND(QUANTILE_CONT(ratio, 0.75), 2)
        FROM ratios
        GROUP BY ROLLUP (year)
        ORDER BY year NULLS LAST
        """
    ).fetchall()
    print_table(["year", "days", "p25", "median", "p75"], rows)

    print("Largest OE-417 majors with no large EAGLE-I day within the tolerance")
    rows = con.execute(
        f"""
        SELECT state_abbr, CAST(outage_date AS VARCHAR), oe417_first_incident, oe417_incidents,
               oe417_max_customers, oe417_states_named, eaglei_customers
        FROM {SCHEMA}.gold_oe417_check
        WHERE agreement = 'oe417_only'
        ORDER BY oe417_max_customers DESC NULLS LAST, state_abbr, outage_date
        LIMIT 8
        """
    ).fetchall()
    print_table(
        [
            "state",
            "date",
            "first incident",
            "incidents",
            "OE-417 customers",
            "states named",
            "EAGLE-I customers",
        ],
        rows,
    )

    print("Largest EAGLE-I days with no OE-417 major within the tolerance")
    rows = con.execute(
        f"""
        SELECT c.state_abbr, CAST(c.outage_date AS VARCHAR), c.eaglei_customers, c.eaglei_events,
               e.county, e.peak_customers_out
        FROM {SCHEMA}.gold_oe417_check AS c
        JOIN {SCHEMA}.gold_outage_events AS e
            ON e.event_id = c.eaglei_top_event_id
        WHERE c.agreement = 'eaglei_only'
        ORDER BY c.eaglei_customers DESC, c.state_abbr, c.outage_date
        LIMIT 8
        """
    ).fetchall()
    print_table(
        ["state", "date", "EAGLE-I customers", "events", "largest county", "its peak"], rows
    )


def report_source_gaps(con: duckdb.DuckDBPyConnection) -> list[str]:
    problems = []
    print(
        f"NOAA rows filed by the Houston forecast office ({HOUSTON_OFFICE}) per local begin month, "
        "2024 (D-071)"
    )
    rows = con.execute(
        f"""
        WITH months AS (
            SELECT CAST(202400 + m AS VARCHAR) AS begin_yearmonth
            FROM range(1, 13) AS t(m)
        )
        SELECT m.begin_yearmonth, COUNT(s.event_id)
        FROM months AS m
        LEFT JOIN {SCHEMA}.bronze_noaa_storm_events AS s
            ON s.begin_yearmonth = m.begin_yearmonth AND s.wfo = ?
        GROUP BY m.begin_yearmonth
        ORDER BY m.begin_yearmonth
        """,
        [HOUSTON_OFFICE],
    ).fetchall()
    print_table(["begin month", "rows"], rows)
    if dict(rows)["202407"]:
        problems.append(f"NOAA has July 2024 rows from {HOUSTON_OFFICE}, update D-071")

    print(
        "OE-417 incidents per summary year (D-075). Puerto Rico counts incidents placed in the "
        "state by the area or by the utility named (D-080). No state counts incidents that name "
        "LUMA, PREPA or Puerto Rico but still have none."
    )
    rows = con.execute(
        f"""
        SELECT year,
               COUNT(DISTINCT incident_id) FILTER (WHERE state_abbr = 'PR'),
               COUNT(DISTINCT incident_id) FILTER (
                   WHERE state_abbr = 'PR' AND NOT regexp_matches(area_affected, 'Puerto ?Rico', 'i')
               ),
               COUNT(DISTINCT incident_id) FILTER (WHERE state_abbr = 'PR' AND MONTH(start_local) = 9),
               COUNT(DISTINCT incident_id) FILTER (
                   WHERE state_abbr IS NULL
                     AND regexp_matches(area_affected, 'LUMA|PREPA|Puerto Rico', 'i')
               ),
               CAST(MAX(CAST(start_local AS DATE)) AS VARCHAR)
        FROM {SCHEMA}.silver_oe417
        GROUP BY year
        ORDER BY year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "Puerto Rico",
            "from the utility",
            "in September",
            "no state, names Puerto Rico",
            "last start (local)",
        ],
        rows,
    )
    found = {r[0]: r[1:] for r in rows}
    if found[2022][0] or found[2022][3]:
        problems.append("OE-417 2022 has a Puerto Rico incident, update D-075")
    if found[2024][4] != OE417_LAST_START_2024:
        problems.append(f"OE-417 2024 ends on {found[2024][4]}, update D-075")
    return problems


def report_quality(con: duckdb.DuckDBPyConnection, cfg: dict) -> list[str]:
    print("Quality footnotes (D-076)")
    years = cfg["eaglei"]["years"]
    run_started_at = run_footnotes(con, cfg)
    columns = ", ".join(f"SUM(value) FILTER (WHERE year = {y})" for y in years)
    rows = con.execute(
        f"""
        SELECT check_name, {columns}
        FROM {SCHEMA}.gold_quality_results
        WHERE {footnote_filter(run_started_at)}
        GROUP BY check_name
        ORDER BY check_name
        """
    ).fetchall()
    print_table(["check", *[str(y) for y in years]], rows)
    problems = []
    found = {r[0]: r[1:] for r in rows}
    if any(found["storm_rows_type_not_listed"]):
        problems.append("storm types in no config list")
    excluded = [
        (
            y,
            found["storm_events_marine_zone"][i],
            found["storm_events_outside_eaglei_area"][i],
            found["storm_events_zone_not_found"][i],
        )
        for i, y in enumerate(years)
    ]
    if excluded != D061_EXCLUDED:
        problems.append(f"excluded NOAA events {excluded} differ from D-061")
    return problems


def run_real(cfg: dict) -> bool:
    database = silver_database(cfg)
    if not database.exists():
        print(
            f"{database.relative_to(PROJECT_ROOT).as_posix()} is missing. "
            "Build it with: uv run python scripts/test_silver_duckdb.py --all-years"
        )
        return False
    print("== Silver test database ==")
    con = connect(cfg, database)
    run_gold_storms(con, cfg, verbose=True)
    print()
    report_matches(con, cfg)
    storm_tables(con, cfg["sources"]["noaa_storms"]["match"])
    problems, warnings = report_placebo(con, cfg)
    report_windows(con, cfg)
    report_order(con, cfg)
    problems += report_reliability(con)
    problems += report_utilities(con)
    report_oe417(con)
    problems += report_source_gaps(con)
    problems += report_quality(con, cfg)
    con.close()
    for warning in warnings:
        print(f"Warning: {warning}")
    print("Checks: " + ("all passed" if not problems else "FAILED " + ", ".join(problems)))
    return not problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--real", action="store_true", help="also run on the kept test database")
    args = parser.parse_args()
    cfg = load_config()
    if not run_synthetic(cfg):
        return 1
    if args.real and not run_real(cfg):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
