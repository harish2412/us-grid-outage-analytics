"""Check that every mart matches its gold table exactly, in rows and key totals per year (D-117).

Run it after every dbt build. The table names come from the manifest of the last dbt run, so the
check covers the tables dbt built and read, on the engine it ran on. Float columns are summed as
DECIMAL(38, 6). A decimal sum is exact whatever order the engine adds the rows in, so every total
must be equal, not close. dim_date is a day spine, not a copy of gold, so the relationship tests
cover it.

Usage:
    uv run python scripts/reconcile_marts.py
    uv run python scripts/reconcile_marts.py --duckdb-path <dir>/workspace.duckdb --artifacts-dir <dir>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

import duckdb
from databricks import sql
from run_databricks import connection_values
from run_log import RunLog, format_table
from sql_params import PROJECT_ROOT

DEFAULT_ARTIFACTS = PROJECT_ROOT / "dbt" / "target"
DAY_SPINES = {"dim_date"}


def exact(column: str) -> str:
    return f"SUM(CAST({column} AS DECIMAL(38, 6)))"


def count_true(column: str) -> str:
    return f"SUM(CASE WHEN {column} THEN 1 ELSE 0 END)"


class Check(NamedTuple):
    mart: str
    source: str
    # Columns the totals are grouped by, usually the year.
    by: tuple[str, ...]
    totals: dict[str, str]
    # A dimension can hold one row per key of a gold table with many rows per key.
    source_rows: str = "COUNT(*)"
    source_filter: str = "TRUE"


CHECKS = [
    Check(
        "fct_outage_events",
        "gold_outage_events",
        ("year",),
        {
            "customer_hours_lost": exact("customer_hours_lost"),
            "customer_hours_lost_raw": exact("customer_hours_lost_raw"),
            "duration_hours": exact("duration_hours"),
            "empty_hours": exact("empty_hours"),
            "flat_reading_hours": exact("flat_reading_hours"),
            "peak_customers_out": "SUM(CAST(peak_customers_out AS BIGINT))",
            "ranking_eligible": count_true("ranking_eligible"),
            "spans_feed_gap": count_true("spans_feed_gap"),
            "spans_dropout": count_true("spans_dropout"),
            "implausible_readings": count_true("implausible_readings"),
        },
    ),
    Check(
        "fct_outage_events",
        "gold_event_restoration",
        ("year",),
        {
            "t90_hours": exact("t90_hours"),
            "t90_reached": count_true("t90_reached"),
        },
    ),
    Check(
        "fct_restoration_features",
        "gold_outage_events",
        ("year",),
        {},
    ),
    Check(
        "fct_event_storm",
        "gold_event_storm_match",
        ("year",),
        {
            "matched": count_true("storm_event_type <> 'unmatched'"),
            "match_approximate": count_true("match_approximate"),
            "overlap_hours": exact("overlap_hours"),
            "candidate_storms": "SUM(candidate_storms)",
            "storm_event_id": "SUM(storm_event_id)",
        },
    ),
    Check(
        "fct_county_year",
        "gold_county_reliability",
        ("year",),
        {
            "customer_hours_lost": exact("customer_hours_lost"),
            "customer_hours_per_1000": exact("customer_hours_per_1000"),
            "events": "SUM(events)",
            "customers": "SUM(customers)",
            "ranking_eligible": count_true("ranking_eligible"),
            "ranked": "COUNT(rank_in_year)",
            "in_fixed_cohort": count_true("in_fixed_cohort"),
            "geography_change": "COUNT(geography_change)",
        },
    ),
    Check(
        "fct_state_year",
        "gold_state_reliability",
        ("year",),
        {
            "customer_hours_lost": exact("customer_hours_lost"),
            "customer_hours_per_1000": exact("customer_hours_per_1000"),
            "events": "SUM(events)",
            "customers": "SUM(customers)",
            "counties_reporting": "SUM(counties_reporting)",
            "rank_in_year": "SUM(rank_in_year)",
        },
    ),
    Check(
        "fct_year_totals",
        "gold_year_totals",
        ("year", "county_set"),
        {
            "customer_hours_lost": exact("customer_hours_lost"),
            "customer_hours_per_1000": exact("customer_hours_per_1000"),
            "events": "SUM(events)",
            "customers": "SUM(customers)",
            "counties_reporting": "SUM(counties_reporting)",
        },
    ),
    Check(
        "fct_utility_reliability",
        "gold_utility_reliability",
        ("year",),
        {
            "customers": "SUM(customers)",
            "saidi_with_med": exact("saidi_with_med"),
            "saifi_with_med": exact("saifi_with_med"),
            "saidi_without_med": exact("saidi_without_med"),
            "saifi_without_med": exact("saifi_without_med"),
            "saidi_with_med_rank": "SUM(saidi_with_med_rank)",
        },
    ),
    Check(
        "fct_oe417_incident",
        "silver_oe417",
        ("year",),
        {
            "states": "COUNT(state_abbr)",
            "incidents": "COUNT(DISTINCT incident_id)",
            "restore_known": count_true("restore_known"),
            "is_weather": count_true("is_weather"),
            "demand_loss_mw": exact("demand_loss_mw"),
            "customers_affected": "SUM(customers_affected)",
        },
    ),
    # The Puerto Rico island total under 72000 is a state denominator, so dim_county leaves it out.
    Check(
        "dim_county",
        "dim_county_customers",
        (),
        {"customers": "SUM(customers)"},
        source_filter="fips_code <> '72000'",
    ),
    Check("dim_state", "bronze_state_regions", (), {}),
    Check(
        "dim_utility",
        "gold_utility_reliability",
        (),
        {},
        source_rows="COUNT(DISTINCT utility_number)",
    ),
    Check(
        "dim_event_type",
        "gold_event_storm_match",
        (),
        {},
        source_rows="COUNT(DISTINCT storm_event_type)",
    ),
]


def relations(manifest: dict) -> dict[str, str]:
    """Model and source names mapped to the tables dbt built and read."""
    names = {}
    for node in [*manifest["nodes"].values(), *manifest["sources"].values()]:
        if node["resource_type"] in {"model", "source"}:
            names[node["name"]] = node["relation_name"]
    return names


def totals_query(relation: str, check: Check, rows: str, where: str) -> str:
    columns = ", ".join([*check.by, rows, *check.totals.values()])
    group = f" GROUP BY {', '.join(check.by)}" if check.by else ""
    return f"SELECT {columns} FROM {relation} WHERE {where}{group}"


def fetch(cursor, statement: str, keys: int) -> dict:
    cursor.execute(statement)
    rows = [tuple(row) for row in cursor.fetchall()]
    return {row[:keys]: row[keys:] for row in rows}


def show(value: object) -> str:
    return "" if value is None else f"{value:,}"


def reconcile(cursor, manifest: dict, log: RunLog) -> bool:
    names = relations(manifest)
    models = {
        node["name"] for node in manifest["nodes"].values() if node["resource_type"] == "model"
    }
    missing = models - DAY_SPINES - {check.mart for check in CHECKS}
    if missing:
        log.info(f"No reconciliation check for {', '.join(sorted(missing))}. Add one to CHECKS.")
        return False

    ok = True
    for check in CHECKS:
        keys = len(check.by)
        mart = fetch(cursor, totals_query(names[check.mart], check, "COUNT(*)", "TRUE"), keys)
        gold = fetch(
            cursor,
            totals_query(names[check.source], check, check.source_rows, check.source_filter),
            keys,
        )
        metrics = ["rows", *check.totals]
        rows, differences = [], []
        for key in sorted(set(mart) | set(gold)):
            group = " ".join(str(part) for part in key)
            m, g = mart.get(key), gold.get(key)
            equal = m == g
            ok = ok and equal
            key_total = show(m[1]) if m and len(m) > 1 else ""
            same = sum(a == b for a, b in zip(m or (), g or (), strict=False))
            rows.append(
                (group, show(m[0] if m else None), key_total, f"{same}/{len(metrics)}", equal)
            )
            if not equal:
                for i, name in enumerate(metrics):
                    a = m[i] if m else None
                    b = g[i] if g else None
                    if a != b:
                        differences.append((group, name, show(a), show(b)))
        key_name = next(iter(check.totals), "")
        log.info(f"{check.mart} against {check.source}")
        by = " ".join(check.by) or "all rows"
        log.info(format_table([by, "rows", key_name, "equal", "match"], rows))
        if differences:
            log.info(format_table([by, "total", "mart", "gold"], differences))
        log.info()
    log.info("Every mart matches gold." if ok else "Some marts differ from gold.")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=DEFAULT_ARTIFACTS,
        help="the dbt target folder that holds manifest.json",
    )
    parser.add_argument("--duckdb-path", type=Path, help="the workspace.duckdb file dbt built on")
    args = parser.parse_args()
    manifest = json.loads((args.artifacts_dir / "manifest.json").read_text(encoding="utf-8"))
    engine = manifest["metadata"]["adapter_type"]

    log = RunLog("reconcile_marts")
    try:
        with log.step(f"reconcile marts on {engine}") as step:
            if engine == "duckdb":
                if args.duckdb_path is None:
                    sys.exit("The last dbt run used DuckDB, so pass --duckdb-path")
                with duckdb.connect(str(args.duckdb_path), read_only=True) as con:
                    ok = reconcile(con.cursor(), manifest, log)
            else:
                host, http_path, token = connection_values()
                with (
                    sql.connect(
                        server_hostname=host, http_path=http_path, access_token=token
                    ) as conn,
                    conn.cursor() as cursor,
                ):
                    ok = reconcile(cursor, manifest, log)
            step.rows = len(CHECKS)
            if not ok:
                step.status = "failed"
    finally:
        log.summary()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
