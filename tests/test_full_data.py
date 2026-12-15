"""Rebuild the DuckDB test database from every download and check it against config (slow).

This runs the four test scripts on the real data in build order, then the quality gates, as
tasks.py test --real did before. CI has no downloads, so it skips these tests.
"""

from __future__ import annotations

import subprocess
import sys

import duckdb
import pytest
from sql_params import PROJECT_ROOT, load_config
from test_silver_duckdb import SCHEMA, YEAR_COLUMNS

pytestmark = pytest.mark.slow

RUNS = [
    ("test_silver_duckdb.py", "--all-years"),
    ("test_gold_events_duckdb.py", "--real"),
    ("test_sources_duckdb.py", "--real"),
    ("test_gold_storms_reliability_duckdb.py", "--real"),
    ("quality.py",),
]


def missing_inputs(cfg: dict) -> list[str]:
    raw = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    needed = [
        raw / str(year) / cfg["eaglei"]["outage_file_pattern"].format(year=year)
        for year in YEAR_COLUMNS
    ]
    needed += [
        PROJECT_ROOT / cfg["databricks"][key] for key in ("eia861_parquet_dir", "oe417_parquet_dir")
    ]
    return [path.relative_to(PROJECT_ROOT).as_posix() for path in needed if not path.exists()]


@pytest.fixture(scope="module")
def full_db():
    cfg = load_config()
    missing = missing_inputs(cfg)
    if missing:
        pytest.skip(f"needs the downloads and Parquet copies, missing {', '.join(missing)}")
    for name, *args in RUNS:
        done = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "scripts" / name), *args],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        assert done.returncode == 0, f"{name} failed\n{done.stdout[-4000:]}\n{done.stderr[-4000:]}"
    database = PROJECT_ROOT / cfg["duckdb"]["temp_directory"] / "silver_test.duckdb"
    con = duckdb.connect(str(database), read_only=True)
    yield cfg, con
    con.close()


def test_row_counts_match_config(full_db) -> None:
    cfg, con = full_db
    schema = SCHEMA.split(".")[1]
    for layer, tables in cfg["quality"]["expected_rows"].items():
        for table, expected in tables.items():
            count = con.execute(f"SELECT COUNT(*) FROM {schema}.{table}").fetchone()[0]
            assert count == expected, (
                f"{layer} table {table} has {count:,} rows, config expects {expected:,}"
            )


def test_top_event(full_db) -> None:
    """Harris during Hurricane Beryl stays the largest event (D-078)."""
    _, con = full_db
    top = con.execute(
        """
        SELECT event_id, duration_hours, peak_customers_out, customer_hours_lost
        FROM outages.gold_outage_events
        ORDER BY customer_hours_lost DESC
        LIMIT 1
        """
    ).fetchall()
    assert top == [("48201-202407081415", 255.25, 1660703, 137447054.25)]


def test_latest_quality_run_passed(full_db) -> None:
    _, con = full_db
    rows = con.execute(
        """
        WITH latest AS (
            SELECT layer, MAX(run_started_at) AS run_started_at
            FROM outages.gold_quality_results
            GROUP BY layer
        )
        SELECT q.layer, COUNT(*), COUNT(*) FILTER (WHERE NOT q.passed)
        FROM outages.gold_quality_results AS q
        INNER JOIN latest AS l
            ON l.layer = q.layer AND l.run_started_at = q.run_started_at
        GROUP BY q.layer
        ORDER BY q.layer
        """
    ).fetchall()
    assert rows == [("bronze", 40, 0), ("gold", 107, 0), ("silver", 34, 0)]
