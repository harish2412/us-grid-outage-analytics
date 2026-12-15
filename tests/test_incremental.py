"""D-107: an incremental load gives the same silver and gold as a full rebuild.

Three synthetic counties have an outage that runs across New Year. One database loads 2024 with
a full load and then 2025 with an incremental load. The other loads both years at once.
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta

import duckdb
import pytest
from conftest import isolated_config
from sql_params import sql_params
from test_gold_events_duckdb import run_gold
from test_silver_duckdb import SCHEMA, YEAR_COLUMNS, connect, load_reference_bronze, run_silver

# fips: county, state, total_customers on the 2024 rows, which become the denominators.
COUNTIES = {
    "48201": ("Harris", "Texas", 1344930),
    "01001": ("Autauga", "Alabama", 30000),
    "13121": ("Fulton", "Georgia", 500000),
}
NEW_YEAR = datetime(2025, 1, 1)
LONG_LOWS = (datetime(2024, 12, 31, 16, 0), datetime(2024, 12, 31, 23, 45))
EMPTY_SLOT = datetime(2025, 1, 1, 2, 0)
COMPARED = ["silver_outages", "silver_empty_slots", "dim_county_customers", "gold_outage_events"]


def slots(start: datetime, end: datetime) -> list[datetime]:
    count = int((end - start) / timedelta(minutes=15)) + 1
    return [start + timedelta(minutes=15 * i) for i in range(count)]


def readings() -> list[tuple[str, datetime, int | None]]:
    rows = []
    # Harris: a feed dropout of 8 hours that only recovers after midnight. The lows count as a
    # dropout under the long D-078 span once the 2025 readings show the recovery.
    for ts in slots(datetime(2024, 12, 31, 10, 0), datetime(2025, 1, 1, 4, 0)):
        if ts < LONG_LOWS[0]:
            value = 50000
        elif ts <= LONG_LOWS[1]:
            value = 1000
        else:
            value = 48000
        rows.append(("48201", ts, value))
    # Autauga: one low reading in the last slot of 2024, a D-026 dropout.
    for ts in slots(datetime(2024, 12, 31, 22, 0), datetime(2025, 1, 1, 1, 0)):
        value = 20 if ts == datetime(2024, 12, 31, 23, 45) else (500 if ts < NEW_YEAR else 450)
        rows.append(("01001", ts, value))
    # Fulton: a steady outage across midnight with one empty 2025 value inside it (D-104).
    for ts in slots(datetime(2024, 12, 31, 20, 0), datetime(2025, 1, 1, 6, 0)):
        rows.append(("13121", ts, None if ts == EMPTY_SLOT else 5000))
    return rows


def load_bronze(con: duckdb.DuckDBPyConnection, years: set[int]) -> None:
    for year, columns in YEAR_COLUMNS.items():
        con.execute(
            f"CREATE TABLE IF NOT EXISTS {SCHEMA}.bronze_eaglei_{year} "
            f"({', '.join(f'{c} VARCHAR' for c in columns)}, source_file VARCHAR, loaded_at TIMESTAMP)"
        )
    for fips, ts, value in readings():
        if ts.year not in years:
            continue
        county, state, total = COUNTIES[fips]
        row = [fips, county, state, None if value is None else str(value), str(ts)]
        if ts.year == 2024:
            row.append(str(total))
        placeholders = ", ".join("?" for _ in row)
        con.execute(
            f"INSERT INTO {SCHEMA}.bronze_eaglei_{ts.year} VALUES ({placeholders}, ?, current_timestamp)",
            [*row, f"synthetic_{ts.year}.csv"],
        )


def load_dimensions(con: duckdb.DuckDBPyConnection) -> None:
    load_reference_bronze(con, None)
    con.execute(
        f"CREATE TABLE {SCHEMA}.bronze_mcc "
        "(county_fips VARCHAR, customers VARCHAR, source_file VARCHAR, loaded_at TIMESTAMP)"
    )
    for fips, (_, _, total) in COUNTIES.items():
        con.execute(
            f"INSERT INTO {SCHEMA}.bronze_mcc VALUES (?, ?, 'synthetic_mcc.csv', current_timestamp)",
            [fips, str(total)],
        )
    con.execute(
        f"CREATE TABLE {SCHEMA}.bronze_eia861_sales (data_year VARCHAR, part VARCHAR, "
        "state VARCHAR, ownership VARCHAR, total_customers VARCHAR, source_file VARCHAR, "
        "loaded_at TIMESTAMP)"
    )


def table_rows(con: duckdb.DuckDBPyConnection, table: str) -> list[tuple]:
    return con.execute(f"SELECT * FROM {SCHEMA}.{table} ORDER BY ALL").fetchall()


def long_low_dropouts(con: duckdb.DuckDBPyConnection) -> list[bool]:
    return [
        row[0]
        for row in con.execute(
            f"""
            SELECT is_dropout FROM {SCHEMA}.silver_outages
            WHERE fips_code = '48201' AND reading_time BETWEEN ? AND ?
            ORDER BY reading_time
            """,
            list(LONG_LOWS),
        ).fetchall()
    ]


@pytest.fixture(scope="module")
def builds(tmp_path_factory: pytest.TempPathFactory) -> dict:
    cfg = isolated_config(tmp_path_factory.mktemp("incremental"))

    full = connect(cfg, None)
    load_dimensions(full)
    load_bronze(full, {2024, 2025})
    run_silver(full, cfg, verbose=False)
    run_gold(full, cfg)

    incremental = connect(cfg, None)
    load_dimensions(incremental)
    load_bronze(incremental, {2024})
    run_silver(incremental, cfg, verbose=False)
    before = long_low_dropouts(incremental)
    load_bronze(incremental, {2025})
    run_silver(incremental, cfg, verbose=False, load="incremental")
    run_gold(incremental, cfg)

    yield {"cfg": cfg, "full": full, "incremental": incremental, "dropouts_before": before}
    full.close()
    incremental.close()


@pytest.mark.parametrize("table", COMPARED)
def test_incremental_matches_full(builds: dict, table: str) -> None:
    assert table_rows(builds["incremental"], table) == table_rows(builds["full"], table)


def test_rewrite_window_flags_late_readings(builds: dict) -> None:
    # Before 2025 arrives the 8-hour low has no recovery, so it reads as real. The incremental
    # load rewrites those 2024 rows once the recovery shows up.
    assert builds["dropouts_before"] == [False] * 32
    assert long_low_dropouts(builds["incremental"]) == [True] * 32


def test_new_year_outages_stay_one_event(builds: dict) -> None:
    con = builds["incremental"]
    events = con.execute(
        f"""
        SELECT fips_code, COUNT(*), MIN(event_start), MAX(event_end), MAX(empty_hours)
        FROM {SCHEMA}.gold_outage_events
        GROUP BY fips_code
        ORDER BY fips_code
        """
    ).fetchall()
    assert [(e[0], e[1]) for e in events] == [("01001", 1), ("13121", 1), ("48201", 1)]
    for _, _, start, end, _ in events:
        assert start < NEW_YEAR < end
    assert events[1][4] == 0.25


def test_window_must_cover_the_longest_dropout(builds: dict) -> None:
    # The long D-078 span is 480 minutes, plus a recovery slot and a spike neighbour.
    cfg = copy.deepcopy(builds["cfg"])
    cfg["eaglei"]["incremental"]["lookback_hours"] = 8
    with pytest.raises(ValueError, match="lookback_hours must cover at least 510 minutes"):
        sql_params(cfg)
