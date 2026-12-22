"""Read Delta history and old table versions on Databricks, and show a restore on a scratch copy (D-166).

Commands
  history       write the data changes in the history of the main tables to
                docs/databricks/table_history.csv
  diff          compare two versions of one table row by row and write the rows that differ
  restore-demo  copy gold_outage_events into a scratch schema, delete its 2025 rows, restore the
                copy and check it against the real table, then drop the scratch schema

history and diff only read. restore-demo writes only inside the scratch schema and refuses any
other write. Databricks reads a version only within 168 hours of its commit and keeps history
entries for 30 days, so docs/databricks/time_travel/ keeps the comparisons that matter.

Usage:
    uv run python scripts/time_travel.py history
    uv run python scripts/time_travel.py diff --table gold_year_totals --key year county_set --before 14 --after 16
    uv run python scripts/time_travel.py restore-demo
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path
from string import Template

from databricks import sql
from run_databricks import connection_values
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT

COMPARE_SQL = PROJECT_ROOT / "sql" / "databricks" / "history" / "compare_versions.sql"
DOCS_DIR = PROJECT_ROOT / "docs" / "databricks"
HISTORY_CSV = DOCS_DIR / "table_history.csv"
HISTORY_TABLES = [
    "outages.silver_outages",
    "outages.gold_outage_events",
    "outages.gold_event_restoration",
    "outages.gold_year_totals",
    "outages_marts.fct_outage_events",
]
# Comments, tags and clustering keys are history entries too, but they change no rows.
METADATA_OPERATIONS = {"SET TBLPROPERTIES", "CHANGE COLUMN", "LIQUID TAGGING", "ADD CONSTRAINT"}
DEMO_SOURCE = "workspace.outages.gold_outage_events"
SCRATCH = "workspace.outages_scratch"
DEMO_COPY = f"{SCRATCH}.gold_outage_events"
# The row count and hash sum of the incremental proof (D-107).
CHECKSUM = "COUNT(*), SUM(CAST(XXHASH64(*) AS DECIMAL(38, 0)))"
WRITE = re.compile(
    r"^\s*(?:CREATE(?: OR REPLACE)? (?:TABLE|SCHEMA)(?: IF NOT EXISTS)?|DELETE FROM|RESTORE TABLE"
    r"|DROP (?:TABLE|SCHEMA)(?: IF EXISTS)?)\s+([\w.]+)",
    re.IGNORECASE,
)
OTHER_WRITE = re.compile(
    r"^\s*(?:INSERT|UPDATE|MERGE|ALTER|TRUNCATE|COMMENT|VACUUM|OPTIMIZE)\b", re.IGNORECASE
)


def connect():
    host, http_path, token = connection_values()
    return sql.connect(server_hostname=host, http_path=http_path, access_token=token)


def full_name(table: str) -> str:
    parts = table.split(".")
    return ".".join(["workspace", "outages"][: 3 - len(parts)] + parts)


def rows_of(cursor, statement: str) -> list[tuple]:
    cursor.execute(statement)
    return cursor.fetchall()


def history(cursor, log: RunLog) -> None:
    rows = []
    for table in HISTORY_TABLES:
        with log.step(f"history {table}") as step:
            # rows_written includes rows_copied, the rows kept from files the write replaced.
            entries = rows_of(
                cursor,
                f"""
                SELECT
                    version,
                    DATE_FORMAT(timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'"),
                    operation,
                    COALESCE(operationParameters.predicate, ''),
                    COALESCE(operationMetrics.numOutputRows, ''),
                    COALESCE(operationMetrics.numCopiedRows, ''),
                    COALESCE(operationMetrics.numDeletedRows, ''),
                    COALESCE(operationMetrics.numFiles, operationMetrics.numAddedFiles, ''),
                    COALESCE(operationMetrics.numRemovedFiles, '')
                FROM (DESCRIBE HISTORY {full_name(table)})
                """,
            )
            kept = [(table, *e) for e in entries if e[2] not in METADATA_OPERATIONS]
            rows += kept
            step.rows = len(kept)
    rows.sort(key=lambda r: (r[0], int(r[1])))
    header = [
        "table",
        "version",
        "committed_utc",
        "operation",
        "predicate",
        "rows_written",
        "rows_copied",
        "rows_deleted",
        "files_written",
        "files_removed",
    ]
    with HISTORY_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    log.info(
        f"Wrote {len(rows)} history rows to {HISTORY_CSV.relative_to(PROJECT_ROOT).as_posix()}"
    )


def columns_at(cursor, table: str, version: int) -> list[str]:
    cursor.execute(f"SELECT * FROM {table} VERSION AS OF {version} LIMIT 0")
    return [column[0] for column in cursor.description]


def diff(cursor, args: argparse.Namespace, log: RunLog) -> None:
    table = full_name(args.table)
    older = columns_at(cursor, table, args.before)
    newer = columns_at(cursor, table, args.after)
    shared = [c for c in older if c in newer]
    for side, only in (("older", set(older) - set(newer)), ("newer", set(newer) - set(older))):
        if only:
            log.info(f"Left out, only in the {side} version: {', '.join(sorted(only))}")
    key = args.key[0] if len(args.key) == 1 else f"CONCAT_WS('|', {', '.join(args.key)})"
    statement = Template(COMPARE_SQL.read_text(encoding="utf-8")).substitute(
        history_table=table,
        row_key=key,
        shared_columns=", ".join(shared),
        before_version=args.before,
        after_version=args.after,
        row_filter=args.where,
    )
    with log.step(f"diff {args.table} {args.before} to {args.after}") as step:
        found = rows_of(cursor, statement)
        step.rows = len(found)
    out = (
        args.out
        or DOCS_DIR
        / "time_travel"
        / f"diff_{args.table.split('.')[-1]}_v{args.before}_v{args.after}.csv"
    )
    counts: dict[str, int] = {}
    with out.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["row_key", "change_type", "column", "value_before", "value_after"])
        for row_key, change_type, before_json, after_json in found:
            counts[change_type] = counts.get(change_type, 0) + 1
            before, after = json.loads(before_json), json.loads(after_json)
            if change_type != "changed":
                writer.writerow(
                    [
                        row_key,
                        change_type,
                        "*",
                        before_json if before else "",
                        after_json if after else "",
                    ]
                )
                continue
            for column in shared:
                if before.get(column) != after.get(column):
                    writer.writerow(
                        [row_key, change_type, column, before.get(column), after.get(column)]
                    )
    log.info(format_table(["change", "rows"], sorted(counts.items())))
    out = out.resolve()
    log.info(
        f"Wrote {(out.relative_to(PROJECT_ROOT) if out.is_relative_to(PROJECT_ROOT) else out).as_posix()}"
    )


def scratch_only(statement: str) -> None:
    written = WRITE.match(statement)
    if OTHER_WRITE.match(statement) or (written and not written.group(1).startswith(SCRATCH)):
        sys.exit(f"Refusing a write outside {SCRATCH}:\n{statement}")


def demo_step(cursor, log: RunLog, name: str, statement: str, attempts: int = 3) -> list[tuple]:
    scratch_only(statement)
    with log.step(name):
        for attempt in range(1, attempts + 1):
            try:
                return rows_of(cursor, statement)
            except sql.Error as err:
                # Automatic compaction can commit on the copy between two statements, and then
                # Delta asks for the statement again (D-166).
                if "DELTA_CONCURRENT_WRITE" not in str(err) or attempt == attempts:
                    raise
                log.info(
                    f"  concurrent write by table maintenance, trying again ({attempt} of {attempts - 1})"
                )
                time.sleep(5)


def restore_demo(cursor, log: RunLog) -> bool:
    real_before = rows_of(cursor, f"SELECT {CHECKSUM} FROM {DEMO_SOURCE}")[0]
    results = [("real table before", *real_before)]
    try:
        demo_step(
            cursor,
            log,
            "create scratch schema",
            f"CREATE SCHEMA IF NOT EXISTS {SCRATCH} COMMENT "
            "'Scratch copies for scripts/time_travel.py restore-demo, dropped at the end of each run'",
        )
        # A deep clone copies the files, so nothing done to the copy can reach the real table.
        demo_step(
            cursor,
            log,
            "deep clone",
            f"CREATE OR REPLACE TABLE {DEMO_COPY} DEEP CLONE {DEMO_SOURCE}",
        )
        clone_version = max(
            v for (v,) in rows_of(cursor, f"SELECT version FROM (DESCRIBE HISTORY {DEMO_COPY})")
        )
        results.append(
            (
                "copy after the clone",
                *demo_step(cursor, log, "check copy", f"SELECT {CHECKSUM} FROM {DEMO_COPY}")[0],
            )
        )
        demo_step(
            cursor, log, "bad write, delete 2025", f"DELETE FROM {DEMO_COPY} WHERE year = 2025"
        )
        results.append(
            (
                "copy after the bad write",
                *demo_step(cursor, log, "check damage", f"SELECT {CHECKSUM} FROM {DEMO_COPY}")[0],
            )
        )
        demo_step(
            cursor, log, "restore", f"RESTORE TABLE {DEMO_COPY} TO VERSION AS OF {clone_version}"
        )
        results.append(
            (
                "copy after the restore",
                *demo_step(cursor, log, "check restore", f"SELECT {CHECKSUM} FROM {DEMO_COPY}")[0],
            )
        )
        operations = rows_of(
            cursor,
            f"SELECT version, operation FROM (DESCRIBE HISTORY {DEMO_COPY}) ORDER BY version",
        )
        log.info(format_table(["copy version", "operation"], operations))
    finally:
        demo_step(cursor, log, "drop scratch schema", f"DROP SCHEMA IF EXISTS {SCRATCH} CASCADE")
    real_after = rows_of(cursor, f"SELECT {CHECKSUM} FROM {DEMO_SOURCE}")[0]
    results.append(("real table after", *real_after))
    left = rows_of(
        cursor,
        f"SELECT COUNT(*) FROM workspace.information_schema.schemata WHERE schema_name = '{SCRATCH.split('.')[1]}'",
    )[0][0]
    log.info(format_table(["state", "rows", "hash sum"], results))
    checks = [
        (
            "copy matched the real table after the clone",
            tuple(results[1][1:]) == tuple(real_before),
        ),
        ("bad write removed the 2025 rows", results[2][1] < real_before[0]),
        (
            "restore brought back the same rows and hash",
            tuple(results[3][1:]) == tuple(real_before),
        ),
        ("real table unchanged", tuple(real_after) == tuple(real_before)),
        ("scratch schema dropped", left == 0),
    ]
    log.info(format_table(["check", "passed"], checks))
    return all(passed for _, passed in checks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("history", help="write docs/databricks/table_history.csv")
    compare = commands.add_parser("diff", help="compare two versions of one table")
    compare.add_argument("--table", required=True, help="table name, schema outages unless given")
    compare.add_argument(
        "--key", nargs="+", required=True, help="column or columns that identify a row"
    )
    compare.add_argument("--before", type=int, required=True, help="older Delta version")
    compare.add_argument("--after", type=int, required=True, help="newer Delta version")
    compare.add_argument("--where", default="TRUE", help="filter applied to both versions")
    compare.add_argument("--out", type=Path, help="CSV to write")
    commands.add_parser("restore-demo", help="clone, break, restore and drop a scratch copy")
    args = parser.parse_args()

    log = RunLog(f"time_travel_{args.command.replace('-', '_')}")
    passed = True
    try:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute("SET TIME ZONE 'UTC'")
            if args.command == "history":
                history(cursor, log)
            elif args.command == "diff":
                diff(cursor, args, log)
            else:
                passed = restore_demo(cursor, log)
    finally:
        log.summary()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
