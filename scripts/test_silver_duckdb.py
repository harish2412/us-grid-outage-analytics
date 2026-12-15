"""Run sql/databricks/02_silver.sql in DuckDB and report what each cleaning rule does.

Three runs, in order:
  1. Synthetic fixtures with a known expected flag for every reading (always run first).
  2. One month of real data (default 2024-07, the Hurricane Beryl month).
  3. All study years, with --all-years. The result is kept in
     data/raw/_duckdb_tmp/silver_test.duckdb for follow-up queries.

DuckDB stands in for Databricks: the Bronze tables are built here the way 01_bronze.sql builds
them (all columns as text, plus source_file and loaded_at), then the silver SQL runs unchanged
except for CLUSTER BY and OPTIMIZE, which DuckDB does not support. DuckDB macros give
generate_series, unnest and epoch their Databricks names, SEQUENCE, EXPLODE and UNIX_SECONDS.
DuckDB has no INSERT INTO ... REPLACE WHERE, so it runs as a DELETE of the same rows and an
INSERT.

--incremental with --all-years loads the newest year into the database the last full run left,
as an incremental Databricks load does (D-107).

Usage:
    uv run python scripts/test_silver_duckdb.py
    uv run python scripts/test_silver_duckdb.py --month 2023-03
    uv run python scripts/test_silver_duckdb.py --all-years
    uv run python scripts/test_silver_duckdb.py --all-years --incremental
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
from run_log import format_table
from sql_params import PROJECT_ROOT, file_statements, load_config, sql_params

SILVER_SQL = PROJECT_ROOT / "sql" / "databricks" / "02_silver.sql"
REGIONS_CSV = PROJECT_ROOT / "data" / "reference" / "state_regions.csv"
CT_CSV = PROJECT_ROOT / "data" / "reference" / "ct_planning_regions.csv"
SVI_CSV = PROJECT_ROOT / "data" / "reference" / "county_svi.csv"
SCHEMA = "workspace.outages"
YEAR_COLUMNS = {
    2022: ["fips_code", "county", "state", "customers_out", "run_start_time"],
    2023: ["fips_code", "county", "state", "sum", "run_start_time"],
    2024: [
        "fips_code",
        "county",
        "state",
        "customers_out",
        "run_start_time",
        "total_customers",
    ],
    2025: ["fips_code", "county", "state", "customers_out", "run_start_time"],
}
FLAGS = ["is_dropout", "is_spike", "is_implausible", "is_plateau", "is_overcount"]
REPLACE_WHERE = re.compile(r"INSERT INTO (\S+)\s+REPLACE WHERE (.+?)\n(SELECT .*)", re.DOTALL)
DUCKDB_SHIMS = [
    (
        "CREATE OR REPLACE TEMP MACRO sequence(start_value, stop_value, step) "
        "AS generate_series(start_value, stop_value, step)"
    ),
    "CREATE OR REPLACE TEMP MACRO explode(items) AS unnest(items)",
    "CREATE OR REPLACE TEMP MACRO unix_seconds(ts) AS CAST(epoch(ts) AS BIGINT)",
]
NOAA_COLUMNS = [
    "begin_yearmonth",
    "begin_day",
    "begin_time",
    "end_yearmonth",
    "end_day",
    "end_time",
    "episode_id",
    "event_id",
    "state",
    "state_fips",
    "year",
    "month_name",
    "event_type",
    "cz_type",
    "cz_fips",
    "cz_name",
    "wfo",
    "begin_date_time",
    "cz_timezone",
    "end_date_time",
    "injuries_direct",
    "injuries_indirect",
    "deaths_direct",
    "deaths_indirect",
    "damage_property",
    "damage_crops",
    "source",
    "magnitude",
    "magnitude_type",
    "flood_cause",
    "category",
    "tor_f_scale",
    "tor_length",
    "tor_width",
    "tor_other_wfo",
    "tor_other_cz_state",
    "tor_other_cz_fips",
    "tor_other_cz_name",
    "begin_range",
    "begin_azimuth",
    "begin_location",
    "end_range",
    "end_azimuth",
    "end_location",
    "begin_lat",
    "begin_lon",
    "end_lat",
    "end_lon",
    "episode_narrative",
    "event_narrative",
    "data_source",
]


def sql_path(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def connect(cfg: dict, database: Path | None) -> duckdb.DuckDBPyConnection:
    db = cfg["duckdb"]
    temp_dir = PROJECT_ROOT / db["temp_directory"]
    temp_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{db['memory_limit']}'")
    con.execute(f"SET threads = {int(db['threads'])}")
    con.execute(f"SET temp_directory = {sql_path(temp_dir)}")
    con.execute(f"SET TimeZone = '{db['timezone']}'")
    target = sql_path(database) if database else "':memory:'"
    con.execute(f"ATTACH {target} AS workspace")
    con.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
    return con


def duckdb_statements(stmt: str) -> list[str]:
    """One Databricks statement as the DuckDB statements that do the same."""
    if stmt.startswith("OPTIMIZE "):
        return []
    stmt = re.sub(r"\s*CLUSTER BY \([^)]*\)", "", stmt)
    replace = REPLACE_WHERE.fullmatch(stmt)
    if replace:
        table, predicate, query = replace.groups()
        return [f"DELETE FROM {table} WHERE {predicate}", f"INSERT INTO {table}\n{query}"]
    return [stmt]


def run_silver(
    con: duckdb.DuckDBPyConnection, cfg: dict, verbose: bool, load: str = "full"
) -> None:
    for shim in DUCKDB_SHIMS:
        con.execute(shim)
    for stmt in file_statements(SILVER_SQL, cfg, load):
        for part in duckdb_statements(stmt):
            started = time.perf_counter()
            con.execute(part)
            if verbose:
                first_line = " ".join(part.split())[:80]
                print(f"  {time.perf_counter() - started:6.1f}s  {first_line}")


def load_reference_bronze(con: duckdb.DuckDBPyConnection, mcc_path: Path | None) -> None:
    for table, path in [
        ("bronze_state_regions", REGIONS_CSV),
        ("bronze_ct_planning_regions", CT_CSV),
        ("bronze_county_svi", SVI_CSV),
    ]:
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {SCHEMA}.{table} AS
            SELECT *, '{path.name}' AS source_file, current_timestamp AS loaded_at
            FROM read_csv({sql_path(path)}, header = true, all_varchar = true)
            """
        )
    if mcc_path is not None:
        # Read by position after the header line, as 01_bronze.sql does, so the BOM is skipped.
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {SCHEMA}.bronze_mcc AS
            SELECT *, 'MCC.csv' AS source_file, current_timestamp AS loaded_at
            FROM read_csv({sql_path(mcc_path)}, header = false, skip = 1, all_varchar = true,
                          names = ['county_fips', 'customers'])
            """
        )


def load_source_bronze(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    """Build the storm, zone, reliability and disturbance bronze tables the way 01_bronze.sql does."""
    sources = cfg["sources"]
    nws = sources["nws_zones"]
    noaa_dir = PROJECT_ROOT / sources["noaa_storms"]["raw_dir"]
    nws_dir = PROJECT_ROOT / nws["raw_dir"]
    eia_dir = PROJECT_ROOT / cfg["databricks"]["eia861_parquet_dir"]
    oe417_dir = PROJECT_ROOT / cfg["databricks"]["oe417_parquet_dir"]
    reference = PROJECT_ROOT / "data" / "reference"
    readers = {
        "bronze_noaa_storm_events": (
            f"read_csv({sql_path(noaa_dir / '*' / 'StormEvents_details-*.csv.gz')}, header = true, "
            f"all_varchar = true, names = {NOAA_COLUMNS}, filename = true)"
        ),
        "bronze_nws_zone_counties": (
            f"read_csv({sql_path(nws_dir / '*' / '*.dbx')}, delim = '|', header = false, quote = '', "
            f"all_varchar = true, names = {nws['columns']}, filename = true)"
        ),
        "bronze_eia861_reliability": (
            f"read_parquet({sql_path(eia_dir / '*' / 'Reliability_*.parquet')}, filename = true)"
        ),
        "bronze_eia861_sales": (
            f"read_parquet({sql_path(eia_dir / '*' / 'Sales_Ult_Cust_*.parquet')}, filename = true)"
        ),
        "bronze_pr_municipio_regions": (
            f"read_csv({sql_path(reference / 'pr_municipio_regions.csv')}, header = true, "
            "all_varchar = true, filename = true)"
        ),
        "bronze_oe417_event_types": (
            f"read_csv({sql_path(reference / 'oe417_event_types.csv')}, header = true, "
            "all_varchar = true, filename = true)"
        ),
        "bronze_oe417_utility_states": (
            f"read_csv({sql_path(reference / 'oe417_utility_states.csv')}, header = true, "
            "all_varchar = true, filename = true)"
        ),
    }
    for year in sources["oe417"]["years"]:
        path = oe417_dir / str(year) / f"{year}_Annual_Summary.parquet"
        readers[f"bronze_oe417_{year}"] = f"read_parquet({sql_path(path)}, filename = true)"
    for table, reader in readers.items():
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {SCHEMA}.{table} AS
            SELECT * EXCLUDE (filename), parse_filename(filename) AS source_file,
                   current_timestamp AS loaded_at
            FROM {reader}
            """
        )


def load_year_bronze(con: duckdb.DuckDBPyConnection, year: int, path: Path, where: str) -> None:
    columns = ", ".join(YEAR_COLUMNS[year])
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {SCHEMA}.bronze_eaglei_{year} AS
        SELECT {columns}, '{path.name}' AS source_file, current_timestamp AS loaded_at
        FROM read_csv({sql_path(path)}, header = true, all_varchar = true)
        {where}
        """
    )


def print_table(headers: list[str], rows: list[tuple]) -> None:
    print(format_table(headers, rows))
    print()


# Synthetic fixtures. Each reading carries the flag it must end up with: None for a valid
# reading, "removed" for a row that deduplication must drop.
COUNTIES = {
    "01001": ("Autauga", "Alabama", None),
    "48201": ("Harris", "Texas", "1344930"),
    "48039": ("Brazoria", "Texas", "150000"),
    "04003": ("Cochise", "Arizona", "81291"),
    "13107": ("Emanuel", "Georgia", "12649"),
    "51530": ("Buena Vista", "Virginia", "1000"),
    "02063": ("Chugach", "Alaska", None),
    "72127": ("San Juan", "Puerto Rico", "800000"),
    "72021": ("Bayamon", "Puerto Rico", "685249"),
    "25025": ("Suffolk", "Massachusetts", "1666496"),
    "25019": ("Nantucket", "Massachusetts", "6451"),
    "25001": ("Barnstable", "Massachusetts", "5000"),
    "06037": ("Los Angeles", "California", "4000000"),
    "06071": ("San Bernardino", "California", "900000"),
    "06059": ("Orange", "California", "40000"),
    "06111": ("Ventura", "California", "20000"),
}

MCC_ROWS = [
    ("1001", "25000"),
    ("48201", "1827686"),
    ("48039", "140000"),
    ("4003", "80000"),
    ("13107", "12876"),
    ("51530", "5000"),
    ("72127", "700000"),
    ("72021", "600000"),
    ("25025", "947211"),
    ("25019", "680"),
    ("Grand Total", "999"),
]

# EIA-861 sales rows for the referee (D-058). Massachusetts is 1.68x EIA only if Part C,
# Behind the Meter and other years stay out. Arizona stays below the 10% line only if the
# Adjustment row (no owner) counts. Texas is far below EIA, which never switches a state.
EIA_SALES_ROWS = [
    ("2024", "A", "MA", "Investor Owned", "900000"),
    ("2024", "A", "MA", None, "100000"),
    ("2024", "C", "MA", "Investor Owned", "800000"),
    ("2024", "A", "MA", "Behind the Meter", "700000"),
    ("2023", "A", "MA", "Investor Owned", "5000000"),
    ("2024", "A", "TX", "Investor Owned", "2000000"),
    ("2024", "A", "AZ", "Cooperative", "60000"),
    ("2024", "A", "AZ", None, "20000"),
]

READINGS = [
    # D-020 flooring and D-032 dedup, in the 2023 file ("sum" column). An on-grid reading
    # beats a later off-grid one (D-111). Two off-grid readings keep the later one.
    ("01001", "2022-12-31 23:45:00", 3, None),
    ("01001", "2023-03-22 20:15:00", 5, None),
    ("01001", "2023-03-22 20:31:00", 7, None),
    ("01001", "2023-03-22 20:45:00", 9, None),
    ("01001", "2023-03-22 20:46:00", 11, "removed"),
    ("01001", "2023-03-22 21:00:00", 4, None),
    ("01001", "2023-03-22 21:00:00", 4, "removed"),
    ("01001", "2023-03-22 21:16:00", 6, "removed"),
    ("01001", "2023-03-22 21:17:00", 8, None),
    # Harris Beryl peak: clean evidence that the 2024 value is too small (D-021).
    ("48201", "2024-07-08 19:00:00", 1650000, None),
    ("48201", "2024-07-08 19:15:00", 1660703, None),
    ("48201", "2024-07-08 19:30:00", 1655000, None),
    # Harris rule order (D-031): dropouts first, so the true high reading survives.
    ("48201", "2024-07-09 10:00:00", 1338147, None),
    ("48201", "2024-07-09 10:15:00", 3161, "is_dropout"),
    ("48201", "2024-07-09 10:30:00", 1328310, None),
    ("48201", "2024-07-09 10:45:00", 3161, "is_dropout"),
    ("48201", "2024-07-09 11:00:00", 1320000, None),
    # Harris 2024-07-10 dropout: five lows, recovery 75 minutes after the drop (D-026 B).
    ("48201", "2024-07-10 00:00:00", 1100000, None),
    ("48201", "2024-07-10 00:15:00", 1098000, None),
    ("48201", "2024-07-10 00:30:00", 1095633, None),
    ("48201", "2024-07-10 00:45:00", 2323, "is_dropout"),
    ("48201", "2024-07-10 01:00:00", 2400, "is_dropout"),
    ("48201", "2024-07-10 01:15:00", 2500, "is_dropout"),
    ("48201", "2024-07-10 01:30:00", 2410, "is_dropout"),
    ("48201", "2024-07-10 01:45:00", 2350, "is_dropout"),
    ("48201", "2024-07-10 02:00:00", 1050184, None),
    ("48201", "2024-07-10 02:15:00", 1040000, None),
    # Not a dropout: recovery is not in the slot right after the last low.
    ("48039", "2024-08-02 05:00:00", 50000, None),
    ("48039", "2024-08-02 05:15:00", 300, None),
    ("48039", "2024-08-02 05:45:00", 45000, None),
    # Not a dropout: pre-drop reading under 100.
    ("48039", "2024-08-03 06:00:00", 99, None),
    ("48039", "2024-08-03 06:15:00", 1, None),
    ("48039", "2024-08-03 06:30:00", 99, None),
    # Dropout with a missing slot inside the low period.
    ("48039", "2024-08-04 06:00:00", 50000, None),
    ("48039", "2024-08-04 06:15:00", 200, "is_dropout"),
    ("48039", "2024-08-04 06:45:00", 300, "is_dropout"),
    ("48039", "2024-08-04 07:00:00", 48000, None),
    # Cochise spike (D-027): above customers and 10x both adjacent readings.
    ("04003", "2024-07-03 22:15:00", 16, None),
    ("04003", "2024-07-03 22:30:00", 718642, "is_spike"),
    ("04003", "2024-07-03 22:45:00", 347, None),
    # Same value with the slot before it missing: no neighbour, so implausible, not a spike.
    ("04003", "2024-07-04 22:15:00", 16, None),
    ("04003", "2024-07-04 22:45:00", 718642, "is_implausible"),
    ("04003", "2024-07-04 23:00:00", 347, None),
    # A 10x jump below the customer count is a real short outage.
    ("04003", "2024-07-05 10:00:00", 10, None),
    ("04003", "2024-07-05 10:15:00", 50000, None),
    ("04003", "2024-07-05 10:30:00", 12, None),
    # Rule order: the neighbour before is a dropout, so no spike, and above 2x it is implausible.
    ("04003", "2024-07-06 10:00:00", 5000, None),
    ("04003", "2024-07-06 10:15:00", 100, "is_dropout"),
    ("04003", "2024-07-06 10:30:00", 900000, "is_implausible"),
    ("04003", "2024-07-06 10:45:00", 20, None),
    ("04003", "2024-07-06 11:00:00", 15, None),
    # Emanuel: clean reading above the 2024 value switches it to MCC, then it is an overcount.
    ("13107", "2024-09-30 14:45:00", 12000, None),
    ("13107", "2024-09-30 15:00:00", 13000, "is_overcount"),
    ("13107", "2024-09-30 15:15:00", 12500, None),
    # Safeguard: only a spike and implausible readings exceed the 2024 value, so no switch.
    ("51530", "2024-09-01 10:00:00", 20, None),
    ("51530", "2024-09-01 10:15:00", 15000, "is_spike"),
    ("51530", "2024-09-01 10:30:00", 20, None),
    ("51530", "2024-09-02 10:00:00", 2400, "is_implausible"),
    ("51530", "2024-09-02 10:15:00", 2500, "is_implausible"),
    ("51530", "2024-09-02 10:30:00", 2600, "is_implausible"),
    # No denominator at all.
    ("02063", "2024-02-01 00:00:00", 5, None),
    ("02063", "2024-02-01 00:15:00", 6, None),
    # Puerto Rico regions.
    ("72127", "2024-09-18 06:00:00", 500000, None),
    ("72021", "2024-09-18 06:00:00", 400000, None),
    # Massachusetts is a referee state. Suffolk moves to MCC. Nantucket keeps its 2024 value,
    # because a clean reading is far above its MCC. Barnstable has no MCC row.
    ("25025", "2024-10-01 12:00:00", 500000, None),
    ("25019", "2024-10-01 12:00:00", 5764, None),
    ("25001", "2024-10-01 12:00:00", 100, None),
]


def low_span_readings(cfg: dict) -> list[tuple]:
    """Brazoria dropouts at the edges of the configured low spans (D-026, D-078).

    Small drops may stay low for the short span. Large drops may stay low for the long span
    when every low reading stays under the first fall. One low reading at 20% of the pre-drop
    is fine inside the short span and stops a longer one.
    """
    interval = int(cfg["eaglei"]["interval_minutes"])
    dropout = cfg["eaglei"]["cleaning"]["dropout"]
    short_span = int(dropout["max_low_span_minutes"])
    long_span = int(dropout["long_max_low_span_minutes"])
    small = int(dropout["long_min_pre_drop_customers"]) // 2
    large = int(dropout["long_min_pre_drop_customers"]) * 5
    cases = [
        ("2024-06-01", small, short_span, False, "is_dropout"),
        ("2024-06-04", small, short_span + interval, False, None),
        ("2024-06-07", large, long_span, False, "is_dropout"),
        ("2024-06-10", large, long_span + interval, False, None),
        ("2024-06-13", large, short_span, True, "is_dropout"),
        ("2024-06-16", large, short_span + interval, True, None),
    ]
    readings = []
    for day, pre_drop, span, one_high_low, flag in cases:
        lows = [pre_drop // 50] * (span // interval + 1)
        if one_high_low:
            lows[-1] = pre_drop // 5
        values = [pre_drop, *lows, pre_drop * 9 // 10]
        start = datetime.fromisoformat(f"{day} 00:00:00")
        for i, value in enumerate(values):
            slot = start + timedelta(minutes=interval * i)
            low = 0 < i <= len(lows)
            readings.append(
                ("48039", slot.strftime("%Y-%m-%d %H:%M:%S"), value, flag if low else None)
            )
    return readings


def plateau_readings() -> list[tuple]:
    """California shared-slot plateaus (D-148), one day per case, three slots from 21:00.

    Three counties in the same slots are caught, and in Orange the plateau comes before the
    overcount. Two counties are not enough. A county with no reading in the hour after, or one
    that is not flat, does not count, which leaves two. An implausible county counts and keeps
    its own flag.
    """
    before = {"06037": 1000, "06071": 2000, "06059": 500, "06111": 300}
    level = {"06037": 100000, "06071": 50000, "06059": 60000, "06111": 60000}
    cases = [
        (
            "2024-03-05",
            [
                ("06037", "flat", "is_plateau"),
                ("06071", "flat", "is_plateau"),
                ("06059", "flat", "is_plateau"),
            ],
        ),
        ("2024-03-06", [("06037", "flat", None), ("06071", "flat", None)]),
        (
            "2024-03-07",
            [
                ("06037", "flat", None),
                ("06071", "flat", None),
                ("06059", "no after hour", "is_overcount"),
            ],
        ),
        (
            "2024-03-08",
            [
                ("06037", "flat", "is_plateau"),
                ("06071", "flat", "is_plateau"),
                ("06111", "flat", "is_implausible"),
            ],
        ),
        (
            "2024-03-09",
            [
                ("06037", "flat", None),
                ("06071", "not flat", None),
                ("06059", "flat", "is_overcount"),
            ],
        ),
    ]
    readings = []
    for day, counties in cases:
        for fips, shape, flag in counties:
            high = level[fips]
            middle = high * 11 // 10 if shape == "not flat" else high + high // 200
            after = "22:45" if shape == "no after hour" else "21:45"
            readings.append((fips, f"{day} 20:45:00", before[fips], None))
            for minute, value in zip(
                ["21:00", "21:15", "21:30"], [high, middle, high], strict=True
            ):
                readings.append((fips, f"{day} {minute}:00", value, flag))
            readings.append((fips, f"{day} {after}:00", before[fips], None))
    return readings


EXPECTED_DIM = {
    "01001": (25000, "mcc_fallback"),
    "48201": (1827686, "mcc_evidence"),
    "48039": (150000, "eaglei_2024"),
    "04003": (81291, "eaglei_2024"),
    "13107": (12876, "mcc_evidence"),
    "51530": (1000, "eaglei_2024"),
    "02063": (None, "none"),
    "72127": (800000, "eaglei_2024"),
    "72021": (685249, "eaglei_2024"),
    "72000": (1485249, "pr_island_2024"),
    "25025": (947211, "mcc_referee"),
    "25019": (6451, "eaglei_evidence"),
    "25001": (5000, "eaglei_fallback"),
    "06037": (4000000, "eaglei_2024"),
    "06071": (900000, "eaglei_2024"),
    "06059": (40000, "eaglei_2024"),
    "06111": (20000, "eaglei_2024"),
}


def load_synthetic_bronze(con: duckdb.DuckDBPyConnection, readings: list[tuple]) -> None:
    for year, columns in YEAR_COLUMNS.items():
        con.execute(
            f"CREATE OR REPLACE TABLE {SCHEMA}.bronze_eaglei_{year} "
            f"({', '.join(f'{c} VARCHAR' for c in columns)}, source_file VARCHAR, loaded_at TIMESTAMP)"
        )
    for fips, ts, value, _ in readings:
        county, state, total = COUNTIES[fips]
        year = int(ts[:4])
        row = [fips, county, state, str(value), ts] + ([total] if year == 2024 else [])
        placeholders = ", ".join("?" for _ in row)
        con.execute(
            f"INSERT INTO {SCHEMA}.bronze_eaglei_{year} VALUES ({placeholders}, ?, current_timestamp)",
            row + [f"synthetic_{year}.csv"],
        )
    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.bronze_mcc "
        "(county_fips VARCHAR, customers VARCHAR, source_file VARCHAR, loaded_at TIMESTAMP)"
    )
    con.executemany(
        f"INSERT INTO {SCHEMA}.bronze_mcc VALUES (?, ?, 'synthetic_mcc.csv', current_timestamp)",
        MCC_ROWS,
    )
    con.execute(
        f"CREATE OR REPLACE TABLE {SCHEMA}.bronze_eia861_sales (data_year VARCHAR, part VARCHAR, "
        "state VARCHAR, ownership VARCHAR, total_customers VARCHAR, source_file VARCHAR, loaded_at TIMESTAMP)"
    )
    con.executemany(
        f"INSERT INTO {SCHEMA}.bronze_eia861_sales VALUES (?, ?, ?, ?, ?, 'synthetic_sales.parquet', current_timestamp)",
        EIA_SALES_ROWS,
    )


def run_synthetic(cfg: dict) -> bool:
    print("== Synthetic tests ==")
    readings = READINGS + low_span_readings(cfg) + plateau_readings()
    con = connect(cfg, None)
    load_reference_bronze(con, None)
    load_synthetic_bronze(con, readings)
    run_silver(con, cfg, verbose=False)

    failures = []
    rows = con.execute(
        f"""
        SELECT fips_code, strftime(reading_time, '%Y-%m-%d %H:%M:%S'), customers_out,
               state_abbr, census_region, fema_region, pr_region, {", ".join(FLAGS)}
        FROM {SCHEMA}.silver_outages
        """
    ).fetchall()
    actual = {(r[0], r[1]): r for r in rows}

    expected = {}
    for fips, ts, value, flag in readings:
        if flag == "removed":
            continue
        slot = ts[:14] + f"{int(ts[14:16]) // 15 * 15:02d}:00"
        expected[(fips, slot)] = (value, flag)

    if set(actual) != set(expected):
        failures.append(
            f"silver rows: missing {sorted(set(expected) - set(actual))}, "
            f"unexpected {sorted(set(actual) - set(expected))}"
        )
    for key, (value, flag) in sorted(expected.items()):
        row = actual.get(key)
        if row is None:
            continue
        flags = dict(zip(FLAGS, row[7:], strict=True))
        set_flags = [name for name, on in flags.items() if on]
        want = [flag] if flag else []
        if row[2] != value or set_flags != want:
            failures.append(f"{key}: value {row[2]} flags {set_flags}, expected {value} {want}")

    for key, row in actual.items():
        if row[3] is None:
            failures.append(f"{key}: no region match")
    pr = actual.get(("72127", "2024-09-18 06:00:00"))
    if pr and (pr[4], pr[5], pr[6]) != ("Territory", 2, "San Juan"):
        failures.append(f"Puerto Rico region columns: {pr[4:7]}")
    if actual.get(("48201", "2024-07-08 19:15:00"), [None] * 7)[6] is not None:
        failures.append("pr_region must be NULL outside Puerto Rico")

    dim = {
        r[0]: (r[1], r[2], r[3])
        for r in con.execute(f"SELECT * FROM {SCHEMA}.dim_county_customers").fetchall()
    }
    for fips, (customers, source) in EXPECTED_DIM.items():
        got = dim.get(fips)
        if got != (customers, source, customers is not None):
            failures.append(
                f"dim {fips}: {got}, expected {(customers, source, customers is not None)}"
            )
    if set(dim) != set(EXPECTED_DIM):
        failures.append(f"dim rows: {sorted(dim)}")

    stages_left = [
        row[0]
        for row in con.execute(
            "SELECT table_name FROM duckdb_tables() WHERE table_name LIKE 'silver%stage' "
            "UNION ALL SELECT view_name FROM duckdb_views() WHERE view_name LIKE 'silver%view'"
        ).fetchall()
    ]
    if stages_left:
        failures.append(f"stage tables or views not dropped: {stages_left}")

    if failures:
        print(f"  FAILED: {len(failures)} problems")
        for failure in failures:
            print(f"  - {failure}")
    else:
        print(
            f"  passed: {len(expected)} readings and {len(EXPECTED_DIM)} denominators as expected"
        )
    print()
    con.close()
    return not failures


def report(con: duckdb.DuckDBPyConnection, years: list[int]) -> None:
    print("Normalize (D-018 to D-020, D-032): rows in bronze and silver")
    rows = []
    for year in years:
        value = YEAR_COLUMNS[year][3]
        bronze, off_grid, empty = con.execute(
            f"""
            WITH t AS (SELECT CAST(run_start_time AS TIMESTAMP) AS ts, {value} AS value
                       FROM {SCHEMA}.bronze_eaglei_{year})
            SELECT COUNT(*), COUNT(*) FILTER (WHERE MINUTE(ts) % 15 <> 0 OR SECOND(ts) <> 0),
                   COUNT(*) FILTER (WHERE value IS NULL)
            FROM t
            """
        ).fetchone()
        silver, empty_slots = con.execute(
            f"""
            SELECT (SELECT COUNT(*) FROM {SCHEMA}.silver_outages WHERE year = {year}),
                   (SELECT COUNT(*) FROM {SCHEMA}.silver_empty_slots WHERE year = {year})
            """
        ).fetchone()
        rows.append((year, bronze, off_grid, empty, bronze - empty - silver, silver, empty_slots))
    print_table(
        [
            "year",
            "bronze rows",
            "floored",
            "empty values (D-103)",
            "duplicates removed",
            "silver rows",
            "empty slots",
        ],
        rows,
    )

    print("Rules in D-031 order: readings flagged, and valid readings left after each step")
    rows = con.execute(
        f"""
        SELECT
            year,
            COUNT(*) AS readings,
            COUNT_IF(is_dropout) AS dropout,
            COUNT(*) - COUNT_IF(is_dropout) AS after_dropout,
            COUNT_IF(is_spike) AS spike,
            COUNT(*) - COUNT_IF(is_dropout OR is_spike) AS after_spike,
            COUNT_IF(is_implausible) AS implausible,
            COUNT(*) - COUNT_IF(is_dropout OR is_spike OR is_implausible) AS after_implausible,
            COUNT_IF(is_plateau) AS plateau,
            COUNT(*) - COUNT_IF(is_dropout OR is_spike OR is_implausible OR is_plateau) AS valid,
            COUNT_IF(is_overcount) AS overcount_capped
        FROM {SCHEMA}.silver_outages
        GROUP BY year
        ORDER BY year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "readings",
            "dropout",
            "left",
            "spike",
            "left",
            "implausible",
            "left",
            "plateau",
            "valid",
            "overcount (capped)",
        ],
        rows,
    )

    print("Counties with at least one flagged reading")
    rows = con.execute(
        f"""
        SELECT s.year,
               COUNT(DISTINCT s.fips_code) FILTER (WHERE s.is_dropout),
               COUNT(DISTINCT s.fips_code) FILTER (WHERE s.is_spike),
               COUNT(DISTINCT s.fips_code) FILTER (WHERE s.is_implausible),
               COUNT(DISTINCT s.fips_code) FILTER (WHERE s.is_plateau),
               COUNT(DISTINCT s.fips_code) FILTER (WHERE s.is_overcount),
               COUNT(*) FILTER (WHERE NOT s.is_dropout AND s.customers_out > d.customers)
        FROM {SCHEMA}.silver_outages AS s
        LEFT JOIN {SCHEMA}.dim_county_customers AS d USING (fips_code)
        GROUP BY s.year
        ORDER BY s.year
        """
    ).fetchall()
    print_table(
        [
            "year",
            "dropout",
            "spike",
            "implausible",
            "plateau",
            "overcount",
            "readings above denominator",
        ],
        rows,
    )

    print("Spike readings")
    rows = con.execute(
        f"""
        SELECT s.fips_code, s.county, s.state_abbr, s.reading_time, s.customers_out, d.customers
        FROM {SCHEMA}.silver_outages AS s
        JOIN {SCHEMA}.dim_county_customers AS d USING (fips_code)
        WHERE s.is_spike
        ORDER BY s.reading_time
        """
    ).fetchall()
    print_table(
        ["fips", "county", "state", "reading_time", "customers_out", "denominator"],
        rows,
    )

    print("Denominators (D-021, D-022, D-029): counties and silver rows per branch")
    year_cols = ", ".join(f"COUNT(*) FILTER (WHERE s.year = {y})" for y in years)
    rows = con.execute(
        f"""
        SELECT d.denominator_source, COUNT(DISTINCT d.fips_code), {year_cols}
        FROM {SCHEMA}.dim_county_customers AS d
        LEFT JOIN {SCHEMA}.silver_outages AS s USING (fips_code)
        GROUP BY d.denominator_source
        ORDER BY 2 DESC
        """
    ).fetchall()
    print_table(["source", "counties"] + [f"rows {y}" for y in years], rows)

    rows = con.execute(
        f"""
        SELECT d.fips_code, ANY_VALUE(s.county), ANY_VALUE(s.state_abbr), d.customers,
               d.denominator_source
        FROM {SCHEMA}.dim_county_customers AS d
        LEFT JOIN {SCHEMA}.silver_outages AS s USING (fips_code)
        WHERE d.denominator_source NOT IN ('eaglei_2024')
        GROUP BY ALL
        ORDER BY d.denominator_source, d.fips_code
        """
    ).fetchall()
    print_table(["fips", "county", "state", "customers", "source"], rows)

    print("Checks")
    rows = con.execute(
        f"""
        SELECT
            COUNT(*) FILTER (WHERE state_abbr IS NULL) AS no_region,
            COUNT(*) FILTER (WHERE pr_region IS NOT NULL) AS pr_rows,
            COUNT(DISTINCT pr_region) AS pr_regions,
            COUNT(*) - COUNT(DISTINCT (fips_code, reading_time)) AS duplicate_slots,
            COUNT(*) FILTER (WHERE MINUTE(reading_time) % 15 <> 0) AS off_grid,
            COUNT(*) FILTER (WHERE (is_dropout::INT + is_spike::INT + is_implausible::INT
                                    + is_plateau::INT + is_overcount::INT) > 1) AS multi_flag
        FROM {SCHEMA}.silver_outages
        """
    ).fetchall()
    print_table(
        [
            "no region",
            "PR rows",
            "PR regions",
            "duplicate slots",
            "off grid",
            "two flags",
        ],
        rows,
    )

    cases = [
        ("Harris dropout", "48201", "2024-07-10 00:15:00", "2024-07-10 02:15:00"),
        ("Harris rule order", "48201", "2024-07-09 15:00:00", "2024-07-09 16:30:00"),
        ("Cochise spike", "04003", "2024-07-03 22:00:00", "2024-07-03 23:00:00"),
        ("Los Angeles plateau", "06037", "2025-01-08 20:00:00", "2025-01-08 23:30:00"),
    ]
    for name, fips, start, end in cases:
        rows = con.execute(
            f"""
            SELECT reading_time, customers_out, {", ".join(FLAGS)}
            FROM {SCHEMA}.silver_outages
            WHERE fips_code = ? AND reading_time BETWEEN ? AND ?
            ORDER BY reading_time
            """,
            [fips, start, end],
        ).fetchall()
        if rows:
            print(f"{name} ({fips})")
            print_table(
                [
                    "reading_time",
                    "customers_out",
                    "dropout",
                    "spike",
                    "implausible",
                    "plateau",
                    "overcount",
                ],
                rows,
            )


def run_month(cfg: dict, month: str) -> None:
    year = int(month[:4])
    print(f"== One month of real data: {month} ==")
    raw = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    con = connect(cfg, None)
    load_reference_bronze(con, raw / "metadata" / "MCC.csv")
    load_source_bronze(con, cfg)
    for y in YEAR_COLUMNS:
        path = raw / str(y) / cfg["eaglei"]["outage_file_pattern"].format(year=y)
        where = f"WHERE run_start_time LIKE '{month}%'" if y == year else "LIMIT 0"
        load_year_bronze(con, y, path, where)
    run_silver(con, cfg, verbose=True)
    print("  Denominators here come from this month only, so they can differ from the full run.\n")
    report(con, [year])
    con.close()


def earlier_years(con: duckdb.DuckDBPyConnection, cfg: dict, load_year: int) -> list[tuple]:
    """Rows and a hash of every column per year before the load year, split at the rewrite window."""
    rewrite_from = sql_params(cfg)["silver_rewrite_from"]
    return con.execute(
        f"""
        SELECT year, reading_time < {rewrite_from} AS before_window, COUNT(*), SUM(hash(s))
        FROM {SCHEMA}.silver_outages AS s
        WHERE year < {load_year}
        GROUP BY ALL
        ORDER BY ALL
        """
    ).fetchall()


def compare_earlier_years(
    con: duckdb.DuckDBPyConnection, cfg: dict, load_year: int, before: list[tuple]
) -> bool:
    """D-107: rows before the rewrite window and earlier denominators must come through unchanged."""
    after = {
        (year, side): (rows, checksum)
        for year, side, rows, checksum in earlier_years(con, cfg, load_year)
    }
    table = []
    unchanged = True
    for year, side, rows, checksum in before:
        rows_after, checksum_after = after.get((year, side), (0, None))
        same = rows == rows_after and checksum == checksum_after
        unchanged = unchanged and (same or not side)
        table.append(
            (year, "before" if side else "rewrite", rows, rows_after, "yes" if same else "no")
        )
    print("== Earlier years before and after the load ==")
    print_table(["year", "window", "rows before", "rows after", "same checksum"], table)
    changed = con.execute(
        f"SELECT COUNT(*) FROM (FROM dim_before EXCEPT FROM {SCHEMA}.dim_county_customers)"
    ).fetchone()[0]
    added = con.execute(
        f"SELECT COUNT(*) FROM (SELECT fips_code FROM {SCHEMA}.dim_county_customers "
        "EXCEPT SELECT fips_code FROM dim_before)"
    ).fetchone()[0]
    print(f"Denominators: {changed} earlier rows changed, {added} counties added.\n")
    return unchanged and changed == 0


def run_all_years(cfg: dict, incremental: bool) -> bool:
    raw = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    database = PROJECT_ROOT / cfg["duckdb"]["temp_directory"] / "silver_test.duckdb"
    years = sorted(int(year) for year in cfg["eaglei"]["years"])
    if incremental:
        print(f"== Incremental load of {years[-1]} ==")
        if not database.exists():
            sys.exit(f"{database} is missing. Run a full --all-years first.")
        load_years = years[-1:]
    else:
        print("== All study years ==")
        for leftover in (database, database.with_name(database.name + ".wal")):
            leftover.unlink(missing_ok=True)
        load_years = years
    con = connect(cfg, database)
    if incremental:
        before = earlier_years(con, cfg, years[-1])
        con.execute(f"CREATE TEMP TABLE dim_before AS FROM {SCHEMA}.dim_county_customers")
    load_reference_bronze(con, raw / "metadata" / "MCC.csv")
    load_source_bronze(con, cfg)
    for year in load_years:
        started = time.perf_counter()
        name = cfg["eaglei"]["outage_file_pattern"].format(year=year)
        load_year_bronze(con, year, raw / str(year) / name, "")
        print(f"  {time.perf_counter() - started:6.1f}s  bronze_eaglei_{year} loaded")
    started = time.perf_counter()
    run_silver(con, cfg, verbose=True, load="incremental" if incremental else "full")
    print(f"  {time.perf_counter() - started:6.1f}s  silver in total\n")
    unchanged = compare_earlier_years(con, cfg, years[-1], before) if incremental else True
    report(con, years)
    con.close()
    print(f"Kept {database.relative_to(PROJECT_ROOT).as_posix()} for follow-up queries.")
    return unchanged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--month", default="2024-07", help="month for the sample run, YYYY-MM")
    parser.add_argument("--all-years", action="store_true", help="also run on all study years")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="with --all-years, load only the newest year into the existing test database",
    )
    args = parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}", args.month) or int(args.month[:4]) not in YEAR_COLUMNS:
        parser.error(f"--month must be YYYY-MM within {sorted(YEAR_COLUMNS)}")
    if args.incremental and not args.all_years:
        parser.error("--incremental needs --all-years")

    cfg = load_config()
    if not run_synthetic(cfg):
        return 1
    run_month(cfg, args.month)
    if args.all_years and not run_all_years(cfg, args.incremental):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
