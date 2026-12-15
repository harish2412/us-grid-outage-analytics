"""Test the shared-slot plateau rule (D-148) one setting at a time on the silver test database.

The script collects every county run once under loose limits, then filters the runs for each
setting. Each setting moves one value away from config and keeps the rest. It reports for each
setting the clusters caught and the customer-hours their readings carried before the rule.
These are the readings that are otherwise valid and at or above the county threshold. It also
reports the storm-matched events whose first hours hold a caught run (the placebo), and those
that hold a run of the right shape before the shared-slot test. For each cluster caught at the
configured setting it gives the value at which each limit would drop it. Last it lists the
clusters that one looser setting would catch, the known cases the rule misses.

It needs the database kept by test_silver_duckdb.py --all-years and the gold runners. It only
reads that database.

Usage:
    uv run python scripts/sensitivity_plateau.py
"""

from __future__ import annotations

import sys
import time

import duckdb
from sql_params import PROJECT_ROOT, load_config
from test_gold_events_duckdb import silver_database
from test_silver_duckdb import connect, print_table

# Loose limits for collecting runs. Every setting tested is stricter than these.
LOOSE_FACTOR = 2
LOOSE_JUMP = 100
LOOSE_FLAT = 0.05
LOOSE_MAX_SLOTS = 16
# A storm onset is the first hours of a storm-matched event.
ONSET_HOURS = 6
GRID = {
    "min_counties": [2, 3, 4],
    "min_jump_factor": [2, 3, 4, 5],
    "max_flat_share": [0.005, 0.01, 0.02, 0.05],
    "min_slots": [1, 2, 3],
    "max_slots": [4, 8, 12, 16],
    "min_jump_customers": [500, 1000, 2500, 5000, 7500, 10000],
    "both_sides": [True, False],
    "exclude_pr": [True, False],
}
SOCAL_STARTS = ["2025-01-08 21:00", "2025-01-10 01:00"]
# One step looser than config, to list the known cases the rule misses.
LOOSER = [("both_sides", False), ("exclude_pr", False), ("min_jump_factor", 2), ("min_counties", 2)]


def collect_runs(con: duckdb.DuckDBPyConnection, years: list[int], interval: int) -> None:
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE county_runs (
            fips_code VARCHAR, state_fips VARCHAR, start_slot BIGINT, end_slot BIGINT,
            start_time TIMESTAMP, slots INTEGER, run_min BIGINT, run_max BIGINT,
            before_max BIGINT, after_max BIGINT, before_n INTEGER, after_n INTEGER)
        """
    )
    seconds = 60 * interval
    for year in years:
        started = time.perf_counter()
        con.execute(
            f"""
            CREATE OR REPLACE TEMP TABLE framed AS
            SELECT
                fips_code,
                reading_time,
                CAST(epoch(reading_time) AS BIGINT) // {seconds} AS slot,
                customers_out,
                COALESCE(MAX(customers_out) OVER before_hour, 0) AS before_max,
                COALESCE(MAX(customers_out) OVER after_hour, 0) AS after_max,
                COUNT(*) OVER before_hour AS before_n,
                COUNT(*) OVER after_hour AS after_n
            FROM src.outages.silver_outages
            WHERE NOT is_dropout
              AND reading_time >= TIMESTAMP '{year}-01-01' - INTERVAL 1 DAY
              AND reading_time < TIMESTAMP '{year + 1}-01-01' + INTERVAL 1 DAY
            WINDOW
                before_hour AS (PARTITION BY fips_code ORDER BY slot RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING),
                after_hour AS (PARTITION BY fips_code ORDER BY slot RANGE BETWEEN 1 FOLLOWING AND 4 FOLLOWING)
            """
        )
        con.execute(
            f"""
            INSERT INTO county_runs
            WITH high AS (
                SELECT *, slot - ROW_NUMBER() OVER (PARTITION BY fips_code ORDER BY slot) AS island
                FROM framed
                WHERE customers_out >= {LOOSE_JUMP}
            ),
            pairs AS (
                SELECT s.fips_code, s.slot AS start_slot, e.slot AS end_slot,
                       s.reading_time AS start_time, s.before_max, e.after_max,
                       s.before_n, e.after_n
                FROM high AS s
                INNER JOIN high AS e
                    ON s.fips_code = e.fips_code AND s.island = e.island
                   AND e.slot BETWEEN s.slot AND s.slot + {LOOSE_MAX_SLOTS - 1}
                WHERE s.customers_out >= {LOOSE_FACTOR} * s.before_max
                  AND e.customers_out >= {LOOSE_FACTOR} * e.after_max
                  AND YEAR(s.reading_time) = {year}
            )
            SELECT p.fips_code, SUBSTR(p.fips_code, 1, 2), p.start_slot, p.end_slot, p.start_time,
                   CAST(p.end_slot - p.start_slot + 1 AS INTEGER), MIN(h.customers_out),
                   MAX(h.customers_out), p.before_max, p.after_max, p.before_n, p.after_n
            FROM pairs AS p
            INNER JOIN high AS h
                ON h.fips_code = p.fips_code AND h.slot BETWEEN p.start_slot AND p.end_slot
            GROUP BY ALL
            HAVING MIN(h.customers_out) >= {LOOSE_FACTOR} * GREATEST(p.before_max, p.after_max)
               AND MIN(h.customers_out) - GREATEST(p.before_max, p.after_max) >= {LOOSE_JUMP}
               AND MAX(h.customers_out) - MIN(h.customers_out) <= {LOOSE_FLAT} * MAX(h.customers_out)
            """
        )
        print(f"  {year}: county runs collected in {time.perf_counter() - started:.0f} s")
    con.execute("DROP TABLE framed")


def prepare(con: duckdb.DuckDBPyConnection, interval: int) -> None:
    # Only runs that share their slots with another county of their state can ever count.
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE shared AS
        SELECT r.*, GREATEST(r.before_max, r.after_max) AS baseline
        FROM county_runs AS r
        INNER JOIN (
            SELECT state_fips, start_slot, end_slot
            FROM county_runs
            GROUP BY ALL
            HAVING COUNT(*) >= 2
        ) USING (state_fips, start_slot, end_slot)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE run_hours AS
        SELECT
            r.fips_code,
            r.start_slot,
            COUNT(*) AS readings,
            COALESCE(SUM(LEAST(s.customers_out, COALESCE(t.customers, s.customers_out)) * {interval} / 60.0)
                FILTER (WHERE NOT (s.is_dropout OR s.is_spike OR s.is_implausible)
                          AND s.customers_out >= t.event_threshold), 0) AS customer_hours
        FROM shared AS r
        INNER JOIN src.outages.silver_outages AS s
            ON s.fips_code = r.fips_code
           AND s.reading_time >= r.start_time
           AND s.reading_time < r.start_time + INTERVAL {interval} MINUTE * r.slots
        LEFT JOIN src.outages.gold_event_thresholds AS t
            ON t.fips_code = r.fips_code
        GROUP BY ALL
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE storm_onsets AS
        SELECT e.event_id, e.fips_code, e.event_start, e.event_start + INTERVAL {ONSET_HOURS} HOUR AS onset_end
        FROM src.outages.gold_outage_events AS e
        INNER JOIN src.outages.gold_event_storm_match AS m USING (event_id)
        WHERE m.storm_event_type <> 'unmatched'
        """
    )


def run_filter(setting: dict, interval: int) -> str:
    where = f"""
        slots BETWEEN {setting["min_slots"]} AND {setting["max_slots"]}
        AND run_min >= {setting["min_jump_factor"]} * baseline
        AND run_min - baseline >= {setting["min_jump_customers"]}
        AND run_max - run_min <= {setting["max_flat_share"]} * run_max
    """
    if setting["both_sides"]:
        where += " AND before_n > 0 AND after_n > 0"
    if setting["exclude_pr"]:
        where += " AND state_fips <> '72'"
    return where


def evaluate(con: duckdb.DuckDBPyConnection, setting: dict, interval: int) -> tuple:
    where = run_filter(setting, interval)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE caught AS
        WITH kept AS (SELECT * FROM shared WHERE {where})
        SELECT kept.*
        FROM kept
        INNER JOIN (
            SELECT state_fips, start_slot, end_slot
            FROM kept
            GROUP BY ALL
            HAVING COUNT(*) >= {setting["min_counties"]}
        ) USING (state_fips, start_slot, end_slot)
        """
    )
    socal = " ".join(
        f", COUNT(*) FILTER (WHERE state_fips = '06' AND start_time = TIMESTAMP '{start}')"
        for start in SOCAL_STARTS
    )
    clusters, runs, readings, hours, *socal_counts = con.execute(
        f"""
        SELECT COUNT(DISTINCT (state_fips, start_slot, end_slot)), COUNT(*),
               COALESCE(SUM(h.readings), 0), COALESCE(SUM(h.customer_hours), 0) {socal}
        FROM caught
        LEFT JOIN run_hours AS h USING (fips_code, start_slot)
        """
    ).fetchall()[0]
    onset_join = f"""
        ON r.fips_code = o.fips_code
       AND r.start_time < o.onset_end
       AND r.start_time + INTERVAL {interval} MINUTE * r.slots > o.event_start
    """
    hit = con.execute(
        f"SELECT COUNT(DISTINCT o.event_id) FROM storm_onsets AS o JOIN caught AS r {onset_join}"
    ).fetchall()[0][0]
    shape = con.execute(
        f"""
        SELECT COUNT(DISTINCT o.event_id)
        FROM storm_onsets AS o
        JOIN (SELECT *, GREATEST(before_max, after_max) AS baseline FROM county_runs) AS r {onset_join}
        WHERE {where}
        """
    ).fetchall()[0][0]
    return (clusters, runs, readings, round(hours, 2), hit, shape, *socal_counts)


def margins(con: duckdb.DuckDBPyConnection, setting: dict, interval: int) -> list[tuple]:
    """Per caught cluster, the value of each limit at which it loses its last needed county."""
    evaluate(con, setting, interval)
    k = setting["min_counties"]
    return con.execute(
        f"""
        SELECT
            strftime(start_time, '%Y-%m-%d %H:%M'),
            state_fips,
            ANY_VALUE(slots),
            COUNT(*),
            ROUND(LIST_SORT(LIST(run_min / baseline), 'DESC')[{k}], 2),
            ROUND(100 * LIST_SORT(LIST((run_max - run_min) / run_max))[{k}], 3),
            LIST_SORT(LIST(run_min - baseline), 'DESC')[{k}]
        FROM caught
        GROUP BY start_time, state_fips
        ORDER BY start_time
        """
    ).fetchall()


def near_misses(con: duckdb.DuckDBPyConnection, setting: dict, interval: int) -> list[tuple]:
    """Clusters that one looser setting catches and config does not."""
    evaluate(con, setting, interval)
    con.execute(
        "CREATE OR REPLACE TEMP TABLE caught_config AS SELECT DISTINCT state_fips, start_slot, end_slot FROM caught"
    )
    rows = []
    for name, value in LOOSER:
        evaluate(con, {**setting, name: value}, interval)
        rows += con.execute(
            f"""
            SELECT
                '{name} {value}',
                strftime(MIN(c.start_time), '%Y-%m-%d %H:%M'),
                c.state_fips,
                ANY_VALUE(c.slots),
                STRING_AGG(c.fips_code, ' ' ORDER BY c.fips_code),
                COALESCE(SUM(h.customer_hours), 0)
            FROM caught AS c
            LEFT JOIN run_hours AS h USING (fips_code, start_slot)
            ANTI JOIN caught_config USING (state_fips, start_slot, end_slot)
            GROUP BY c.state_fips, c.start_slot, c.end_slot
            ORDER BY 2, 3
            """
        ).fetchall()
    return rows


def main() -> int:
    cfg = load_config()
    database = silver_database(cfg)
    if not database.exists():
        print(
            f"{database.relative_to(PROJECT_ROOT).as_posix()} is missing. "
            "Build it with: uv run python scripts/test_silver_duckdb.py --all-years"
        )
        return 1
    interval = int(cfg["eaglei"]["interval_minutes"])
    plateau = cfg["eaglei"]["cleaning"]["plateau"]
    if plateau["baseline_minutes"] != 4 * interval:
        print("The collection windows assume a one-hour baseline. Change them with the config.")
        return 1
    base = {key: plateau[key] for key in GRID if key in plateau}
    base["both_sides"] = True
    base["exclude_pr"] = plateau["excluded_state_fips"] == ["72"]

    con = connect(cfg, None)
    con.execute(f"ATTACH '{database.as_posix()}' AS src (READ_ONLY)")
    print("Collecting county runs under the loose limits")
    collect_runs(con, [int(y) for y in cfg["eaglei"]["years"]], interval)
    prepare(con, interval)
    onsets = con.execute("SELECT COUNT(*) FROM storm_onsets").fetchall()[0][0]

    rows = []
    for name, values in GRID.items():
        for value in values:
            setting = {**base, name: value}
            marker = " (config)" if value == base[name] else ""
            rows.append((name, f"{value}{marker}", *evaluate(con, setting, interval)))
    print(
        f"\nOne setting at a time around config. Storm onsets: {onsets:,} matched events, first {ONSET_HOURS} h"
    )
    print_table(
        [
            "varied",
            "value",
            "clusters",
            "county runs",
            "readings",
            "customer-hours",
            "onsets hit",
            "onsets, shape only",
            *[f"CA {start} counties" for start in SOCAL_STARTS],
        ],
        rows,
    )
    print(
        f"Clusters at config and the value at which each limit drops them (k = {base['min_counties']})"
    )
    print_table(
        [
            "start",
            "state",
            "slots",
            "counties",
            "factor drops above",
            "flat % needed",
            "jump drops above",
        ],
        margins(con, base, interval),
    )
    print("Clusters that one setting looser than config catches")
    print_table(
        ["looser setting", "start", "state", "slots", "counties", "customer-hours"],
        near_misses(con, base, interval),
    )
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
