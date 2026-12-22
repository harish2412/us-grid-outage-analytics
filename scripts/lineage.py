"""Compare Unity Catalog lineage of the gold tables and marts with the repo (D-169).

Databricks records an edge in system.access.table_lineage each time a query reads one table to
write another. The script writes every edge into a gold table or a mart to
docs/databricks/lineage.csv and compares them with the edges the repo implies. For the marts those
are the parents in dbt/target/manifest.json. For gold they are the tables that each statement in
sql/databricks/ reads when it writes a gold table. It fails on an edge only one side has, except
for sources that are not tables, which the CSV lists as they are.

Usage:
    uv run python scripts/lineage.py
"""

from __future__ import annotations

import csv
import json
import re
import sys

from databricks import sql
from run_databricks import connection_values
from run_log import RunLog
from sql_params import PROJECT_ROOT

MANIFEST = PROJECT_ROOT / "dbt" / "target" / "manifest.json"
SQL_DIR = PROJECT_ROOT / "sql" / "databricks"
OUT = PROJECT_ROOT / "docs" / "databricks" / "lineage.csv"
WRITE = re.compile(
    r"(?:CREATE OR REPLACE TABLE|CREATE TABLE IF NOT EXISTS|INSERT INTO|MERGE INTO)\s+"
    r"(workspace\.outages\.gold_\w+)",
    re.IGNORECASE,
)
TABLE = re.compile(r"workspace\.outages(?:_marts)?\.\w+", re.IGNORECASE)
LINEAGE = """
SELECT
    COALESCE(source_table_full_name, LOWER(source_type) || ' ' || source_path, '') AS source,
    target_table_full_name AS target,
    DATE_FORMAT(MIN(event_time), "yyyy-MM-dd'T'HH:mm:ss'Z'") AS first_seen,
    DATE_FORMAT(MAX(event_time), "yyyy-MM-dd'T'HH:mm:ss'Z'") AS last_seen,
    COUNT(*) AS events
FROM system.access.table_lineage
WHERE target_table_catalog = 'workspace'
  AND (
      (target_table_schema = 'outages' AND target_table_name LIKE 'gold%')
      OR target_table_schema = 'outages_marts'
  )
GROUP BY ALL
"""


def sql_edges() -> set[tuple[str, str]]:
    edges = set()
    for path in sorted(SQL_DIR.glob("*.sql")):
        text = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
        for statement in text.split(";"):
            write = WRITE.match(statement.strip())
            if write:
                target = write.group(1).lower()
                edges |= {(s.lower(), target) for s in TABLE.findall(statement)} - {
                    (target, target)
                }
    return edges


def dbt_edges() -> set[tuple[str, str]]:
    if not MANIFEST.exists():
        sys.exit("dbt/target/manifest.json is missing. Run scripts/run_dbt.py parse first.")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    def relation(unique_id: str) -> str:
        node = manifest["sources"].get(unique_id) or manifest["nodes"][unique_id]
        name = node["identifier"] if node["resource_type"] == "source" else node["alias"]
        return f"{node['database']}.{node['schema']}.{name}".lower()

    return {
        (relation(parent), relation(node["unique_id"]))
        for node in manifest["nodes"].values()
        if node["resource_type"] == "model"
        for parent in node["depends_on"]["nodes"]
    }


def main() -> int:
    expected = {**{e: "sql" for e in sql_edges()}, **{e: "dbt" for e in dbt_edges()}}
    log = RunLog("lineage")
    try:
        host, http_path, token = connection_values()
        with (
            sql.connect(
                server_hostname=host, http_path=http_path, access_token=token
            ) as connection,
            connection.cursor() as cursor,
            log.step("read system.access.table_lineage") as step,
        ):
            cursor.execute(LINEAGE)
            seen = {(s, t): (first, last, n) for s, t, first, last, n in cursor.fetchall()}
            step.rows = len(seen)
    finally:
        log.summary()

    rows = []
    for edge in sorted(set(seen) | set(expected), key=lambda e: (e[1], e[0])):
        first, last, events = seen.get(edge, ("", "", 0))
        if not edge[0].startswith("workspace."):
            status = "source is not a table"
        elif edge not in seen:
            status = "only in the repo"
        elif edge not in expected:
            status = "only in lineage"
        else:
            status = "match"
        rows.append((*edge, expected.get(edge, ""), first, last, events, status))
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            ["source", "target", "expected_from", "first_seen", "last_seen", "events", "status"]
        )
        writer.writerows(rows)

    counts: dict[str, int] = {}
    for row in rows:
        counts[row[-1]] = counts.get(row[-1], 0) + 1
    log.info(f"Wrote {OUT.relative_to(PROJECT_ROOT).as_posix()} with {len(rows)} edges.")
    for status, count in sorted(counts.items()):
        log.info(f"  {status:<22} {count}")
    problems = [r for r in rows if r[-1] in ("only in the repo", "only in lineage")]
    for row in problems:
        log.info(f"  {row[-1]}: {row[0]} -> {row[1]}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
