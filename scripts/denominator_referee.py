"""Show what the EIA-861 referee (D-058) changes in the county denominators and the rankings.

Rebuilds silver and gold with the referee switched off in
data/raw/_duckdb_tmp/referee_off_test.duckdb and compares them with silver_test.duckdb, which
has it on (built by test_silver_duckdb.py --all-years and test_gold_events_duckdb.py --real).
Nothing outside data/raw/_duckdb_tmp/ changes.

Usage:
    uv run python scripts/denominator_referee.py
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pandas as pd
from profile_sources import read_eia_sheet
from sql_params import PROJECT_ROOT, load_config
from test_gold_events_duckdb import run_gold, silver_database
from test_silver_duckdb import connect, print_table, run_silver, sql_path

YEARS = [2022, 2023, 2024]
TOP_N = 25
CUSTOMER_PARTS = ("A", "B", "D")
BRONZE_TABLES = [
    "bronze_eaglei_2022",
    "bronze_eaglei_2023",
    "bronze_eaglei_2024",
    "bronze_mcc",
    "bronze_state_regions",
    "bronze_eia861_sales",
]


def eia_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    """State customer totals (Parts A, B and D) and customer-weighted SAIDI with MED per year."""
    raw_dir = PROJECT_ROOT / "data" / "raw" / "eia861"
    customers, saidi = [], []
    for year in YEARS:
        for sheet in ["States", "Territories"]:
            cols, rows, _, _ = read_eia_sheet(
                raw_dir / str(year) / f"Sales_Ult_Cust_{year}.xlsx", sheet
            )
            part, state, owner, count = (
                cols.index("Part"),
                cols.index("State"),
                cols.index("Ownership"),
                cols.index("TOTAL / Customers / Count"),
            )
            # EIA's Adjustment rows have a blank ownership and stand for small utilities on
            # the short form, so they stay in. Behind the Meter owners are not grid customers.
            customers += [
                (year, r[state], r[count])
                for r in rows
                if r[part] in CUSTOMER_PARTS and r[owner] != "Behind the Meter"
            ]
        for sheet in ["Reliability_States", "Reliability_Territories"]:
            cols, rows, _, _ = read_eia_sheet(
                raw_dir / str(year) / f"Reliability_{year}.xlsx", sheet
            )
            state = cols.index("State")
            pairs = [
                (
                    cols.index(
                        f"{std} Standard / All Events (With Major Event Days) / SAIDI (minutes per year)"
                    ),
                    cols.index(f"{std} Standard / Number of Customers"),
                )
                for std in ["IEEE", "Other"]
            ]
            for r in rows:
                for s, c in pairs:
                    if isinstance(r[s], (int, float)) and isinstance(r[c], (int, float)):
                        saidi.append((year, r[state], float(r[s]), float(r[c])))
                        break
    cust = (
        pd.DataFrame(customers, columns=["year", "state_abbr", "customers"])
        .groupby(["year", "state_abbr"], as_index=False)["customers"]
        .sum()
    )
    rel = pd.DataFrame(saidi, columns=["year", "state_abbr", "saidi", "customers"])
    rel["minutes"] = rel["saidi"] * rel["customers"]
    rel = rel.groupby(["year", "state_abbr"], as_index=False)[
        ["minutes", "customers"]
    ].sum()
    return cust, rel


def build_before(cfg: dict, database: Path) -> None:
    """Silver and gold as they were before D-058, from the bronze tables in silver_test.duckdb."""
    off = copy.deepcopy(cfg)
    # No state can be a billion times above EIA, so the referee picks no state.
    off["eaglei"]["cleaning"]["denominator"]["eia_referee_max_excess"] = 1e9
    database.unlink(missing_ok=True)
    con = connect(cfg, database)
    con.execute(f"ATTACH {sql_path(silver_database(cfg))} AS base (READ_ONLY)")
    for table in BRONZE_TABLES:
        con.execute(
            f"CREATE VIEW workspace.outages.{table} AS SELECT * FROM base.outages.{table}"
        )
    run_silver(con, off, verbose=True)
    run_gold(con, off, verbose=True)
    con.close()


def report(cfg: dict, cust: pd.DataFrame, rel: pd.DataFrame, database: Path) -> None:
    con = connect(cfg, None)
    # b is before the referee, a is after. Bronze and silver_outages come from a, because the
    # before database only holds views on it and the flags are the same on both sides.
    con.execute(f"ATTACH {sql_path(database)} AS b (READ_ONLY)")
    con.execute(f"ATTACH {sql_path(silver_database(cfg))} AS a (READ_ONLY)")
    con.register("cust", cust)
    con.register("rel", rel)
    con.execute(
        "CREATE TABLE regions AS SELECT state_fips, state_abbr FROM a.outages.bronze_state_regions"
    )

    print("== Denominator sources ==")
    print_table(
        ["source", "before", "after"],
        con.execute(
            """
            WITH s AS (
                SELECT denominator_source, 'b' AS side FROM b.outages.dim_county_customers
                UNION ALL
                SELECT denominator_source, 'a' FROM a.outages.dim_county_customers
            )
            SELECT denominator_source, COUNT_IF(side = 'b'), COUNT_IF(side = 'a')
            FROM s GROUP BY 1 ORDER BY 1
            """
        ).fetchall(),
    )

    print("== States, 2024 customer totals against EIA ==")
    print_table(
        [
            "state",
            "EIA",
            "EAGLE-I 2024",
            "ratio",
            "MCC",
            "ratio",
            "denominator before",
            "after",
            "change %",
            "counties to MCC",
            "kept 2024 on evidence",
        ],
        con.execute(
            """
            WITH bd AS (SELECT * FROM b.outages.dim_county_customers WHERE fips_code <> '72000'),
            ad AS (SELECT * FROM a.outages.dim_county_customers WHERE fips_code <> '72000'),
            c24 AS (
                SELECT fips_code, MAX(CAST(total_customers AS BIGINT)) AS customers
                FROM a.outages.bronze_eaglei_2024 GROUP BY 1
            ),
            mcc AS (
                SELECT LPAD(county_fips, 5, '0') AS fips_code, CAST(customers AS BIGINT) AS customers
                FROM a.outages.bronze_mcc WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
            ),
            per_state AS (
                SELECT r.state_abbr, r.state_fips,
                    (SELECT SUM(customers) FROM c24 WHERE SUBSTR(c24.fips_code, 1, 2) = r.state_fips) AS eaglei,
                    (SELECT SUM(customers) FROM mcc WHERE SUBSTR(mcc.fips_code, 1, 2) = r.state_fips) AS mcc,
                    (SELECT SUM(customers) FROM bd WHERE SUBSTR(bd.fips_code, 1, 2) = r.state_fips) AS den_b,
                    (SELECT SUM(customers) FROM ad WHERE SUBSTR(ad.fips_code, 1, 2) = r.state_fips) AS den_a,
                    (SELECT COUNT(*) FROM ad WHERE SUBSTR(ad.fips_code, 1, 2) = r.state_fips
                        AND denominator_source = 'mcc_referee') AS to_mcc,
                    (SELECT COUNT(*) FROM ad WHERE SUBSTR(ad.fips_code, 1, 2) = r.state_fips
                        AND denominator_source = 'eaglei_evidence') AS kept
                FROM regions AS r
            )
            SELECT p.state_abbr, c.customers, p.eaglei, ROUND(p.eaglei / c.customers, 3),
                   p.mcc, ROUND(p.mcc / c.customers, 3), p.den_b, p.den_a,
                   ROUND(100.0 * (p.den_a - p.den_b) / p.den_b, 1), p.to_mcc, p.kept
            FROM per_state AS p
            INNER JOIN cust AS c ON c.state_abbr = p.state_abbr AND c.year = 2024
            WHERE ABS(p.eaglei / c.customers - 1) > 0.10 OR p.to_mcc > 0 OR p.kept > 0
            ORDER BY p.eaglei / c.customers DESC
            """
        ).fetchall(),
    )

    print("== Counties kept on the 2024 value by evidence, or on MCC below half the 2024 value ==")
    print_table(
        ["fips", "county", "state", "2024 value", "MCC", "source after", "peak clean reading"],
        con.execute(
            """
            WITH c24 AS (
                SELECT LPAD(fips_code, 5, '0') AS fips_code, ANY_VALUE(county) AS county,
                       MAX(CAST(total_customers AS BIGINT)) AS customers
                FROM a.outages.bronze_eaglei_2024 GROUP BY 1
            ),
            mcc AS (
                SELECT LPAD(county_fips, 5, '0') AS fips_code, CAST(customers AS BIGINT) AS customers
                FROM a.outages.bronze_mcc WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
            ),
            peak AS (
                SELECT fips_code, MAX(customers_out) AS peak
                FROM a.outages.silver_outages
                WHERE NOT (is_dropout OR is_spike OR is_implausible)
                GROUP BY 1
            )
            SELECT d.fips_code, c.county, r.state_abbr, c.customers, m.customers,
                   d.denominator_source, p.peak
            FROM a.outages.dim_county_customers AS d
            LEFT JOIN c24 AS c ON c.fips_code = d.fips_code
            LEFT JOIN mcc AS m ON m.fips_code = d.fips_code
            LEFT JOIN peak AS p ON p.fips_code = d.fips_code
            LEFT JOIN regions AS r ON r.state_fips = SUBSTR(d.fips_code, 1, 2)
            WHERE d.denominator_source = 'eaglei_evidence'
               OR (d.denominator_source = 'mcc_referee' AND m.customers < 0.5 * c.customers)
            ORDER BY d.denominator_source, m.customers / c.customers, d.fips_code
            """
        ).fetchall(),
    )

    # Customer-hours per 1,000 customers per year, 2022-2024 average, from capped event hours.
    metric_sql = """
        WITH ev AS (
            SELECT fips_code, ANY_VALUE(county) AS county, ANY_VALUE(state_abbr) AS state_abbr,
                   SUM(customer_hours_lost) AS ch
            FROM {db}.outages.gold_outage_events GROUP BY 1
        ),
        dim AS (SELECT * FROM {db}.outages.dim_county_customers WHERE has_denominator)
        SELECT d.fips_code, e.county, COALESCE(e.state_abbr, r.state_abbr) AS state_abbr,
               d.customers, d.denominator_source, COALESCE(e.ch, 0) AS ch
        FROM dim AS d
        LEFT JOIN ev AS e ON e.fips_code = d.fips_code
        LEFT JOIN regions AS r ON r.state_fips = SUBSTR(d.fips_code, 1, 2)
        WHERE d.fips_code <> '72000'
    """
    for side in ["b", "a"]:
        con.execute(
            f"CREATE TABLE county_{side} AS {metric_sql.format(db=side)}"
        )
        con.execute(
            f"""
            CREATE TABLE state_{side} AS
            WITH non_pr AS (
                SELECT state_abbr, SUM(ch) AS ch, SUM(customers) AS customers
                FROM county_{side} WHERE SUBSTR(fips_code, 1, 2) <> '72' GROUP BY 1
            ),
            pr AS (
                SELECT 'PR' AS state_abbr, SUM(c.ch) AS ch,
                       (SELECT customers FROM {side}.outages.dim_county_customers WHERE fips_code = '72000') AS customers
                FROM county_{side} AS c WHERE SUBSTR(c.fips_code, 1, 2) = '72'
            )
            SELECT * FROM non_pr UNION ALL SELECT * FROM pr
            """
        )

    print(f"== Top {TOP_N} states, customer-hours per 1,000 customers per year (2022-2024 average) ==")
    print_table(
        ["rank before", "state", "before", "rank after", "state", "after", "its rank before"],
        con.execute(
            f"""
            WITH b AS (
                SELECT state_abbr, ch / 3 / customers * 1000 AS v,
                       ROW_NUMBER() OVER (ORDER BY ch / customers DESC, state_abbr) AS rk
                FROM state_b
            ),
            a AS (
                SELECT state_abbr, ch / 3 / customers * 1000 AS v,
                       ROW_NUMBER() OVER (ORDER BY ch / customers DESC, state_abbr) AS rk
                FROM state_a
            )
            SELECT b.rk, b.state_abbr, CAST(ROUND(b.v) AS BIGINT), a.rk, a.state_abbr,
                   CAST(ROUND(a.v) AS BIGINT), b2.rk
            FROM b
            INNER JOIN a ON a.rk = b.rk
            INNER JOIN b AS b2 ON b2.state_abbr = a.state_abbr
            WHERE b.rk <= {TOP_N}
            ORDER BY b.rk
            """
        ).fetchall(),
    )

    print(f"== Top {TOP_N} counties, same measure, ranking-eligible counties only ==")
    print_table(
        [
            "rank before",
            "county",
            "source",
            "before",
            "rank after",
            "county",
            "source",
            "after",
            "its rank before",
        ],
        con.execute(
            f"""
            WITH b AS (
                SELECT fips_code, county || ' ' || state_abbr AS name, denominator_source AS src,
                       ch / 3 / customers * 1000 AS v,
                       ROW_NUMBER() OVER (ORDER BY ch / customers DESC, fips_code) AS rk
                FROM county_b
                WHERE customers >= 1000 AND SUBSTR(fips_code, 1, 2) <> '72'
            ),
            a AS (
                SELECT fips_code, county || ' ' || state_abbr AS name, denominator_source AS src,
                       ch / 3 / customers * 1000 AS v,
                       ROW_NUMBER() OVER (ORDER BY ch / customers DESC, fips_code) AS rk
                FROM county_a
                WHERE customers >= 1000 AND SUBSTR(fips_code, 1, 2) <> '72'
            )
            SELECT b.rk, b.name, b.src, CAST(ROUND(b.v) AS BIGINT), a.rk, a.name, a.src,
                   CAST(ROUND(a.v) AS BIGINT), b2.rk
            FROM b
            INNER JOIN a ON a.rk = b.rk
            LEFT JOIN b AS b2 ON b2.fips_code = a.fips_code
            WHERE b.rk <= {TOP_N}
            ORDER BY b.rk
            """
        ).fetchall(),
    )

    print("== Ranking-eligible counties and national totals ==")
    print_table(
        ["side", "eligible counties", "customers", "event customer-hours", "events"],
        con.execute(
            """
            SELECT 'before', (SELECT COUNT(*) FROM county_b WHERE customers >= 1000 AND SUBSTR(fips_code, 1, 2) <> '72'),
                   (SELECT SUM(customers) FROM county_b), CAST((SELECT SUM(customer_hours_lost) FROM b.outages.gold_outage_events) AS BIGINT),
                   (SELECT COUNT(*) FROM b.outages.gold_outage_events)
            UNION ALL
            SELECT 'after', (SELECT COUNT(*) FROM county_a WHERE customers >= 1000 AND SUBSTR(fips_code, 1, 2) <> '72'),
                   (SELECT SUM(customers) FROM county_a), CAST((SELECT SUM(customer_hours_lost) FROM a.outages.gold_outage_events) AS BIGINT),
                   (SELECT COUNT(*) FROM a.outages.gold_outage_events)
            """
        ).fetchall(),
    )

    # Do EAGLE-I outage counts carry the same inflation as its 2024 customer counts? Compare
    # EAGLE-I customer-minutes per customer with the EIA SAIDI (with major event days).
    print("== SAIDI check, 2022-2024, valid readings x 15 minutes, uncapped ==")
    print_table(
        [
            "state",
            "EIA SAIDI",
            "EAGLE-I min per EIA customer",
            "ratio",
            "per 2024 customer",
            "ratio",
            "per MCC customer",
            "ratio",
            "switches",
        ],
        con.execute(
            """
            WITH minutes AS (
                SELECT SUBSTR(fips_code, 1, 2) AS state_fips, SUM(customers_out) * 15.0 / 3 AS m
                FROM a.outages.silver_outages
                WHERE NOT (is_dropout OR is_spike OR is_implausible)
                GROUP BY 1
            ),
            saidi AS (
                SELECT state_abbr, SUM(minutes) / SUM(customers) AS saidi
                FROM rel GROUP BY 1
            ),
            eia AS (SELECT state_abbr, AVG(customers) AS customers FROM cust GROUP BY 1),
            c24 AS (
                SELECT SUBSTR(LPAD(fips_code, 5, '0'), 1, 2) AS state_fips, SUM(c) AS customers
                FROM (SELECT fips_code, MAX(CAST(total_customers AS BIGINT)) AS c
                      FROM a.outages.bronze_eaglei_2024 GROUP BY 1)
                GROUP BY 1
            ),
            mcc AS (
                SELECT SUBSTR(LPAD(county_fips, 5, '0'), 1, 2) AS state_fips, SUM(CAST(customers AS BIGINT)) AS customers
                FROM a.outages.bronze_mcc WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
                GROUP BY 1
            ),
            switched AS (
                SELECT DISTINCT SUBSTR(fips_code, 1, 2) AS state_fips
                FROM a.outages.dim_county_customers WHERE denominator_source = 'mcc_referee'
            )
            SELECT r.state_abbr, ROUND(s.saidi), ROUND(m.m / e.customers), ROUND(m.m / e.customers / s.saidi, 2),
                   ROUND(m.m / c.customers), ROUND(m.m / c.customers / s.saidi, 2),
                   ROUND(m.m / x.customers), ROUND(m.m / x.customers / s.saidi, 2),
                   w.state_fips IS NOT NULL
            FROM regions AS r
            INNER JOIN minutes AS m ON m.state_fips = r.state_fips
            INNER JOIN saidi AS s ON s.state_abbr = r.state_abbr
            INNER JOIN eia AS e ON e.state_abbr = r.state_abbr
            INNER JOIN c24 AS c ON c.state_fips = r.state_fips
            INNER JOIN mcc AS x ON x.state_fips = r.state_fips
            LEFT JOIN switched AS w ON w.state_fips = r.state_fips
            ORDER BY w.state_fips IS NOT NULL DESC, m.m / e.customers / s.saidi DESC
            """
        ).fetchall(),
    )
    con.close()


def main() -> int:
    cfg = load_config()
    if not silver_database(cfg).exists():
        print("silver_test.duckdb is missing. Run test_silver_duckdb.py --all-years first.")
        return 1
    database = PROJECT_ROOT / cfg["duckdb"]["temp_directory"] / "referee_off_test.duckdb"
    cust, rel = eia_frames()
    print("== Build silver and gold with the referee switched off ==")
    build_before(cfg, database)
    print()
    report(cfg, cust, rel, database)
    return 0


if __name__ == "__main__":
    sys.exit(main())
