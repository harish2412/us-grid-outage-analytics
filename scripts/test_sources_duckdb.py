"""Run sql/databricks/04_silver_sources.sql in DuckDB and report what each rule does.

Two runs, in order:
  1. Synthetic fixtures with a known expected row for every rule (always run first).
  2. The real 2022-2024 files, with --real. It runs in data/raw/_duckdb_tmp/silver_test.duckdb,
     which test_silver_duckdb.py --all-years fills with every bronze table and the denominators.

DuckDB stands in for Databricks. to_utc_timestamp becomes a macro, and CLUSTER BY and OPTIMIZE
are skipped, as in the other DuckDB tests.

Usage:
    uv run python scripts/test_sources_duckdb.py
    uv run python scripts/test_sources_duckdb.py --real
"""

from __future__ import annotations

import argparse
import re
import sys
import time

import duckdb
from sql_params import PROJECT_ROOT, load_config, render_sql, split_statements
from test_gold_events_duckdb import silver_database
from test_silver_duckdb import (
    NOAA_COLUMNS,
    SCHEMA,
    connect,
    load_reference_bronze,
    print_table,
    sql_path,
)

SOURCES_SQL = PROJECT_ROOT / "sql" / "databricks" / "04_silver_sources.sql"
REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
DUCKDB_SHIMS = [
    "CREATE OR REPLACE TEMP MACRO to_utc_timestamp(ts, tz) AS CAST(timezone(tz, ts) AS TIMESTAMP)",
]
TS = "%Y-%m-%d %H:%M"


def run_sources(con: duckdb.DuckDBPyConnection, cfg: dict, verbose: bool) -> None:
    for shim in DUCKDB_SHIMS:
        con.execute(shim)
    for stmt in split_statements(render_sql(SOURCES_SQL, cfg)):
        if stmt.startswith("OPTIMIZE "):
            continue
        stmt = re.sub(r"\s*CLUSTER BY \([^)]*\)", "", stmt)
        started = time.perf_counter()
        con.execute(stmt)
        if verbose:
            print(f"  {time.perf_counter() - started:6.1f}s  {' '.join(stmt.split())[:80]}")


# Synthetic NOAA events: (event_id, NOAA state code, state name, CZ_TYPE, CZ_FIPS, CZ_TIMEZONE,
# local begin, damage property, damage crops).
STORMS = [
    (1, "48", "TEXAS", "C", "201", "CST-6", "2024-07-08 04:05", "1.5M", "0.00K"),
    (2, "06", "CALIFORNIA", "C", "37", "PDT-7", "2024-08-01 12:00", "2.5B", None),
    # The OK001 zone gains a county in the September 2023 file.
    (3, "40", "OKLAHOMA", "Z", "1", "CST-6", "2023-05-01 10:00", None, None),
    (4, "40", "OKLAHOMA", "Z", "1", "CST-6", "2023-10-01 10:00", None, None),
    # WY199 is only in the March 2022 file, so a 2024 event falls back to it.
    (5, "56", "WYOMING", "Z", "199", "MST-7", "2024-12-18 10:00", None, None),
    (6, "12", "FLORIDA", "Z", "107", "CST-6", "2024-11-12 10:00", None, None),
    (7, "85", "GULF OF MEXICO", "Z", "850", "CST-6", "2024-06-01 10:00", None, None),
    (8, "98", "GUAM", "C", "10", "GST10", "2024-05-01 10:00", None, None),
    # Puerto Rico municipios: Hatillo is in the Arecibo region, Carolina in San Juan.
    (9, "99", "PUERTO RICO", "C", "65", "AST-4", "2024-09-01 10:00", None, None),
    (10, "99", "PUERTO RICO", "C", "31", "AST-4", "2022-09-18 10:00", None, None),
    (11, "99", "PUERTO RICO", "C", "31", "AST-4", "2024-09-01 10:00", None, None),
    (12, "31", "NEBRASKA", "C", "87", "CST-6", "2024-06-01 10:00", "10.00K", None),
    (13, "96", "VIRGIN ISLANDS", "C", "10", "AST-4", "2024-09-01 10:00", None, None),
    # 21:00 local on New Year's Eve is 2023 in UTC.
    (14, "13", "GEORGIA", "C", "121", "EST-5", "2022-12-31 21:00", None, None),
    (15, "48", "TEXAS", "C", "201", "CST-6", "2024-03-01 00:05", "10.00K", None),
    (16, "99", "PUERTO RICO", "Z", "1", "AST-4", "2022-10-01 10:00", None, None),
    # Hartford County before and after EAGLE-I switches Connecticut to planning regions.
    (17, "09", "CONNECTICUT", "C", "3", "EST-5", "2025-04-01 10:00", None, None),
    (18, "09", "CONNECTICUT", "C", "3", "EST-5", "2025-07-01 10:00", "30.00K", None),
]

# NWS lines: (version, state, zone, county FIPS, time zone). "newest" stands for the newest
# zone file in config, which sets the OE-417 time zones (D-064).
ZONE_LINES = [
    ("bp08mr23", "OK", "001", "40001", "C"),
    ("bp19se23", "OK", "001", "40001", "C"),
    ("bp19se23", "OK", "001", "40003", "C"),
    ("bp19se23", "OK", "001", "40003", "C"),
    ("bp22mr22", "WY", "199", "56033", "M"),
    ("bp13se22", "PR", "001", "72031", "V"),
    ("bp13se22", "PR", "001", "72127", "V"),
    ("newest", "WA", "501", "53067", "P"),
    ("newest", "GA", "001", "13063", "E"),
    ("newest", "MT", "001", "30001", "M"),
    ("newest", "ID", "001", "16001", "M"),
    ("newest", "ID", "002", "16003", "M"),
    ("newest", "ID", "003", "16009", "P"),
    ("newest", "TX", "001", "48201", "C"),
    ("newest", "TX", "002", "48039", "C"),
    ("newest", "TX", "003", "48157", "C"),
    ("newest", "TX", "004", "48141", "M"),
    ("newest", "AR", "001", "05051", "C"),
    ("newest", "MS", "001", "28049", "C"),
    ("newest", "AL", "001", "01001", "C"),
    ("newest", "PR", "001", "72127", "V"),
    ("newest", "AZ", "001", "04013", "m"),
    ("newest", "AZ", "002", "04019", "m"),
    ("newest", "AZ", "003", "04001", "M"),
    ("newest", "NY", "001", "36061", "E"),
    ("newest", "CT", "001", "09003", "E"),
]

EAGLEI_COUNTIES = [
    "48201",
    "06037",
    "40001",
    "40003",
    "56033",
    "72013",
    "72127",
    "72031",
    "78010",
    "13121",
    "09003",
    "09110",
    "09140",
]
# Connecticut readings in silver: the old county until the switch, then a region (D-105).
CT_READINGS = [
    ("09003", "2025-05-29 16:45"),
    ("09110", "2025-05-29 17:00"),
]

# (event_id, fips_code, eaglei_fips): location source, zone version, eaglei_fips_alt,
# approximate, covered, rows for the event. Hartford overlaps three regions, and 09160 is left
# out of the denominators here, so its row is not covered.
EXPECTED_STORMS = {
    (1, "48201", "48201"): ("county", None, None, False, True, 1),
    (2, "06037", "06037"): ("county", None, None, False, True, 1),
    (3, "40001", "40001"): ("zone_dated", "bp08mr23", None, False, True, 1),
    (4, "40001", "40001"): ("zone_dated", "bp19se23", None, False, True, 2),
    (4, "40003", "40003"): ("zone_dated", "bp19se23", None, False, True, 2),
    (5, "56033", "56033"): ("zone_fallback", "bp22mr22", None, False, True, 1),
    (9, "72065", "72013"): ("county", None, None, False, True, 1),
    (10, "72031", "72127"): ("county", None, "72031", True, True, 1),
    (11, "72031", "72127"): ("county", None, None, False, True, 1),
    (12, "31087", "31087"): ("county", None, None, False, False, 1),
    (13, "78010", "78010"): ("county", None, None, False, True, 1),
    (14, "13121", "13121"): ("county", None, None, False, True, 1),
    (15, "48201", "48201"): ("county", None, None, False, True, 1),
    (16, "72031", "72127"): ("zone_dated", "bp13se22", "72031", True, True, 2),
    (16, "72127", "72127"): ("zone_dated", "bp13se22", "72031", True, True, 2),
    (17, "09003", "09003"): ("county", None, None, False, True, 1),
    (18, "09003", "09110"): ("county", None, None, True, True, 3),
    (18, "09003", "09140"): ("county", None, None, True, True, 3),
    (18, "09003", "09160"): ("county", None, None, True, False, 3),
}
# event_id: begin UTC, year, damage property, damage crops.
EXPECTED_STORM_EVENTS = {
    1: ("2024-07-08 10:05", 2024, 1_500_000, 0),
    2: ("2024-08-01 19:00", 2024, 2_500_000_000, None),
    5: ("2024-12-18 17:00", 2024, None, None),
    14: ("2023-01-01 02:00", 2023, None, None),
    15: ("2024-03-01 06:05", 2024, 10_000, None),
}
EXPECTED_EXCLUDED = {
    6: "zone_not_found",
    7: "marine_zone",
    8: "outside_eaglei_area",
}

# EIA reliability: (year, utility, state, IEEE SAIDI with, SAIFI with, SAIDI without,
# SAIFI without, customers, then the same five for the Other standard).
RELIABILITY = [
    ("2024", "1", "GA", "100.5", "1.1", "80.2", "0.9", "9999.4", ".", ".", ".", ".", "."),
    ("2024", "2", "GA", "50", "0.5", "40", "0.4", "9999.6", ".", ".", ".", ".", "."),
    ("2024", "3", "TX", ".", ".", ".", ".", ".", "200", "2", "150", "1.5", "999999"),
    ("2024", "4", "TX", "120", "1.2", "90", "1", "1000000", ".", ".", ".", ".", "."),
    ("2023", "5", "OK", ".", ".", ".", ".", ".", ".", ".", ".", ".", "."),
    ("2024", "6", "AS", "300", "3", "250", "2.5", "12000", ".", ".", ".", ".", "."),
]
# (year, utility, state): standard, SAIDI with, SAIDI without, customers, band, band rank.
# Average customer counts like 9999.6 round to whole customers before the band is set.
EXPECTED_RELIABILITY = {
    (2024, 1, "GA"): ("IEEE", 100.5, 80.2, 9999, "Under 10k", 1),
    (2024, 2, "GA"): ("IEEE", 50.0, 40.0, 10000, "10k to 100k", 2),
    (2024, 3, "TX"): ("Other", 200.0, 150.0, 999999, "100k to 1M", 3),
    (2024, 4, "TX"): ("IEEE", 120.0, 90.0, 1000000, "1M and over", 4),
    (2023, 5, "OK"): (None, None, None, None, None, None),
}

# OE-417: year, source row, date began, time began, date restored, time restored, area,
# event type, demand loss, customers.
OE417 = [
    (
        2022,
        "3",
        "01/01/2022",
        "0.525",
        "01/01/2022",
        "0.5916666666666667",
        "Washington: Thurston County;",
        "System Operations",
        "0",
        "0",
    ),
    (
        2022,
        "4",
        "03/12/2022",
        "0.25",
        "Unknown",
        "Unknown",
        "Georgia: Clayton County;",
        "Actual Physical Attack/Vandalism",
        "Unknown",
        "Unknown",
    ),
    (
        2022,
        "5",
        "07/04/2022",
        "0.5",
        "44750",
        "0.75",
        "Montana: Idaho, Washington",
        "Severe Weather",
        "100",
        "1234",
    ),
    (
        2023,
        "3",
        None,
        "0.1",
        "Unknown ",
        "Unknown",
        "Texas: El Paso County;",
        "- Failure at high voltage substation or switchyard\xa0- Other",
        "Unknown",
        "Unknown",
    ),
    (
        2023,
        "4",
        "45013",
        "0",
        "45013",
        "16:41",
        "LUMA Energy",
        "- Weather or natural disaster",
        "0",
        "0",
    ),
    (
        2023,
        "5",
        "06/01/2023",
        "0.5",
        "06/01/2023",
        "1/0/1900",
        "Arkansas: Mississippi:",
        "- Vandalism - Suspicious activity",
        "0",
        "0",
    ),
    (
        2023,
        "6",
        "07/01/2023",
        "0.5",
        "07/01/2023",
        "0.75",
        "Otter Tail Power Co",
        "- Vandalism",
        "0",
        "0",
    ),
    (
        2023,
        "7",
        "07/02/2023",
        "0.5",
        "07/02/2023",
        "0.75",
        "Consolidated Edison of New York, Inc.",
        "- Vandalism",
        "0",
        "0",
    ),
    (
        2023,
        "8",
        "07/03/2023",
        "0.5",
        "07/03/2023",
        "0.75",
        "Austin Energy; Oncor Electric Delivery Company LLC",
        "- Vandalism",
        "0",
        "0",
    ),
    (
        2024,
        "6",
        "01/01/2024",
        "12:00 AM",
        "01/04/2024",
        "12:00 AM",
        "GarlandCounty, Arkansas",
        "Fuel supply emergency; Weather or natural disaster",
        "1,300",
        "Unknown",
    ),
    (
        2024,
        "7",
        "01/01/2024",
        "01:55 PM",
        "01/01/2024",
        "02:05 PM",
        "PuertoRico",
        "Generator loss or failure",
        "95",
        "12,345",
    ),
    (
        2024,
        "8",
        "02/01/2024",
        "12:30 PM",
        "N/A",
        "N/A",
        "Mississippi; Alabama; Georgia",
        "Physical attack; Cyber event (information technology); Cyber event (operational technology)",
        "N/A",
        "N/A",
    ),
    (
        2024,
        "9",
        "07/08/2024",
        "04:00 AM",
        "07/08/2024",
        "11:59 PM",
        "HarrisCounty, Texas",
        "Other; Additional Information/Comments (limit 250 characters):",
        "Unknown",
        "0",
    ),
    (
        2024,
        "10",
        "07/08/2024",
        "09:00 AM",
        "07/08/2024",
        "10:00 AM",
        "MaricopaCounty, Arizona",
        "Surveillance",
        "Unknown",
        "Unknown",
    ),
    (
        2025,
        "7",
        "07/01/2025",
        "12:00 PM",
        "07/01/2025",
        "06:00 PM",
        "Connecticut: Hartford County;",
        "System Operations",
        "0",
        "0",
    ),
    # Restored a minute before it began, a filing error (D-109).
    (
        2025,
        "8",
        "11/20/2025",
        "06:42 PM",
        "11/20/2025",
        "06:41 PM",
        "Connecticut: Hartford County;",
        "System Operations",
        "0",
        "0",
    ),
]
# (incident_id, state): start local, restore local, start UTC, restore UTC, assumed zone,
# approximate, restore known, states, cause, weather, demand loss, customers.
LA, NY, DEN, CHI = "America/Los_Angeles", "America/New_York", "America/Denver", "America/Chicago"
WEATHER = "Weather or natural disaster"
EXPECTED_OE417 = {
    ("2022-0003", "WA"): (
        "2022-01-01 12:36",
        "2022-01-01 14:12",
        "2022-01-01 20:36",
        "2022-01-01 22:12",
        LA,
        False,
        True,
        1,
        "Operator action",
        False,
        0.0,
        0,
    ),
    ("2022-0004", "GA"): (
        "2022-03-12 06:00",
        None,
        "2022-03-12 11:00",
        None,
        NY,
        False,
        False,
        1,
        "Physical attack",
        False,
        None,
        None,
    ),
    ("2022-0005", "MT"): (
        "2022-07-04 12:00",
        "2022-07-08 18:00",
        "2022-07-04 18:00",
        "2022-07-09 00:00",
        DEN,
        True,
        True,
        3,
        WEATHER,
        True,
        100.0,
        1234,
    ),
    ("2022-0005", "ID"): (
        "2022-07-04 12:00",
        "2022-07-08 18:00",
        "2022-07-04 18:00",
        "2022-07-09 00:00",
        DEN,
        True,
        True,
        3,
        WEATHER,
        True,
        100.0,
        1234,
    ),
    ("2022-0005", "WA"): (
        "2022-07-04 12:00",
        "2022-07-08 18:00",
        "2022-07-04 18:00",
        "2022-07-09 00:00",
        DEN,
        True,
        True,
        3,
        WEATHER,
        True,
        100.0,
        1234,
    ),
    ("2023-0003", "TX"): (
        None,
        None,
        None,
        None,
        CHI,
        True,
        False,
        1,
        "Failure at high voltage substation or switchyard",
        False,
        None,
        None,
    ),
    ("2023-0004", "PR"): (
        "2023-03-28 00:00",
        "2023-03-28 16:41",
        "2023-03-28 04:00",
        "2023-03-28 20:41",
        "America/Puerto_Rico",
        False,
        True,
        1,
        WEATHER,
        True,
        0.0,
        0,
    ),
    ("2023-0005", "AR"): (
        "2023-06-01 12:00",
        None,
        "2023-06-01 17:00",
        None,
        CHI,
        False,
        False,
        2,
        "Vandalism",
        False,
        0.0,
        0,
    ),
    ("2023-0005", "MS"): (
        "2023-06-01 12:00",
        None,
        "2023-06-01 17:00",
        None,
        CHI,
        False,
        False,
        2,
        "Vandalism",
        False,
        0.0,
        0,
    ),
    # Otter Tail works in three states, so it is not in the utility file.
    ("2023-0006", None): (
        "2023-07-01 12:00",
        "2023-07-01 18:00",
        None,
        None,
        None,
        None,
        True,
        0,
        "Vandalism",
        False,
        0.0,
        0,
    ),
    ("2023-0007", "NY"): (
        "2023-07-02 12:00",
        "2023-07-02 18:00",
        "2023-07-02 16:00",
        "2023-07-02 22:00",
        NY,
        False,
        True,
        1,
        "Vandalism",
        False,
        0.0,
        0,
    ),
    # Two Texas utilities in one area still give one Texas row.
    ("2023-0008", "TX"): (
        "2023-07-03 12:00",
        "2023-07-03 18:00",
        "2023-07-03 17:00",
        "2023-07-03 23:00",
        CHI,
        True,
        True,
        1,
        "Vandalism",
        False,
        0.0,
        0,
    ),
    ("2024-0006", "AR"): (
        "2024-01-01 00:00",
        "2024-01-04 00:00",
        "2024-01-01 06:00",
        "2024-01-04 06:00",
        CHI,
        False,
        True,
        1,
        WEATHER,
        True,
        1300.0,
        None,
    ),
    ("2024-0007", "PR"): (
        "2024-01-01 13:55",
        "2024-01-01 14:05",
        "2024-01-01 17:55",
        "2024-01-01 18:05",
        "America/Puerto_Rico",
        False,
        True,
        1,
        "Generator loss or failure",
        False,
        95.0,
        12345,
    ),
    ("2024-0008", "MS"): (
        "2024-02-01 12:30",
        None,
        "2024-02-01 18:30",
        None,
        CHI,
        True,
        False,
        3,
        "Physical attack",
        False,
        None,
        None,
    ),
    ("2024-0008", "AL"): (
        "2024-02-01 12:30",
        None,
        "2024-02-01 18:30",
        None,
        CHI,
        True,
        False,
        3,
        "Physical attack",
        False,
        None,
        None,
    ),
    ("2024-0008", "GA"): (
        "2024-02-01 12:30",
        None,
        "2024-02-01 18:30",
        None,
        CHI,
        True,
        False,
        3,
        "Physical attack",
        False,
        None,
        None,
    ),
    ("2024-0009", "TX"): (
        "2024-07-08 04:00",
        "2024-07-08 23:59",
        "2024-07-08 09:00",
        "2024-07-09 04:59",
        CHI,
        True,
        True,
        1,
        "Other",
        False,
        None,
        0,
    ),
    ("2024-0010", "AZ"): (
        "2024-07-08 09:00",
        "2024-07-08 10:00",
        "2024-07-08 16:00",
        "2024-07-08 17:00",
        "America/Phoenix",
        True,
        True,
        1,
        "Unknown",
        False,
        None,
        None,
    ),
    ("2025-0007", "CT"): (
        "2025-07-01 12:00",
        "2025-07-01 18:00",
        "2025-07-01 16:00",
        "2025-07-01 22:00",
        NY,
        False,
        True,
        1,
        "Operator action",
        False,
        0.0,
        0,
    ),
    ("2025-0008", "CT"): (
        "2025-11-20 18:42",
        None,
        "2025-11-20 23:42",
        None,
        NY,
        False,
        False,
        1,
        "Operator action",
        False,
        0.0,
        0,
    ),
}


def load_reference_csvs(con: duckdb.DuckDBPyConnection) -> None:
    for table, name in [
        ("bronze_pr_municipio_regions", "pr_municipio_regions.csv"),
        ("bronze_oe417_event_types", "oe417_event_types.csv"),
        ("bronze_oe417_utility_states", "oe417_utility_states.csv"),
    ]:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {SCHEMA}.{table} AS
            SELECT *, '{name}' AS source_file, current_timestamp AS loaded_at
            FROM read_csv({sql_path(REFERENCE_DIR / name)}, header = true, all_varchar = true)
            """
        )


def insert_rows(
    con: duckdb.DuckDBPyConnection, table: str, columns: list[str], rows: list[tuple]
) -> None:
    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.{table} "
        f"({', '.join(f'{c} VARCHAR' for c in columns)}, loaded_at TIMESTAMP)"
    )
    placeholders = ", ".join("?" for _ in columns)
    con.executemany(
        f"INSERT INTO {SCHEMA}.{table} VALUES ({placeholders}, current_timestamp)", rows
    )


def load_synthetic_bronze(con: duckdb.DuckDBPyConnection, newest_zone_file: str) -> None:
    load_reference_bronze(con, None)
    load_reference_csvs(con)

    rows = []
    for event_id, state_fips, state, cz_type, cz_fips, tz, begin, prop, crops in STORMS:
        values = dict.fromkeys(NOAA_COLUMNS)
        date, clock = begin.split()
        values.update(
            begin_yearmonth=date[:4] + date[5:7],
            begin_day=str(int(date[8:])),
            begin_time=str(int(clock.replace(":", ""))),
            end_yearmonth=date[:4] + date[5:7],
            end_day=str(int(date[8:])),
            end_time=str(int(clock.replace(":", ""))),
            episode_id=str(event_id + 100),
            event_id=str(event_id),
            state=state,
            state_fips=state_fips,
            event_type="Thunderstorm Wind",
            cz_type=cz_type,
            cz_fips=cz_fips,
            cz_name=f"AREA {event_id}",
            cz_timezone=tz,
            damage_property=prop,
            damage_crops=crops,
            deaths_direct="0",
            deaths_indirect="0",
            injuries_direct="1",
            injuries_indirect="0",
        )
        rows.append((*values.values(), f"synthetic_d{date[:4]}.csv.gz"))
    insert_rows(con, "bronze_noaa_storm_events", [*NOAA_COLUMNS, "source_file"], rows)

    insert_rows(
        con,
        "bronze_nws_zone_counties",
        ["state", "zone", "state_zone", "fips", "time_zone", "source_file"],
        [
            (
                st,
                zone,
                st + zone,
                fips,
                tz,
                f"{newest_zone_file if version == 'newest' else version}.dbx",
            )
            for version, st, zone, fips, tz in ZONE_LINES
        ],
    )

    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.dim_county_customers "
        "(fips_code VARCHAR, customers INT, denominator_source VARCHAR, has_denominator BOOLEAN)"
    )
    con.executemany(
        f"INSERT INTO {SCHEMA}.dim_county_customers VALUES (?, 1000, 'eaglei_2024', true)",
        [(fips,) for fips in [*EAGLEI_COUNTIES, "72000"]],
    )
    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.silver_outages "
        "(fips_code VARCHAR, state_abbr VARCHAR, reading_time TIMESTAMP)"
    )
    con.executemany(f"INSERT INTO {SCHEMA}.silver_outages VALUES (?, 'CT', ?)", CT_READINGS)

    metrics = [
        "saidi_with_med",
        "saifi_with_med",
        "saidi_without_med",
        "saifi_without_med",
        "customers",
    ]
    insert_rows(
        con,
        "bronze_eia861_reliability",
        ["data_year", "utility_number", "utility_name", "state", "ownership"]
        + [f"ieee_{m}" for m in metrics]
        + [f"other_{m}" for m in metrics]
        + ["source_file"],
        [
            (year, number, f"Utility {number}", state, "Cooperative", *values, "synthetic.parquet")
            for year, number, state, *values in RELIABILITY
        ],
    )

    oe_columns = [
        "date_began",
        "time_began",
        "date_restored",
        "time_restored",
        "area_affected",
        "nerc_region",
        "alert_criteria",
        "event_type",
        "demand_loss_mw",
        "customers_affected",
        "source_row",
        "source_file",
    ]
    for year in (2022, 2023, 2024, 2025):
        columns = [c for c in oe_columns if year < 2024 or c != "nerc_region"]
        rows = []
        for y, row, began, t_began, restored, t_restored, area, event, demand, customers in OE417:
            if y != year:
                continue
            values = {
                "date_began": began,
                "time_began": t_began,
                "date_restored": restored,
                "time_restored": t_restored,
                "area_affected": area,
                "nerc_region": "SERC",
                "alert_criteria": "Loss of electric service",
                "event_type": event,
                "demand_loss_mw": demand,
                "customers_affected": customers,
                "source_row": row,
                "source_file": f"{year}_Annual_Summary.parquet",
            }
            rows.append(tuple(values[c] for c in columns))
        insert_rows(con, f"bronze_oe417_{year}", columns, rows)


def fmt(value: object) -> object:
    return value.strftime(TS) if hasattr(value, "strftime") else value


def compare(name: str, actual: dict, expected: dict, failures: list[str]) -> None:
    if set(actual) != set(expected):
        failures.append(
            f"{name} keys: missing {sorted(set(expected) - set(actual), key=str)}, "
            f"unexpected {sorted(set(actual) - set(expected), key=str)}"
        )
    for key in sorted(set(actual) & set(expected), key=str):
        if actual[key] != expected[key]:
            failures.append(f"{name} {key}: {actual[key]}, expected {expected[key]}")


def run_synthetic(cfg: dict) -> bool:
    print("== Synthetic tests ==")
    con = connect(cfg, None)
    versions = cfg["sources"]["nws_zones"]["versions"]
    load_synthetic_bronze(con, max(versions, key=versions.get))
    run_sources(con, cfg, verbose=False)
    failures: list[str] = []

    rows = con.execute(
        f"""
        SELECT event_id, fips_code, location_source, zone_version, eaglei_fips, eaglei_fips_alt,
               eaglei_match_approximate, eaglei_covered, event_county_count
        FROM {SCHEMA}.silver_storm_events
        """
    ).fetchall()
    storms = {(r[0], r[1], r[4]): (r[2], r[3], *r[5:]) for r in rows}
    compare("storm", storms, EXPECTED_STORMS, failures)

    rows = con.execute(
        f"""
        SELECT event_id, begin_utc, year, damage_property_usd, damage_crops_usd
        FROM {SCHEMA}.silver_storm_events
        WHERE event_id IN ({", ".join(str(e) for e in EXPECTED_STORM_EVENTS)})
        """
    ).fetchall()
    compare(
        "storm times and damage",
        {r[0]: (fmt(r[1]), *r[2:]) for r in rows},
        EXPECTED_STORM_EVENTS,
        failures,
    )

    rows = con.execute(
        f"SELECT event_id, reason FROM {SCHEMA}.silver_storm_events_excluded"
    ).fetchall()
    compare("excluded", dict(rows), EXPECTED_EXCLUDED, failures)

    rows = con.execute(
        f"""
        SELECT year, utility_number, state_abbr, reporting_standard, saidi_with_med,
               saidi_without_med, customers, size_band, size_band_rank
        FROM {SCHEMA}.silver_utility_reliability
        """
    ).fetchall()
    compare("reliability", {r[:3]: r[3:] for r in rows}, EXPECTED_RELIABILITY, failures)

    rows = con.execute(
        f"""
        SELECT incident_id, state_abbr, start_local, restore_local, start_utc, restore_utc,
               assumed_time_zone, times_approximate, restore_known, state_count, cause_category,
               is_weather, demand_loss_mw, customers_affected
        FROM {SCHEMA}.silver_oe417
        """
    ).fetchall()
    compare(
        "oe417",
        {r[:2]: tuple(fmt(v) for v in r[2:]) for r in rows},
        EXPECTED_OE417,
        failures,
    )

    stage_left = con.execute(
        "SELECT COUNT(*) FROM duckdb_tables() WHERE table_name = 'silver_storm_events_stage'"
    ).fetchone()[0]
    if stage_left:
        failures.append("silver_storm_events_stage was not dropped")

    if failures:
        print(f"  FAILED: {len(failures)} problems")
        for failure in failures:
            print(f"  - {failure}")
    else:
        print(
            f"  passed: {len(EXPECTED_STORMS)} storm rows, {len(EXPECTED_EXCLUDED)} exclusions, "
            f"{len(EXPECTED_RELIABILITY)} reliability rows and {len(EXPECTED_OE417)} OE-417 rows as expected"
        )
    print()
    con.close()
    return not failures


def report_storms(con: duckdb.DuckDBPyConnection) -> list[str]:
    problems = []
    file_year = "CAST(regexp_extract(source_file, '_d([0-9]{4})_c', 1) AS INT)"
    print("NOAA events per file year: every event lands in silver or in the excluded table")
    rows = con.execute(
        f"""
        WITH bronze AS (
            SELECT {file_year} AS file_year, COUNT(*) AS events
            FROM {SCHEMA}.bronze_noaa_storm_events GROUP BY 1
        ),
        placed AS (
            SELECT {file_year} AS file_year, COUNT(DISTINCT event_id) AS events
            FROM {SCHEMA}.silver_storm_events GROUP BY 1
        ),
        excluded AS (
            SELECT {file_year} AS file_year,
                   COUNT_IF(reason = 'marine_zone') AS marine,
                   COUNT_IF(reason = 'outside_eaglei_area') AS outside,
                   COUNT_IF(reason = 'zone_not_found') AS not_found
            FROM {SCHEMA}.silver_storm_events_excluded GROUP BY 1
        )
        SELECT b.file_year, b.events, p.events, e.marine, e.outside, e.not_found,
               b.events - p.events - e.marine - e.outside - e.not_found
        FROM bronze AS b
        JOIN placed AS p USING (file_year)
        JOIN excluded AS e USING (file_year)
        ORDER BY 1
        """
    ).fetchall()
    print_table(
        [
            "year",
            "bronze events",
            "in silver",
            "marine zone",
            "outside area",
            "zone not found",
            "unaccounted",
        ],
        rows,
    )
    if any(r[6] for r in rows):
        problems.append("NOAA events unaccounted for")

    print("Silver rows per location rule (file year)")
    rows = con.execute(
        f"""
        SELECT {file_year} AS file_year,
               COUNT(DISTINCT event_id) FILTER (WHERE location_source = 'county'),
               COUNT(DISTINCT event_id) FILTER (WHERE location_source = 'zone_dated'),
               COUNT(DISTINCT event_id) FILTER (WHERE location_source = 'zone_fallback'),
               COUNT(*) FILTER (WHERE location_source = 'county'),
               COUNT(*) FILTER (WHERE location_source = 'zone_dated'),
               COUNT(*) FILTER (WHERE location_source = 'zone_fallback'),
               COUNT(*)
        FROM {SCHEMA}.silver_storm_events
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    print_table(
        [
            "year",
            "county events",
            "dated zone events",
            "fallback zone events",
            "county rows",
            "dated zone rows",
            "fallback zone rows",
            "rows",
        ],
        rows,
    )

    print("EAGLE-I coverage and Puerto Rico (UTC year)")
    rows = con.execute(
        f"""
        WITH per_event AS (
            SELECT event_id, ANY_VALUE(year) AS year, BOOL_OR(eaglei_covered) AS covered
            FROM {SCHEMA}.silver_storm_events GROUP BY event_id
        ),
        events AS (
            SELECT year, COUNT(*) AS events, COUNT_IF(NOT covered) AS uncovered
            FROM per_event GROUP BY year
        ),
        pairs AS (
            SELECT year, COUNT(*) AS pairs, COUNT_IF(NOT eaglei_covered) AS uncovered,
                   COUNT_IF(state_fips = '72') AS pr, COUNT_IF(eaglei_fips_alt IS NOT NULL) AS alt,
                   COUNT_IF(eaglei_match_approximate) AS approximate
            FROM {SCHEMA}.silver_storm_events GROUP BY year
        )
        SELECT e.year, e.events, e.uncovered, p.pairs, p.uncovered, p.pr, p.alt, p.approximate
        FROM events AS e JOIN pairs AS p USING (year) ORDER BY 1
        """
    ).fetchall()
    print_table(
        [
            "year",
            "events",
            "events with no EAGLE-I county",
            "event-county rows",
            "rows not covered",
            "Puerto Rico rows",
            "with 72031 as well",
            "approximate",
        ],
        rows,
    )

    print("Damage parsing (rows with a raw value that did not parse)")
    rows = con.execute(
        f"""
        WITH silver AS (
            SELECT event_id, ANY_VALUE(damage_property_usd) AS prop, ANY_VALUE(damage_crops_usd) AS crops
            FROM {SCHEMA}.silver_storm_events GROUP BY event_id
        )
        SELECT COUNT_IF(b.damage_property IS NOT NULL AND s.prop IS NULL),
               COUNT_IF(b.damage_crops IS NOT NULL AND s.crops IS NULL),
               SUM(s.prop), SUM(s.crops)
        FROM {SCHEMA}.bronze_noaa_storm_events AS b
        JOIN silver AS s ON s.event_id = CAST(b.event_id AS BIGINT)
        """
    ).fetchall()
    print_table(["property unparsed", "crops unparsed", "property USD", "crops USD"], rows)
    if rows[0][0] or rows[0][1]:
        problems.append("damage values that did not parse")

    print("UTC check against storms with documented times (data_profile_sources.md)")
    rows = con.execute(
        f"""
        SELECT 'Hurricane Ian landfall, Lee FL', strftime(MIN(begin_utc), '{TS}'), '2022-09-28 19:05'
        FROM {SCHEMA}.silver_storm_events
        WHERE fips_code = '12071' AND event_type = 'Hurricane (Typhoon)' AND year = 2022
        UNION ALL
        SELECT 'Rolling Fork tornado, Issaquena MS', strftime(MIN(begin_utc), '{TS}'), '2023-03-25 00:57'
        FROM {SCHEMA}.silver_storm_events
        WHERE fips_code = '28055' AND event_type = 'Tornado' AND year = 2023
        """
    ).fetchall()
    print_table(["storm", "silver begin_utc", "documented"], rows)
    if any(r[1] != r[2] for r in rows):
        problems.append("UTC check")
    return problems


def report_reliability(con: duckdb.DuckDBPyConnection) -> list[str]:
    print("EIA-861 reliability per year")
    rows = con.execute(
        f"""
        WITH bronze AS (
            SELECT CAST(data_year AS INT) AS year, COUNT(*) AS bronze_rows,
                   COUNT_IF(state IN ('AS', 'GU', 'MP')) AS outside
            FROM {SCHEMA}.bronze_eia861_reliability GROUP BY 1
        ),
        silver AS (
            SELECT year, COUNT(*) AS silver_rows,
                   COUNT(*) - COUNT(DISTINCT (utility_number, state_abbr)) AS repeated,
                   COUNT_IF(reporting_standard = 'IEEE') AS ieee,
                   COUNT_IF(reporting_standard = 'Other') AS other,
                   COUNT_IF(reporting_standard IS NULL) AS neither,
                   COUNT_IF(reporting_standard = 'IEEE' AND saidi_without_med IS NOT NULL) AS ieee_saidi
            FROM {SCHEMA}.silver_utility_reliability GROUP BY 1
        )
        SELECT b.year, b.bronze_rows, b.outside, s.silver_rows, s.repeated, s.ieee, s.other,
               s.neither, s.ieee_saidi
        FROM bronze AS b JOIN silver AS s USING (year) ORDER BY 1
        """
    ).fetchall()
    print_table(
        [
            "year",
            "bronze rows",
            "AS, GU, MP",
            "silver rows",
            "repeated utility + state",
            "IEEE",
            "Other",
            "neither",
            "IEEE SAIDI without MED",
        ],
        rows,
    )
    problems = (
        ["reliability rows lost or repeated"]
        if any(r[1] - r[2] != r[3] or r[4] for r in rows)
        else []
    )

    print("Size bands (D-063): utility-state rows per year")
    rows = con.execute(
        f"""
        SELECT COALESCE(size_band, 'no customers') AS band,
               COUNT_IF(year = 2022), COUNT_IF(year = 2023), COUNT_IF(year = 2024),
               MIN(customers), MAX(customers)
        FROM {SCHEMA}.silver_utility_reliability
        GROUP BY ALL ORDER BY ANY_VALUE(size_band_rank) NULLS LAST
        """
    ).fetchall()
    print_table(["band", "2022", "2023", "2024", "smallest", "largest"], rows)
    return problems


def report_oe417(con: duckdb.DuckDBPyConnection) -> list[str]:
    print("OE-417 incidents per year")
    rows = con.execute(
        f"""
        WITH incidents AS (
            SELECT incident_id, ANY_VALUE(year) AS year, COUNT(*) AS state_rows,
                   ANY_VALUE(state_count) AS states, ANY_VALUE(start_local) AS start_local,
                   ANY_VALUE(start_utc) AS start_utc, BOOL_OR(restore_known) AS restore_known,
                   ANY_VALUE(times_approximate) AS approximate,
                   ANY_VALUE(customers_affected) AS customers
            FROM {SCHEMA}.silver_oe417 GROUP BY incident_id
        ),
        bronze AS (
            SELECT 2022 AS year, COUNT(*) AS n FROM {SCHEMA}.bronze_oe417_2022
            UNION ALL SELECT 2023, COUNT(*) FROM {SCHEMA}.bronze_oe417_2023
            UNION ALL SELECT 2024, COUNT(*) FROM {SCHEMA}.bronze_oe417_2024
        )
        SELECT i.year, b.n, COUNT(*), SUM(i.state_rows), COUNT_IF(i.states = 0),
               COUNT_IF(i.start_local IS NULL), COUNT_IF(i.start_utc IS NOT NULL),
               COUNT_IF(i.restore_known), COUNT_IF(i.approximate), SUM(i.customers)
        FROM incidents AS i JOIN bronze AS b USING (year)
        GROUP BY ALL ORDER BY 1
        """
    ).fetchall()
    print_table(
        [
            "year",
            "bronze rows",
            "incidents",
            "state rows",
            "no state",
            "no start",
            "start in UTC",
            "restore known",
            "approximate times",
            "customers affected",
        ],
        rows,
    )
    problems = ["OE-417 incidents lost"] if any(r[1] != r[2] for r in rows) else []

    print("Cause categories (D-065), incidents per year")
    rows = con.execute(
        f"""
        WITH incidents AS (
            SELECT DISTINCT incident_id, year, cause_category FROM {SCHEMA}.silver_oe417
        )
        SELECT cause_category, COUNT_IF(year = 2022), COUNT_IF(year = 2023), COUNT_IF(year = 2024), COUNT(*)
        FROM incidents GROUP BY 1 ORDER BY 5 DESC, 1
        """
    ).fetchall()
    print_table(["cause", "2022", "2023", "2024", "total"], rows)

    print("Event types that match no crosswalk label (cause defaults to Unknown)")
    rows = con.execute(
        f"""
        SELECT event_type, COUNT(DISTINCT incident_id)
        FROM {SCHEMA}.silver_oe417
        WHERE cause_category = 'Unknown' AND NOT contains(lower(event_type), 'unknown')
        GROUP BY 1 ORDER BY 2 DESC, 1
        """
    ).fetchall()
    print_table(["event type", "incidents"], rows)

    print("Assumed time zones, incidents")
    rows = con.execute(
        f"""
        SELECT COALESCE(assumed_time_zone, 'none (no state)'), COUNT(DISTINCT incident_id)
        FROM {SCHEMA}.silver_oe417 GROUP BY 1 ORDER BY 2 DESC
        """
    ).fetchall()
    print_table(["time zone", "incidents"], rows)
    return problems


def run_real(cfg: dict) -> bool:
    database = silver_database(cfg)
    if not database.exists():
        print(f"{database.name} is missing. Run test_silver_duckdb.py --all-years first.")
        return False
    print("== Real 2022-2024 files ==")
    con = connect(cfg, database)
    run_sources(con, cfg, verbose=True)
    print()
    problems = report_storms(con) + report_reliability(con) + report_oe417(con)
    con.close()
    print("Checks: " + ("all passed" if not problems else "FAILED " + ", ".join(problems)))
    return not problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--real", action="store_true", help="also run on the real files")
    args = parser.parse_args()
    cfg = load_config()
    if not run_synthetic(cfg):
        return 1
    if args.real and not run_real(cfg):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
