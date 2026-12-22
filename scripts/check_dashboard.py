"""Run the queries of the pipeline health dashboard and compare them with my published numbers (D-172).

The dashboard file in databricks/dashboards/ holds the SQL of each dataset. Each line of
docs/databricks/dashboard_checks.csv names a dataset, a row by its key and a column, with the value
that cell must hold and the decision it comes from. A value matches at the precision it is written
with, or within the tolerance when the line has one. The result of every line goes to
docs/databricks/dashboard_check_results.csv.

Usage:
    uv run python scripts/check_dashboard.py
"""

from __future__ import annotations

import csv
import json
import sys
from decimal import Decimal

from databricks import sql
from genie_benchmark import holds_value
from run_databricks import connection_values
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT

DASHBOARD = PROJECT_ROOT / "databricks" / "dashboards" / "pipeline_health.lvdash.json"
CHECKS = PROJECT_ROOT / "docs" / "databricks" / "dashboard_checks.csv"
RESULTS = PROJECT_ROOT / "docs" / "databricks" / "dashboard_check_results.csv"


def dataset_queries() -> dict[str, str]:
    dashboard = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    return {d["name"]: "".join(d["queryLines"]) for d in dashboard["datasets"]}


def matches(actual: object, expected: str, tolerance: str) -> bool:
    if actual is None:
        return False
    if tolerance:
        return abs(Decimal(str(actual)) - Decimal(expected)) <= Decimal(tolerance)
    return holds_value(str(actual), expected)


def compare(checks: list[dict], results: dict[str, list[dict]]) -> list[dict]:
    compared = []
    for check in checks:
        rows = results.get(check["dataset"], [])
        row = next((r for r in rows if str(r[check["key_column"]]) == check["key"]), None)
        actual = None if row is None else row.get(check["column"])
        compared.append(
            {
                **check,
                "actual": "" if actual is None else str(actual),
                "result": "match"
                if matches(actual, check["expected"], check["tolerance"])
                else "differs",
            }
        )
    return compared


def main() -> int:
    queries = dataset_queries()
    with CHECKS.open(encoding="utf-8", newline="") as f:
        checks = list(csv.DictReader(f))
    unknown = {c["dataset"] for c in checks} - set(queries)
    if unknown:
        sys.exit(f"dashboard_checks.csv names datasets the dashboard does not have: {unknown}")

    log = RunLog("check_dashboard")
    results: dict[str, list[dict]] = {}
    try:
        host, http_path, token = connection_values()
        with (
            sql.connect(
                server_hostname=host, http_path=http_path, access_token=token
            ) as connection,
            connection.cursor() as cursor,
        ):
            # The dashboard shows times in UTC, so the queries format them in UTC here too.
            cursor.execute("SET TIME ZONE 'UTC'")
            for name, query in queries.items():
                with log.step(name) as step:
                    cursor.execute(query)
                    columns = [c[0] for c in cursor.description]
                    results[name] = [dict(zip(columns, r, strict=True)) for r in cursor.fetchall()]
                    step.rows = len(results[name])
                    if not results[name]:
                        step.status = "failed"

        compared = compare(checks, results)
        with RESULTS.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(compared[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(compared)
        differs = [c for c in compared if c["result"] != "match"]
        log.info(
            format_table(
                ["dataset", "key", "column", "expected", "actual", "result"],
                [
                    (c["dataset"], c["key"], c["column"], c["expected"], c["actual"], c["result"])
                    for c in compared
                ],
            )
        )
        empty = [name for name, rows in results.items() if not rows]
        log.info(
            f"{len(compared) - len(differs)} of {len(compared)} values match, "
            f"{len(empty)} empty datasets. Wrote {RESULTS.relative_to(PROJECT_ROOT).as_posix()}"
        )
    finally:
        log.summary()
    return 1 if differs or empty else 0


if __name__ == "__main__":
    sys.exit(main())
