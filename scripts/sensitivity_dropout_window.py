"""Compare dropout low span rules on the silver test database (D-026, D-078).

Each rule in eaglei.cleaning.dropout.sensitivity_rules is a pair of low spans in minutes. The
first applies to every drop. The second applies to drops from long_min_pre_drop_customers or
more whose low readings all stay below max_fall_share of the pre-drop value. Equal spans give
one window for every drop.

For each rule the script rebuilds silver with sql/databricks/02_silver.sql and gold events
with 03_gold_events.sql. It reports
  - dropout readings and stretches per year, with the spikes, implausible readings and
    denominators that move with them
  - events and customer-hours per year, and how many events merge
  - how the largest events change, with Hillsborough FL in Hurricane Milton as the known case
  - signs of a feed failure, by pre-drop size, for the stretches each rule adds
  - the stretches each rule newly catches over the rule before it of the same kind

A stretch is a run of dropout readings with no valid reading between them. The first rule in
the list is the base for every change. The configured rule runs last, so the test database
matches config when the script ends. It needs the bronze tables kept by
    uv run python scripts/test_silver_duckdb.py --all-years

Every rebuild leaves the database file larger, so later rules build more slowly. The 11 rules
in config took about 70 minutes. Run test_silver_duckdb.py --all-years afterwards for a fresh file.

Usage:
    uv run python scripts/sensitivity_dropout_window.py
"""

from __future__ import annotations

import copy
import sys
import time

import duckdb
from sql_params import PROJECT_ROOT, load_config
from test_gold_events_duckdb import run_gold, silver_database
from test_silver_duckdb import SCHEMA, connect, print_table, run_silver

HILLSBOROUGH = "12057"
MILTON = ("2024-10-09", "2024-10-19")
TOP_N = 20
LISTED = 10
SAMPLED = 5
# A feed that comes back usually reads close to where it left off. A recovery far above the
# pre-drop value is a new, larger outage.
NEAR_RECOVERY = (0.75, 1.25)
LARGER_OUTAGE = 1.5
SIZE_BANDS = [(100, "100-999"), (1_000, "1,000-9,999"), (10_000, "10,000+")]

Rule = tuple[int, int]


def label(rule: Rule) -> str:
    short, long = rule
    if short == long:
        return f"{short / 60:g} h"
    return f"{short / 60:g} h + {long / 60:g} h large"


def build(con: duckdb.DuckDBPyConnection, cfg: dict, rule: Rule) -> None:
    run_cfg = copy.deepcopy(cfg)
    dropout = run_cfg["eaglei"]["cleaning"]["dropout"]
    dropout["max_low_span_minutes"], dropout["long_max_low_span_minutes"] = rule
    run_silver(con, run_cfg, verbose=False)
    run_gold(con, run_cfg)


def create_snapshot_tables(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        "CREATE TEMP TABLE rule_flags (rule_id INT, year INT, dropout BIGINT, spike BIGINT, "
        "implausible BIGINT, overcount BIGINT)"
    )
    con.execute(
        "CREATE TEMP TABLE rule_dims (rule_id INT, fips_code VARCHAR, customers BIGINT, "
        "denominator_source VARCHAR)"
    )
    con.execute(
        "CREATE TEMP TABLE rule_events (rule_id INT, event_id VARCHAR, fips_code VARCHAR, "
        "year INT, event_start TIMESTAMP, event_end TIMESTAMP, duration_hours DOUBLE, "
        "customer_hours_lost DOUBLE)"
    )
    con.execute(
        "CREATE TEMP TABLE rule_stretches (rule_id INT, fips_code VARCHAR, first_low TIMESTAMP, "
        "last_low TIMESTAMP, low_readings BIGINT, low_min BIGINT, low_max BIGINT, "
        "pre_drop BIGINT, recovery BIGINT)"
    )


def snapshot(con: duckdb.DuckDBPyConnection, rule_id: int) -> None:
    con.execute(
        f"""
        INSERT INTO rule_flags
        SELECT {rule_id}, year, COUNT_IF(is_dropout), COUNT_IF(is_spike), COUNT_IF(is_implausible),
               COUNT_IF(is_overcount)
        FROM {SCHEMA}.silver_outages
        GROUP BY year
        """
    )
    con.execute(
        f"""
        INSERT INTO rule_dims
        SELECT {rule_id}, fips_code, customers, denominator_source
        FROM {SCHEMA}.dim_county_customers
        """
    )
    con.execute(
        f"""
        INSERT INTO rule_events
        SELECT {rule_id}, event_id, fips_code, year, event_start, event_end, duration_hours,
               customer_hours_lost
        FROM {SCHEMA}.gold_outage_events
        """
    )
    # The reading before a stretch is its pre-drop value and the reading after it the recovery.
    con.execute(
        f"""
        INSERT INTO rule_stretches
        WITH marked AS (
            SELECT
                fips_code,
                reading_time,
                customers_out,
                is_dropout,
                LAG(customers_out) OVER w AS prev_value,
                LEAD(customers_out) OVER w AS next_value,
                CAST(is_dropout AND NOT COALESCE(LAG(is_dropout) OVER w, FALSE) AS INT) AS is_first
            FROM {SCHEMA}.silver_outages
            WINDOW w AS (PARTITION BY fips_code ORDER BY reading_time)
        ),
        lows AS (
            SELECT *, SUM(is_first) OVER (PARTITION BY fips_code ORDER BY reading_time) AS stretch
            FROM marked
            WHERE is_dropout
        )
        SELECT {rule_id}, fips_code, MIN(reading_time), MAX(reading_time), COUNT(*),
               MIN(customers_out), MAX(customers_out), ARG_MIN(prev_value, reading_time),
               ARG_MAX(next_value, reading_time)
        FROM lows
        GROUP BY fips_code, stretch
        """
    )


def previous_rules(rules: list[Rule]) -> list[tuple[int, int]]:
    """Pair each rule after the base with the last rule before it of the same kind, else the base.

    One window for every drop is one kind. A longer window for large drops is another kind for
    each short window.
    """

    def kind(rule: Rule) -> int | None:
        return None if rule[0] == rule[1] else rule[0]

    pairs = []
    for i in range(1, len(rules)):
        same = [j for j in range(1, i) if kind(rules[j]) == kind(rules[i])]
        pairs.append((i, same[-1] if same else 0))
    return pairs


def build_report_tables(
    con: duckdb.DuckDBPyConnection, rules: list[Rule], fall_share: float
) -> None:
    con.execute(
        f"""
        CREATE TEMP TABLE county_names AS
        SELECT fips_code, ANY_VALUE(county) AS county, ANY_VALUE(state_abbr) AS state_abbr
        FROM {SCHEMA}.silver_outages
        GROUP BY fips_code
        """
    )
    bands = "\n".join(
        f"WHEN s.pre_drop >= {low} THEN {rank}"
        for rank, (low, _) in reversed(list(enumerate(SIZE_BANDS)))
    )
    # Signs of a feed failure: the recovery returns near the pre-drop level, other counties of
    # the same state start a stretch in the same slot, and the low readings stay flat.
    con.execute(
        f"""
        CREATE TEMP TABLE stretches AS
        WITH sync AS (
            SELECT a.rule_id, a.fips_code, a.first_low, COUNT(b.fips_code) AS sync_counties
            FROM rule_stretches AS a
            LEFT JOIN rule_stretches AS b
                ON b.rule_id = a.rule_id
               AND b.first_low = a.first_low
               AND LEFT(b.fips_code, 2) = LEFT(a.fips_code, 2)
               AND b.fips_code <> a.fips_code
            GROUP BY a.rule_id, a.fips_code, a.first_low
        )
        SELECT
            s.*,
            YEAR(s.first_low) AS year,
            n.county,
            n.state_abbr,
            CASE {bands} END AS band,
            DATE_DIFF('minute', s.first_low, s.last_low) / 60.0 AS low_span_hours,
            s.recovery / s.pre_drop AS recovery_ratio,
            s.low_max < {fall_share} * s.pre_drop AS flat_low,
            y.sync_counties,
            EXISTS (
                SELECT 1
                FROM rule_events AS e
                WHERE e.rule_id = s.rule_id AND e.fips_code = s.fips_code
                  AND e.event_start < s.first_low AND e.event_end > s.last_low
            ) AS inside_event
        FROM rule_stretches AS s
        JOIN county_names AS n USING (fips_code)
        JOIN sync AS y USING (rule_id, fips_code, first_low)
        """
    )
    # Added = no base stretch overlaps it. New = no stretch of the rule before it overlaps it.
    con.execute(
        """
        CREATE TEMP TABLE added_stretches AS
        SELECT s.*
        FROM stretches AS s
        WHERE s.rule_id > 0
          AND NOT EXISTS (
              SELECT 1
              FROM rule_stretches AS o
              WHERE o.rule_id = 0 AND o.fips_code = s.fips_code
                AND o.first_low <= s.last_low AND o.last_low >= s.first_low
          )
        """
    )
    pairs = ", ".join(f"({rule_id}, {prev_id})" for rule_id, prev_id in previous_rules(rules))
    con.execute(
        f"""
        CREATE TEMP TABLE new_stretches AS
        WITH pairs (rule_id, prev_id) AS (VALUES {pairs})
        SELECT s.*
        FROM stretches AS s
        JOIN pairs AS p USING (rule_id)
        WHERE NOT EXISTS (
            SELECT 1
            FROM rule_stretches AS o
            WHERE o.rule_id = p.prev_id AND o.fips_code = s.fips_code
              AND o.first_low <= s.last_low AND o.last_low >= s.first_low
        )
        """
    )


def report_flags(con: duckdb.DuckDBPyConnection, labels: list[str], years: list[int]) -> None:
    print("Dropout readings and stretches per year, and the flags that move with them")
    rows = con.execute(
        """
        WITH counts AS (
            SELECT rule_id, year, COUNT(*) AS stretches
            FROM stretches
            GROUP BY rule_id, year
        )
        SELECT f.rule_id, f.year, f.dropout, c.stretches, f.spike, f.implausible, f.overcount
        FROM rule_flags AS f
        JOIN counts AS c USING (rule_id, year)
        ORDER BY f.rule_id, f.year
        """
    ).fetchall()
    print_table(
        ["rule", "year", "dropout readings", "stretches", "spike", "implausible", "overcount"],
        [(labels[r[0]], *r[1:]) for r in rows if r[1] in years],
    )

    rows = con.execute(
        """
        SELECT w.rule_id, w.fips_code, n.county, n.state_abbr, b.customers, b.denominator_source,
               w.customers, w.denominator_source
        FROM rule_dims AS w
        JOIN rule_dims AS b
            ON b.rule_id = 0 AND b.fips_code = w.fips_code
        LEFT JOIN county_names AS n
            ON n.fips_code = w.fips_code
        WHERE w.rule_id > 0
          AND (w.customers IS DISTINCT FROM b.customers
               OR w.denominator_source <> b.denominator_source)
        ORDER BY w.rule_id, w.fips_code
        """
    ).fetchall()
    print(f"Denominators that differ from {labels[0]}")
    if rows:
        print_table(
            [
                "rule",
                "fips",
                "county",
                "state",
                "base customers",
                "base source",
                "customers",
                "source",
            ],
            [(labels[r[0]], *r[1:]) for r in rows],
        )
    else:
        print("  none\n")


def report_events(con: duckdb.DuckDBPyConnection, labels: list[str], years: list[int]) -> None:
    print(
        f"Events and customer-hours per start year. Merged = events that now hold two or more "
        f"{labels[0]} events, absorbed = {labels[0]} events folded into another."
    )
    rows = con.execute(
        """
        WITH totals AS (
            SELECT rule_id, year, COUNT(*) AS events, SUM(customer_hours_lost) AS hours
            FROM rule_events
            GROUP BY rule_id, year
        ),
        pairs AS (
            SELECT e.rule_id, e.year, e.event_id, COUNT(b.event_id) AS base_events
            FROM rule_events AS e
            LEFT JOIN rule_events AS b
                ON b.rule_id = 0 AND b.fips_code = e.fips_code
               AND b.event_start < e.event_end AND b.event_end > e.event_start
            GROUP BY e.rule_id, e.year, e.event_id
        ),
        merges AS (
            SELECT rule_id, year, COUNT_IF(base_events > 1) AS merged,
                   SUM(GREATEST(base_events - 1, 0)) AS absorbed, COUNT_IF(base_events = 0) AS new
            FROM pairs
            GROUP BY rule_id, year
        )
        SELECT t.rule_id, t.year, t.events, t.events - b.events, m.merged, m.absorbed, m.new,
               ROUND(t.hours), ROUND(t.hours - b.hours), ROUND(100 * (t.hours - b.hours) / b.hours, 4)
        FROM totals AS t
        JOIN totals AS b
            ON b.rule_id = 0 AND b.year = t.year
        JOIN merges AS m
            ON m.rule_id = t.rule_id AND m.year = t.year
        ORDER BY t.rule_id, t.year
        """
    ).fetchall()
    print_table(
        [
            "rule",
            "year",
            "events",
            "change",
            "merged",
            "absorbed",
            "new",
            "customer-hours",
            "change",
            "change %",
        ],
        [
            (labels[r[0]], r[1], r[2], r[3], r[4], int(r[5]), r[6], int(r[7]), int(r[8]), r[9])
            for r in rows
            if r[1] in years
        ],
    )


def report_top(con: duckdb.DuckDBPyConnection, labels: list[str]) -> None:
    rows = con.execute(
        f"""
        WITH ranked AS (
            SELECT rule_id, event_id, fips_code, customer_hours_lost,
                   ROW_NUMBER() OVER (PARTITION BY rule_id ORDER BY customer_hours_lost DESC, event_id) AS rank
            FROM rule_events
        ),
        listed AS (
            SELECT DISTINCT event_id FROM ranked WHERE rank <= {TOP_N}
        )
        SELECT r.event_id, n.county, n.state_abbr, r.rule_id, r.rank, r.customer_hours_lost
        FROM ranked AS r
        JOIN listed USING (event_id)
        JOIN county_names AS n USING (fips_code)
        """
    ).fetchall()
    events: dict[str, dict] = {}
    for event_id, county, state, rule_id, rank, hours in rows:
        entry = events.setdefault(
            event_id, {"county": county, "state": state, "rank": {}, "hours": {}}
        )
        entry["rank"][rule_id] = rank
        entry["hours"][rule_id] = hours
    last = len(labels) - 1
    order = sorted(events, key=lambda e: (events[e]["rank"].get(last, 10**9), e))
    print(
        f"Events in the top {TOP_N} by customer-hours under any rule, rank per rule. "
        "Blank = the event was folded into an earlier one."
    )
    print_table(
        ["event", "county", "state", *labels, f"M hours {labels[0]}", f"M hours {labels[last]}"],
        [
            (
                e,
                events[e]["county"],
                events[e]["state"],
                *[events[e]["rank"].get(i) for i in range(len(labels))],
                round(events[e]["hours"].get(0, 0) / 1e6, 2),
                round(events[e]["hours"].get(last, 0) / 1e6, 2),
            )
            for e in order
        ],
    )

    print(
        f"Hillsborough FL ({HILLSBOROUGH}) events overlapping Milton, {MILTON[0]} to {MILTON[1]} UTC"
    )
    rows = con.execute(
        """
        SELECT rule_id, COUNT(*), MAX(duration_hours), ROUND(SUM(customer_hours_lost)),
               ROUND(MAX(customer_hours_lost))
        FROM rule_events
        WHERE fips_code = ? AND event_start < ? AND event_end > ?
        GROUP BY rule_id
        ORDER BY rule_id
        """,
        [HILLSBOROUGH, MILTON[1], MILTON[0]],
    ).fetchall()
    print_table(
        ["rule", "events", "longest h", "customer-hours", "largest event"],
        [(labels[r[0]], r[1], r[2], int(r[3]), int(r[4])) for r in rows],
    )


def report_signs(con: duckdb.DuckDBPyConnection, labels: list[str]) -> None:
    names = " ".join(f"WHEN {rank} THEN '{name}'" for rank, (_, name) in enumerate(SIZE_BANDS))
    query = f"""
        SELECT rule_id, CASE band {names} END, COUNT(*),
               ROUND(100.0 * COUNT_IF(recovery_ratio BETWEEN {NEAR_RECOVERY[0]} AND {NEAR_RECOVERY[1]}) / COUNT(*), 1),
               ROUND(100.0 * COUNT_IF(recovery_ratio > {LARGER_OUTAGE}) / COUNT(*), 1),
               ROUND(100.0 * COUNT_IF(sync_counties > 0) / COUNT(*), 1),
               ROUND(100.0 * COUNT_IF(flat_low) / COUNT(*), 1),
               ROUND(100.0 * COUNT_IF(inside_event) / COUNT(*), 1),
               COUNT_IF(LEFT(fips_code, 2) = '72')
        FROM {{table}}
        GROUP BY rule_id, band
        ORDER BY rule_id, band
    """
    print(
        f"Signs of a feed failure by pre-drop size, all years. The first rows are every stretch "
        f"{labels[0]} flags, the others the stretches each rule adds over it. Flat = every low "
        "reading below the first fall."
    )
    rows = con.execute(query.format(table="stretches WHERE rule_id = 0")).fetchall()
    rows += con.execute(query.format(table="added_stretches")).fetchall()
    print_table(
        [
            "rule",
            "pre-drop",
            "stretches",
            f"recovery {NEAR_RECOVERY[0]}-{NEAR_RECOVERY[1]}x %",
            f"recovery > {LARGER_OUTAGE}x %",
            "same slot in state %",
            "flat %",
            "inside an event %",
            "Puerto Rico",
        ],
        [(labels[r[0]], *r[1:]) for r in rows],
    )


def report_steps(con: duckdb.DuckDBPyConnection, labels: list[str], rules: list[Rule]) -> None:
    previous = dict(previous_rules(rules))
    low, high = NEAR_RECOVERY
    rows = con.execute(
        f"""
        SELECT rule_id, COUNT(*), COUNT_IF(recovery_ratio BETWEEN {low} AND {high}),
               COUNT_IF(recovery_ratio < {low}), COUNT_IF(recovery_ratio > {high}),
               COUNT_IF(sync_counties > 0), COUNT_IF(flat_low), COUNT_IF(LEFT(fips_code, 2) = '72')
        FROM new_stretches
        GROUP BY rule_id
        ORDER BY rule_id
        """
    ).fetchall()
    print("Stretches each rule newly catches over the rule before it, all years")
    print_table(
        [
            "rule",
            "over",
            "new",
            f"recovery {low}-{high}x",
            f"below {low}x",
            f"above {high}x",
            "same slot in state",
            "flat",
            "Puerto Rico",
        ],
        [(labels[r[0]], labels[previous[r[0]]], *r[1:]) for r in rows],
    )


def report_new(con: duckdb.DuckDBPyConnection, labels: list[str], rules: list[Rule]) -> None:
    columns = """
        county, state_abbr, strftime(first_low, '%Y-%m-%d %H:%M'), low_span_hours, pre_drop,
        low_min, low_max, recovery, ROUND(recovery_ratio, 2), sync_counties, inside_event
    """
    headers = [
        "county",
        "state",
        "first low",
        "low h",
        "pre-drop",
        "low min",
        "low max",
        "recovery",
        "ratio",
        "same slot",
        "in event",
    ]
    for rule_id, prev_id in previous_rules(rules):
        name, prev = labels[rule_id], labels[prev_id]
        rows = con.execute(
            f"SELECT {columns} FROM new_stretches WHERE rule_id = ? "
            "ORDER BY pre_drop DESC, fips_code, first_low LIMIT ?",
            [rule_id, LISTED],
        ).fetchall()
        print(f"Newly caught by {name} over {prev}: the {LISTED} largest by pre-drop value")
        print_table(headers, rows)
        rows = con.execute(
            f"SELECT {columns} FROM new_stretches WHERE rule_id = ? AND pre_drop < 1000 "
            "ORDER BY HASH(fips_code, first_low), fips_code, first_low LIMIT ?",
            [rule_id, SAMPLED],
        ).fetchall()
        if rows:
            print(
                f"Newly caught by {name} over {prev}: {SAMPLED} picked by a fixed hash, pre-drop under 1,000"
            )
            print_table(headers, rows)


def main() -> int:
    cfg = load_config()
    database = silver_database(cfg)
    if not database.exists():
        print(
            f"{database.relative_to(PROJECT_ROOT).as_posix()} is missing. "
            "Build it with: uv run python scripts/test_silver_duckdb.py --all-years"
        )
        return 1
    dropout = cfg["eaglei"]["cleaning"]["dropout"]
    rules = [(int(short), int(long)) for short, long in dropout["sensitivity_rules"]]
    configured = (int(dropout["max_low_span_minutes"]), int(dropout["long_max_low_span_minutes"]))
    if configured not in rules:
        print(f"Add the configured rule {list(configured)} to sensitivity_rules.")
        return 1
    labels = [label(rule) for rule in rules]
    years = cfg["eaglei"]["years"]

    con = connect(cfg, database)
    create_snapshot_tables(con)
    started = time.perf_counter()
    order = [i for i, rule in enumerate(rules) if rule != configured] + [rules.index(configured)]
    for rule_id in order:
        step = time.perf_counter()
        build(con, cfg, rules[rule_id])
        snapshot(con, rule_id)
        print(f"  {time.perf_counter() - step:6.1f}s  {labels[rule_id]} built")
    build_report_tables(con, rules, float(dropout["max_fall_share"]))
    print(f"\nDropout rule sensitivity ({time.perf_counter() - started:.0f}s)\n")
    report_flags(con, labels, years)
    report_events(con, labels, years)
    report_top(con, labels)
    report_signs(con, labels)
    report_steps(con, labels, rules)
    report_new(con, labels, rules)
    con.close()
    print(f"The test database is back at the configured rule, {label(configured)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
