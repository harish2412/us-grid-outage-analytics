"""Run the quality checks in sql/databricks/90_quality_checks.sql and stop when one fails (D-085).

scripts/run_databricks.py uses sections() and gate() after each layer it builds. Run on its own,
this script checks the DuckDB test database, one layer at a time in the same order, and writes
the results to its gold_quality_results table.

Usage:
    uv run python scripts/quality.py
    uv run python scripts/quality.py --database data/raw/_duckdb_tmp/<copy>.duckdb
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT, load_config, render_sql, split_statements
from test_silver_duckdb import SCHEMA, connect

QUALITY_SQL = PROJECT_ROOT / "sql" / "databricks" / "90_quality_checks.sql"
RESULTS = f"{SCHEMA}.gold_quality_results"
SECTION = re.compile(r"^-- section (\w+)\n", re.MULTILINE)
# The sections that check each layer, in the order the layers are built.
LAYER_SECTIONS = {"bronze": ["bronze"], "silver": ["silver"], "gold": ["gold", "footnotes"]}
FAILED_HEADERS = ["type", "check", "table", "year", "value", "min", "max", "description"]


def run_timestamp() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")


def split_sections(text: str) -> dict[str, list[str]]:
    parts = SECTION.split(text)
    return {
        name: split_statements(body) for name, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def sections(cfg: dict, run_started_at: str) -> dict[str, list[str]]:
    text = render_sql(QUALITY_SQL, cfg, run_started_at=f"TIMESTAMP '{run_started_at}'")
    return split_sections(text)


def gate(cursor, layer: str, run_started_at: str, log: RunLog) -> int:
    """Read this run's results for one layer and stop the run when a check failed."""
    cursor.execute(
        f"""
        SELECT check_type, check_name, table_name, year, value, min_value, max_value,
               description, passed
        FROM {RESULTS}
        WHERE run_started_at = TIMESTAMP '{run_started_at}' AND layer = '{layer}'
        ORDER BY check_type, check_name, table_name, year
        """
    )
    results = cursor.fetchall()
    failed = [row[:8] for row in results if row[8] is False]
    gated = sum(1 for row in results if row[8] is not None)
    log.info(
        f"Quality after the {layer} layer, {len(results)} checks, {gated} with limits, "
        f"{len(failed)} failed"
    )
    if not results:
        log.info(f"No quality results were written for the {layer} layer. The run stops here.")
        sys.exit(1)
    if failed:
        log.info(format_table(FAILED_HEADERS, failed))
        log.info(
            f"QUALITY GATE FAILED after the {layer} layer, so the run stops here. Every result "
            f"of this run is in {RESULTS} with run_started_at {run_started_at}."
        )
        sys.exit(1)
    return len(results)


def run_section(con, statements: list[str], log: RunLog) -> None:
    for stmt in statements:
        con.execute(stmt)
        log.info(f"  ran  {' '.join(stmt.split())[:90]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--database", type=Path, help="DuckDB file to check")
    args = parser.parse_args()
    cfg = load_config()
    database = (
        args.database or PROJECT_ROOT / cfg["duckdb"]["temp_directory"] / "silver_test.duckdb"
    )
    if not database.exists():
        sys.exit(f"{database} is missing. Build it with: uv run python tasks.py test --real")

    log = RunLog("quality")
    try:
        log.info(f"Quality checks on {database.as_posix()}")
        con = connect(cfg, database)
        run_started_at = run_timestamp()
        checks = sections(cfg, run_started_at)
        run_section(con, checks["setup"], log)
        for layer, names in LAYER_SECTIONS.items():
            with log.step(f"quality {layer}") as step:
                for name in names:
                    run_section(con, checks[name], log)
                step.rows = gate(con, layer, run_started_at, log)
        con.close()
        log.info(f"Every quality check passed. Run {run_started_at} is in {RESULTS}.")
    finally:
        log.summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
