"""Export the dbt marts for Power BI (D-142).

Small tables go to data/gold_exports/summary/ as CSV and are committed. The large ones go to
data/gold_exports/ as Parquet, which git ignores. Every table is sorted by its key, so a rerun on
the same marts writes the same bytes. manifest.json lists every file with its rows, SHA-256 and
column types, which the Power BI tables are typed from.

Usage:
    uv run python scripts/export_gold.py
    uv run python scripts/export_gold.py --check
--check reads no marts. It hashes the files on disk and fails if any differs from manifest.json.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pyarrow as pa
import pyarrow.parquet as pq
from databricks import sql
from run_analysis import ANALYSIS_DIR, Result, svi_summary
from run_databricks import connection_values
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT, load_config

MARTS = "workspace.outages_marts"
IMPORTANCE = PROJECT_ROOT / "docs" / "forecast" / "permutation_importance.csv"


class Export(NamedTuple):
    name: str
    query: str
    parquet: bool = False


EXPORTS = [
    Export("dim_year", f"SELECT DISTINCT year FROM {MARTS}.fct_year_totals ORDER BY year"),
    Export("dim_date", f"SELECT * FROM {MARTS}.dim_date ORDER BY date_day"),
    Export("dim_state", f"SELECT * FROM {MARTS}.dim_state ORDER BY state_abbr"),
    Export("dim_county", f"SELECT * FROM {MARTS}.dim_county ORDER BY fips_code"),
    Export("dim_event_type", f"SELECT * FROM {MARTS}.dim_event_type ORDER BY storm_event_type"),
    Export("dim_utility", f"SELECT * FROM {MARTS}.dim_utility ORDER BY utility_number"),
    Export("fct_year_totals", f"SELECT * FROM {MARTS}.fct_year_totals ORDER BY year, county_set"),
    Export("fct_state_year", f"SELECT * FROM {MARTS}.fct_state_year ORDER BY year, state_abbr"),
    Export(
        "fct_utility_reliability",
        f"SELECT * FROM {MARTS}.fct_utility_reliability ORDER BY year, utility_number, state_abbr",
    ),
    Export(
        "fct_oe417_incident",
        f"SELECT * FROM {MARTS}.fct_oe417_incident ORDER BY incident_id, state_abbr",
    ),
    Export(
        "quality_results",
        """
        WITH latest AS (
            SELECT layer, MAX(run_started_at) AS run_started_at
            FROM workspace.outages.gold_quality_results
            GROUP BY layer
        )
        SELECT q.*
        FROM workspace.outages.gold_quality_results AS q
        INNER JOIN latest AS l
            ON q.layer = l.layer AND q.run_started_at = l.run_started_at
        ORDER BY q.layer, q.check_type, q.check_name, q.table_name, q.year
        """,
    ),
    # The storm columns ride on the event rows, so a storm type filters events directly and the
    # model stays a star.
    Export(
        "fct_outage_events",
        f"""
        SELECT
            e.*,
            s.storm_event_type,
            s.is_matched,
            s.overlap_hours,
            s.match_approximate
        FROM {MARTS}.fct_outage_events AS e
        INNER JOIN {MARTS}.fct_event_storm AS s
            ON e.event_id = s.event_id
        ORDER BY e.event_id
        """,
        parquet=True,
    ),
    Export(
        "fct_county_year",
        f"SELECT * FROM {MARTS}.fct_county_year ORDER BY year, fips_code",
        parquet=True,
    ),
    Export(
        "fct_restoration_predictions",
        f"SELECT * FROM {MARTS}.fct_restoration_predictions ORDER BY event_id, model",
        parquet=True,
    ),
]


def text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def write_csv(path: Path, columns: list[str], rows: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows([text(v) for v in row] for row in rows)


def naive_utc(table: pa.Table) -> pa.Table:
    """Power Query reads a time zone as datetimezone. Every mart time is UTC, so drop the zone."""
    for i, field in enumerate(table.schema):
        if pa.types.is_timestamp(field.type) and field.type.tz is not None:
            table = table.set_column(
                i, field.name, table.column(i).cast(pa.timestamp(field.type.unit))
            )
    return table


def sql_types(description) -> list[list[str]]:
    """Column names and SQL types from a cursor, with precision and scale for decimals."""
    columns = []
    for name, type_code, _, _, precision, scale, _ in description:
        kind = f"decimal({precision},{scale})" if type_code == "decimal" else type_code
        columns.append([name, kind])
    return columns


def arrow_types(schema: pa.Schema) -> list[list[str]]:
    return [[field.name, str(field.type)] for field in schema]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def csv_rows(path: Path) -> int:
    with path.open(encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.reader(fh)) - 1


def svi_restoration(cursor, cfg: dict) -> Result:
    cursor.execute((ANALYSIS_DIR / "q6_svi_restoration.sql").read_text(encoding="utf-8"))
    columns = [d[0] for d in cursor.description]
    return svi_summary(Result(columns, [tuple(r) for r in cursor.fetchall()]), cfg)


def value_types(result: Result) -> list[list[str]]:
    """Types of a table built in Python, from the first value that is not empty."""
    names = {bool: "boolean", int: "bigint", float: "double", str: "string"}
    columns = []
    for i, name in enumerate(result.columns):
        value = next((row[i] for row in result.rows if row[i] is not None), "")
        kind = "decimal(18,4)" if isinstance(value, Decimal) else names[type(value)]
        columns.append([name, kind])
    return columns


def export(out_dir: Path, cfg: dict, log: RunLog) -> dict:
    host, http_path, token = connection_values()
    files = {}
    with sql.connect(server_hostname=host, http_path=http_path, access_token=token) as connection:
        cursor = connection.cursor()
        cursor.execute("SET TIME ZONE 'UTC'")
        for item in EXPORTS:
            with log.step(item.name) as step:
                cursor.execute(item.query)
                if item.parquet:
                    path = out_dir / f"{item.name}.parquet"
                    table = naive_utc(cursor.fetchall_arrow())
                    pq.write_table(table, path, compression="zstd")
                    rows, columns = table.num_rows, arrow_types(table.schema)
                else:
                    path = out_dir / "summary" / f"{item.name}.csv"
                    columns = sql_types(cursor.description)
                    data = [tuple(r) for r in cursor.fetchall()]
                    write_csv(path, [c[0] for c in columns], data)
                    rows = len(data)
                files[path.relative_to(out_dir).as_posix()] = (rows, columns)
                step.rows = rows
        with log.step("svi_restoration") as step:
            result = svi_restoration(cursor, cfg)
            write_csv(out_dir / "summary" / "svi_restoration.csv", result.columns, result.rows)
            files["summary/svi_restoration.csv"] = (len(result.rows), value_types(result))
            step.rows = len(result.rows)
    shutil.copyfile(IMPORTANCE, out_dir / "summary" / "forecast_importance.csv")
    files["summary/forecast_importance.csv"] = (
        csv_rows(IMPORTANCE),
        [["predicts", "string"], ["feature", "string"]]
        + [[name, "decimal(10,4)"] for name in ("log_error_rise", "log_error_rise_sd")],
    )
    return files


def manifest_entries(out_dir: Path, files: dict) -> dict:
    return {
        name: {
            "rows": rows,
            "bytes": (out_dir / name).stat().st_size,
            "sha256": sha256(out_dir / name),
            "columns": columns,
        }
        for name, (rows, columns) in sorted(files.items())
    }


def check(out_dir: Path, manifest: dict, log: RunLog) -> list[str]:
    problems = []
    for name, entry in manifest["files"].items():
        path = out_dir / name
        if not path.exists():
            problems.append(f"{name} is missing")
        elif sha256(path) != entry["sha256"]:
            problems.append(f"{name} differs from the manifest")
    for problem in problems:
        log.info(problem)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only compare files with manifest")
    args = parser.parse_args()
    cfg = load_config()
    out_dir = PROJECT_ROOT / cfg["powerbi"]["export_dir"]
    manifest_path = out_dir / "manifest.json"
    log = RunLog("export_gold")
    try:
        if args.check:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            problems = check(out_dir, manifest, log)
            log.info(f"{len(manifest['files']) - len(problems)} of {len(manifest['files'])} match.")
            return 1 if problems else 0
        previous = {}
        if manifest_path.exists():
            previous = json.loads(manifest_path.read_text(encoding="utf-8"))["files"]
        entries = manifest_entries(out_dir, export(out_dir, cfg, log))
        manifest = {
            "description": "Power BI exports of the dbt marts (D-142). Check with "
            "scripts/export_gold.py --check.",
            "files": entries,
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        rows = [
            (
                name,
                e["rows"],
                f"{e['bytes'] / 1e6:.2f}",
                "new"
                if name not in previous
                else "same"
                if previous[name]["sha256"] == e["sha256"]
                else "changed",
            )
            for name, e in entries.items()
        ]
        log.info(format_table(["file", "rows", "MB", "against the last manifest"], rows))
        return 0
    finally:
        log.summary()


if __name__ == "__main__":
    sys.exit(main())
