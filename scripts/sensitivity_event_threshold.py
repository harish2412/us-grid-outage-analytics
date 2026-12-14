"""Compare event threshold shares on the silver test database (D-039).

For each share in eaglei.events.sensitivity_shares, and for the old flat 100 rule, the script
builds gold events with sql/databricks/03_gold_events.sql and reports events per year, median
and p95 duration, the longest events and three checks.
  - Pinellas FL must split Hurricane Helene (late Sept 2024) from Milton (Oct 2024).
  - Harris TX must keep Hurricane Beryl (July 2024) as one event.
  - Every outage peaking at must_count_peak customers or more must still count.

It also finds the exact share at which each check flips, so the margin of every share can be
read as a ratio. Before it ends it rebuilds gold at the configured share, so the test database
matches config again. It needs the database kept by
    uv run python scripts/test_silver_duckdb.py --all-years

Usage:
    uv run python scripts/sensitivity_event_threshold.py
"""

from __future__ import annotations

import copy
import math
import sys
import time
from datetime import datetime

import duckdb
from sql_params import PROJECT_ROOT, load_config, sql_params
from test_gold_events_duckdb import run_gold, silver_database
from test_silver_duckdb import SCHEMA, connect, print_table

PINELLAS = "12103"
HARRIS = "48201"
# Windows (UTC) used only to find each storm's peak reading.
HELENE = ("2024-09-25", "2024-10-03")
MILTON = ("2024-10-08", "2024-10-16")
BERYL = ("2024-07-08", "2024-07-12")
VALID = "NOT (is_dropout OR is_spike OR is_implausible)"


def build(con: duckdb.DuckDBPyConnection, cfg: dict, share: float, floor: int) -> None:
    run_cfg = copy.deepcopy(cfg)
    run_cfg["eaglei"]["events"]["threshold_share"] = share
    run_cfg["eaglei"]["events"]["min_customers"] = floor
    run_gold(con, run_cfg)


def peak_reading(
    con: duckdb.DuckDBPyConnection, fips: str, window: tuple[str, str]
) -> tuple[datetime, int]:
    return con.execute(
        f"""
        SELECT reading_time, customers_out
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = ? AND reading_time >= ? AND reading_time < ? AND {VALID}
        ORDER BY customers_out DESC, reading_time
        LIMIT 1
        """,
        [fips, *window],
    ).fetchone()


def county_customers(con: duckdb.DuckDBPyConnection, fips: str) -> int:
    return con.execute(
        f"SELECT customers FROM {SCHEMA}.dim_county_customers WHERE fips_code = ?",
        [fips],
    ).fetchone()[0]


def split_point(
    con: duckdb.DuckDBPyConnection,
    fips: str,
    start: datetime,
    end: datetime,
    bridged_slots: int,
    floor: int,
) -> tuple[float, datetime | None, int]:
    """Share above which the qualifying readings between start and end fall into two events.

    An event breaks when more than bridged_slots counted slots in a row hold no qualifying
    reading. So the split comes when the threshold rises above the highest reading in the
    quietest run of bridged_slots + 1 counted slots that has higher readings on both sides.
    Feed gaps and flagged readings are skipped, missing slots count as zero, and a valid
    explicit zero always splits. Returns the share, the trough start and the trough maximum.
    """
    zero = con.execute(
        f"""
        SELECT MIN(reading_time)
        FROM {SCHEMA}.silver_outages
        WHERE fips_code = ? AND reading_time > ? AND reading_time < ?
          AND customers_out = 0 AND {VALID}
        """,
        [fips, start, end],
    ).fetchone()[0]
    if zero is not None:
        return 0.0, zero, 0
    trough = con.execute(
        f"""
        WITH county AS (
            SELECT reading_time, customers_out, {VALID} AS is_valid
            FROM {SCHEMA}.silver_outages
            WHERE fips_code = ? AND reading_time BETWEEN ? AND ?
        ),
        counted AS (
            SELECT r.slot_time, COALESCE(c.customers_out, 0) AS value
            FROM {SCHEMA}.gold_collection_runs AS r
            LEFT JOIN county AS c
                ON c.reading_time = r.slot_time
            WHERE NOT r.is_feed_gap
              AND r.slot_time BETWEEN ? AND ?
              AND COALESCE(c.is_valid, TRUE)
        ),
        windows AS (
            SELECT
                slot_time,
                MAX(value) OVER (ORDER BY slot_time ROWS BETWEEN CURRENT ROW AND {bridged_slots} FOLLOWING) AS window_max,
                COUNT(*) OVER (ORDER BY slot_time ROWS BETWEEN CURRENT ROW AND {bridged_slots} FOLLOWING) AS window_slots,
                MAX(value) OVER (ORDER BY slot_time ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS max_before,
                MAX(value) OVER (ORDER BY slot_time ROWS BETWEEN {bridged_slots + 1} FOLLOWING AND UNBOUNDED FOLLOWING) AS max_after
            FROM counted
        )
        SELECT slot_time, window_max
        FROM windows
        WHERE window_slots = {bridged_slots + 1}
          AND window_max < LEAST(max_before, max_after)
        ORDER BY window_max, slot_time
        LIMIT 1
        """,
        [fips, start, end, start, end],
    ).fetchone()
    if trough is None:
        return math.inf, None, 0
    trough_time, trough_max = trough
    if trough_max < floor:
        return 0.0, trough_time, trough_max
    return trough_max / county_customers(con, fips), trough_time, trough_max


def event_at(con: duckdb.DuckDBPyConnection, fips: str, moment: datetime) -> str | None:
    row = con.execute(
        f"""
        SELECT event_id
        FROM {SCHEMA}.gold_outage_events
        WHERE fips_code = ? AND event_start <= ? AND event_end > ?
        """,
        [fips, moment, moment],
    ).fetchone()
    return row[0] if row else None


def label(share: float) -> str:
    return f"{share:.2%}" if share else "flat 100"


def fmt_time(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else ""


def fmt_share(share: float) -> str:
    return "never" if math.isinf(share) else f"{share:.4%}"


def fmt_margin(margin: float) -> str:
    return "never flips" if math.isinf(margin) else f"{margin:.2f}x"


def main() -> int:
    cfg = load_config()
    database = silver_database(cfg)
    if not database.exists():
        print(
            f"{database.relative_to(PROJECT_ROOT).as_posix()} is missing. "
            "Build it with: uv run python scripts/test_silver_duckdb.py --all-years"
        )
        return 1
    events_cfg = cfg["eaglei"]["events"]
    floor = int(events_cfg["min_customers"])
    must_count = int(events_cfg["must_count_peak"])
    shares = [float(s) for s in events_cfg["sensitivity_shares"]]
    bridged_slots = int(sql_params(cfg)["max_bridged_slots"])
    years = cfg["eaglei"]["years"]

    con = connect(cfg, database)
    started = time.perf_counter()

    # Reference run: each outage at must_count customers or more becomes its own event.
    build(con, cfg, 0, must_count)
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE big_outages AS
        SELECT fips_code, county, state_abbr, event_start, event_end, peak_customers_out,
               county_customers
        FROM {SCHEMA}.gold_outage_events
        """
    )
    big_total = con.execute("SELECT COUNT(*) FROM big_outages").fetchone()[0]
    first_lost = con.execute(
        """
        SELECT county, state_abbr, event_start, peak_customers_out, county_customers,
               peak_customers_out / county_customers AS ratio
        FROM big_outages
        WHERE county_customers IS NOT NULL
        ORDER BY ratio, event_start
        LIMIT 1
        """
    ).fetchone()

    helene_time, helene_peak = peak_reading(con, PINELLAS, HELENE)
    milton_time, milton_peak = peak_reading(con, PINELLAS, MILTON)
    beryl_time, beryl_peak = peak_reading(con, HARRIS, BERYL)
    beryl_start, beryl_end = con.execute(
        """
        SELECT event_start, event_end FROM big_outages
        WHERE fips_code = ? AND event_start <= ? AND event_end > ?
        """,
        [HARRIS, beryl_time, beryl_time],
    ).fetchone()
    pinellas_customers = county_customers(con, PINELLAS)
    harris_customers = county_customers(con, HARRIS)

    flips = {
        "pinellas": split_point(
            con, PINELLAS, helene_time, milton_time, bridged_slots, floor
        ),
        "beryl": split_point(con, HARRIS, beryl_start, beryl_end, bridged_slots, floor),
        "big": (first_lost[5], first_lost[2], first_lost[3]),
    }

    rows, longest, beryl_rows, observed = [], {}, [], {}
    for share in [0.0] + shares:
        build(con, cfg, share, floor)
        per_year = dict(
            con.execute(
                f"SELECT year, COUNT(*) FROM {SCHEMA}.gold_outage_events GROUP BY year"
            ).fetchall()
        )
        median, p95 = con.execute(
            f"""
            SELECT MEDIAN(duration_hours), QUANTILE_CONT(duration_hours, 0.95)
            FROM {SCHEMA}.gold_outage_events
            """
        ).fetchone()
        pinellas_splits = event_at(con, PINELLAS, helene_time) != event_at(
            con, PINELLAS, milton_time
        )
        beryl_count, beryl_first, beryl_last, beryl_hours = con.execute(
            f"""
            SELECT COUNT(*), MIN(event_start), MAX(event_end), SUM(customer_hours_lost)
            FROM {SCHEMA}.gold_outage_events
            WHERE fips_code = ? AND event_start < ? AND event_end > ?
            """,
            [HARRIS, beryl_end, beryl_start],
        ).fetchone()
        lost = con.execute(
            f"""
            SELECT COUNT(*)
            FROM big_outages AS b
            INNER JOIN {SCHEMA}.gold_event_thresholds AS t
                ON t.fips_code = b.fips_code
            WHERE b.peak_customers_out < t.event_threshold
            """
        ).fetchone()[0]
        observed[share] = (pinellas_splits, beryl_count == 1, lost)
        rows.append(
            (
                label(share),
                *[per_year.get(y, 0) for y in years],
                round(median, 2),
                round(p95, 2),
                "yes" if pinellas_splits else "no",
                "yes" if beryl_count == 1 else f"no ({beryl_count})",
                lost,
            )
        )
        beryl_rows.append(
            (
                label(share),
                beryl_count,
                fmt_time(beryl_first),
                fmt_time(beryl_last),
                round(beryl_hours),
            )
        )
        longest[share] = con.execute(
            f"""
            SELECT county, state_abbr, strftime(event_start, '%Y-%m-%d %H:%M'),
                   strftime(event_end, '%Y-%m-%d %H:%M'), ROUND(duration_hours, 1)
            FROM {SCHEMA}.gold_outage_events
            ORDER BY duration_hours DESC, event_start
            LIMIT 3
            """
        ).fetchall()
    # The sweep leaves gold at the last share. Rebuild it from config so the scripts that read
    # the test database next see the real gold tables.
    run_gold(con, cfg)
    con.close()

    print(f"Event threshold sensitivity ({time.perf_counter() - started:.0f}s)\n")
    print(
        "Pinellas split = Helene and Milton peaks fall in different events. "
        f"Beryl one event = one Harris event overlaps Beryl's {must_count:,}+ span. "
        f"Lost = outages peaking at {must_count:,}+ (of {big_total:,}) below the threshold."
    )
    print_table(
        ["share"]
        + [f"events {y}" for y in years]
        + ["median h", "p95 h", "Pinellas split", "Beryl one event", "lost"],
        rows,
    )

    print("Longest events per share (UTC)")
    for share, events in longest.items():
        print(f"  {label(share)}")
        print_table(["county", "state", "start", "end", "hours"], events)

    print(
        f"Harris events overlapping Beryl's {must_count:,}+ span "
        f"({fmt_time(beryl_start)} to {fmt_time(beryl_end)} UTC)"
    )
    print_table(
        ["share", "events", "first start", "last end", "customer-hours"], beryl_rows
    )

    print("Where each check flips (shares above the value fail or split)")
    pinellas, beryl, big = flips["pinellas"], flips["beryl"], flips["big"]
    print_table(
        ["check", "flips above", "at (UTC)", "reading", "customers"],
        [
            (
                f"Pinellas splits (Helene peak {helene_peak:,}, Milton peak {milton_peak:,})",
                fmt_share(pinellas[0]),
                fmt_time(pinellas[1]),
                pinellas[2],
                pinellas_customers,
            ),
            (
                f"Harris splits Beryl (peak {beryl_peak:,})",
                fmt_share(beryl[0]),
                fmt_time(beryl[1]),
                beryl[2],
                harris_customers,
            ),
            (
                f"First {must_count:,}+ outage lost ({first_lost[0]} {first_lost[1]})",
                fmt_share(big[0]),
                fmt_time(big[1]),
                big[2],
                first_lost[4],
            ),
        ],
    )

    mismatches = [
        label(share)
        for share, (splits, one, lost) in observed.items()
        if share
        and (
            splits != (share > pinellas[0])
            or one != (share <= beryl[0])
            or (lost == 0) != (share <= big[0])
        )
    ]
    if mismatches:
        print(
            f"WARNING: flip points disagree with the sweep at {', '.join(mismatches)}\n"
        )
    else:
        print("The flip points agree with the sweep at every share.\n")

    print(
        "Margins: how far each share could move before a check fails. "
        "Pinellas = share / its flip, the others = flip / share."
    )
    margin_rows = []
    best = None
    for share in shares:
        margins = (
            share / pinellas[0] if pinellas[0] else math.inf,
            beryl[0] / share,
            big[0] / share,
        )
        safe = margins[0] > 1 and margins[1] >= 1 and margins[2] >= 1
        weakest = min(margins)
        margin_rows.append(
            (
                label(share),
                *[fmt_margin(m) for m in margins],
                fmt_margin(weakest),
                "yes" if safe else "no",
            )
        )
        if safe and (best is None or weakest > best[1]):
            best = (share, weakest)
    print_table(
        ["share", "Pinellas", "Beryl", f"{must_count:,}+", "weakest", "all pass"],
        margin_rows,
    )
    upper = min(beryl[0], big[0])
    if pinellas[0] < upper:
        balanced = math.sqrt(max(pinellas[0], 1e-12) * upper)
        print(
            f"Safe range: above {fmt_share(pinellas[0])} and up to {fmt_share(upper)}. "
            f"The share with equal margins on both sides is {balanced:.4%}."
        )
    if best:
        print(
            f"Recommended among the candidates: {label(best[0])} "
            f"(weakest margin {fmt_margin(best[1])})."
        )
    else:
        print("No candidate share passes all three checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
