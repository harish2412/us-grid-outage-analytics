"""Profile the raw EAGLE-I files with DuckDB, one year at a time.

Reads data/raw/eaglei/<year>/eaglei_outages_<year>.csv and the metadata files
(read-only), runs data-quality checks, and refreshes the tables in
docs/data_profile.md between the profile markers. Text outside the markers
(my written findings) is preserved.

Usage:
    uv run python scripts/profile_eaglei.py
    uv run python scripts/profile_eaglei.py --years 2024
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config" / "pipeline.yml"
START_MARKER = "<!-- profile:start -->"
END_MARKER = "<!-- profile:end -->"


def load_config() -> dict:
    with CONFIG_PATH.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def sql_path(path: Path) -> str:
    """Quote a file path as a SQL string literal (forward slashes, escaped quotes)."""
    return "'" + path.as_posix().replace("'", "''") + "'"


def fmt(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value).replace("|", "\\|")


def md_table(headers: list[str], rows: list[tuple]) -> str:
    if not rows:
        return "_none_\n"
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def connect(cfg: dict) -> duckdb.DuckDBPyConnection:
    db = cfg["duckdb"]
    temp_dir = PROJECT_ROOT / db["temp_directory"]
    temp_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{db['memory_limit']}'")
    con.execute(f"SET threads = {int(db['threads'])}")
    con.execute(f"SET temp_directory = {sql_path(temp_dir)}")
    con.execute(f"SET TimeZone = '{db['timezone']}'")
    return con


def memory_used_mb(con: duckdb.DuckDBPyConnection) -> float:
    (used,) = con.execute("SELECT SUM(memory_usage_bytes) / 1e6 FROM duckdb_memory()").fetchone()
    return used or 0.0


def read_header(path: Path) -> tuple[list[str], bool]:
    """Return the header columns and whether the file starts with a UTF-8 BOM."""
    with path.open("rb") as fh:
        has_bom = fh.read(3) == b"\xef\xbb\xbf"
    with path.open(encoding="utf-8-sig") as fh:
        header = fh.readline().strip().split(",")
    return header, has_bom


def load_mcc(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Load MCC.csv as text, keep raw values, and add a padded FIPS and typed count."""
    # header=false + skip=1 sidesteps the BOM in the first column name.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mcc_raw AS
        SELECT
            county_fips AS fips_raw,
            customers AS customers_raw,
            CASE WHEN county_fips ~ '^[0-9]+$' THEN LPAD(county_fips, 5, '0') END AS fips5,
            TRY_CAST(customers AS BIGINT) AS customers
        FROM read_csv({sql_path(path)}, header = false, skip = 1, all_varchar = true,
                      names = ['county_fips', 'customers'])
        """
    )
    con.execute(
        "CREATE OR REPLACE TABLE mcc AS SELECT fips5, customers FROM mcc_raw WHERE fips5 IS NOT NULL"
    )


def profile_mcc(con: duckdb.DuckDBPyConnection, path: Path, cfg: dict) -> str:
    prof = cfg["eaglei"]["profile"]
    ratio_flag = prof["denominator_ratio_flag"]
    min_cust = prof["min_denominator_customers"]
    top_n = prof["top_n"]
    header, has_bom = read_header(path)
    out = ["## MCC.csv (modeled customers per county)\n"]

    (
        rows,
        non_numeric,
        grand_total,
        county_sum,
        dup_fips,
        short_fips,
        under_min,
        zero_cust,
        pr,
        vi,
    ) = con.execute(
        """
        WITH
        -- FIPS codes that appear more than once after padding to 5 digits
        dups AS (
            SELECT fips5 FROM mcc GROUP BY fips5 HAVING COUNT(*) > 1
        )
        SELECT
            (SELECT COUNT(*) FROM mcc_raw),
            (SELECT COUNT(*) FROM mcc_raw WHERE fips5 IS NULL),
            (SELECT MAX(TRY_CAST(customers_raw AS BIGINT)) FROM mcc_raw
                WHERE fips_raw ILIKE '%total%'),
            (SELECT SUM(customers) FROM mcc),
            (SELECT COUNT(*) FROM dups),
            (SELECT COUNT(*) FROM mcc_raw WHERE fips5 IS NOT NULL AND LENGTH(fips_raw) < 5),
            (SELECT COUNT(*) FROM mcc WHERE customers < ?),
            (SELECT COUNT(*) FROM mcc WHERE customers = 0),
            (SELECT COUNT(*) FROM mcc WHERE fips5 LIKE '72%'),
            (SELECT COUNT(*) FROM mcc WHERE fips5 LIKE '78%')
        """,
        [min_cust],
    ).fetchone()
    labels = con.execute(
        "SELECT fips_raw, customers_raw FROM mcc_raw WHERE fips5 IS NULL"
    ).fetchall()
    out.append(
        md_table(
            ["metric", "value"],
            [
                ("header", ", ".join(header)),
                ("starts with UTF-8 BOM", has_bom),
                ("rows (excluding header)", rows),
                ("non-numeric FIPS rows", non_numeric),
                ("Grand Total value", grand_total),
                ("sum of county rows", county_sum),
                ("Grand Total equals sum of counties", grand_total == county_sum),
                ("county rows", rows - non_numeric),
                ("FIPS shorter than 5 digits (leading zeros lost)", short_fips),
                ("duplicate FIPS after padding", dup_fips),
                (f"counties with fewer than {min_cust:,} customers", under_min),
                ("counties with 0 customers", zero_cust),
                ("Puerto Rico counties (72xxx)", pr),
                ("US Virgin Islands districts (78xxx)", vi),
            ],
        )
    )
    out.append("\nNon-numeric FIPS rows\n\n" + md_table(["fips", "customers"], labels))

    length_dist = con.execute(
        "SELECT LENGTH(fips_raw) AS len, COUNT(*) FROM mcc_raw WHERE fips5 IS NOT NULL GROUP BY 1 ORDER BY 1"
    ).fetchall()
    out.append("\nFIPS length before padding\n\n" + md_table(["length", "rows"], length_dist))

    # Coverage of FIPS codes between MCC and each outage year
    coverage = con.execute(
        """
        WITH
        -- Distinct counties per outage year (saved while profiling each year)
        yr AS (
            SELECT year, fips5 FROM year_fips
        )
        SELECT
            yr_list.year::VARCHAR AS year,
            COUNT(*) FILTER (WHERE m.fips5 IS NULL) AS in_outages_not_mcc,
            (SELECT COUNT(*) FROM mcc WHERE fips5 NOT IN
                (SELECT fips5 FROM yr WHERE yr.year = yr_list.year)) AS in_mcc_not_outages
        FROM (SELECT DISTINCT year FROM yr) AS yr_list
        JOIN yr ON yr.year = yr_list.year
        LEFT JOIN mcc AS m ON m.fips5 = yr.fips5
        GROUP BY yr_list.year
        ORDER BY yr_list.year
        """
    ).fetchall()
    out.append(
        "\nFIPS coverage between MCC and the outage files\n\n"
        + md_table(
            ["year", "FIPS in outages but not MCC", "FIPS in MCC but not outages"],
            coverage,
        )
    )

    if con.execute("SELECT COUNT(*) FROM tc2024").fetchone()[0] == 0:
        out.append(
            "\n2024 total_customers is not available. Run with 2024 to compare denominators.\n"
        )
        return "\n".join(out)

    compare = con.execute(
        """
        WITH
        -- Every county seen in MCC, the 2024 totals, or any profiled outage year
        all_fips AS (
            SELECT fips5 FROM mcc
            UNION
            SELECT fips5 FROM tc2024
            UNION
            SELECT fips5 FROM year_fips
        ),
        -- One row per county with both candidate denominators
        both_sources AS (
            SELECT
                a.fips5,
                m.customers AS mcc_customers,
                t.total_customers AS tc2024
            FROM all_fips AS a
            LEFT JOIN mcc AS m ON m.fips5 = a.fips5
            LEFT JOIN tc2024 AS t ON t.fips5 = a.fips5
        ),
        -- Ratio of the larger to the smaller value when both exist
        ratios AS (
            SELECT *,
                CASE WHEN mcc_customers > 0 AND tc2024 > 0
                     THEN GREATEST(mcc_customers, tc2024) / LEAST(mcc_customers, tc2024)
                END AS ratio
            FROM both_sources
        ),
        -- Denominator under the project's one-denominator-per-county rule, to measure its effect
        rule AS (
            SELECT *,
                CASE
                    WHEN tc2024 IS NOT NULL AND ratio > ? THEN GREATEST(tc2024, mcc_customers)
                    WHEN tc2024 IS NOT NULL THEN tc2024
                    WHEN mcc_customers IS NOT NULL THEN mcc_customers
                END AS denominator
            FROM ratios
        )
        SELECT
            COUNT(*) FILTER (WHERE mcc_customers IS NOT NULL AND tc2024 IS NOT NULL),
            COUNT(*) FILTER (WHERE mcc_customers IS NOT NULL AND tc2024 IS NULL),
            COUNT(*) FILTER (WHERE mcc_customers IS NULL AND tc2024 IS NOT NULL),
            COUNT(*) FILTER (WHERE ratio > ?),
            COUNT(*) FILTER (WHERE ratio > ? AND tc2024 > mcc_customers),
            COUNT(*) FILTER (WHERE ratio > ? AND mcc_customers > tc2024),
            MEDIAN(ratio),
            COUNT(*) FILTER (WHERE denominator IS NULL OR denominator = 0),
            COUNT(*) FILTER (WHERE denominator > 0 AND denominator < ?)
        FROM rule
        """,
        [ratio_flag, ratio_flag, ratio_flag, ratio_flag, min_cust],
    ).fetchone()
    out.append(
        "\nMCC compared with 2024 total_customers (largest value per county)\n\n"
        + md_table(
            ["metric", "value"],
            [
                ("counties in both", compare[0]),
                ("MCC only (no 2024 value)", compare[1]),
                ("2024 only (no MCC value)", compare[2]),
                (f"differ by more than {ratio_flag:g}x", compare[3]),
                ("  of which 2024 value is larger (MCC undercounts)", compare[4]),
                ("  of which MCC is larger", compare[5]),
                ("median ratio (larger / smaller)", compare[6]),
                ("no usable denominator under the denominator rule", compare[7]),
                (f"denominator below {min_cust:,} under the rule", compare[8]),
            ],
        )
    )
    biggest = con.execute(
        """
        SELECT m.fips5, m.customers, t.total_customers,
               ROUND(GREATEST(m.customers, t.total_customers)
                     / LEAST(m.customers, t.total_customers), 1) AS ratio
        FROM mcc AS m
        JOIN tc2024 AS t ON t.fips5 = m.fips5
        WHERE m.customers > 0 AND t.total_customers > 0
        ORDER BY ratio DESC, m.fips5
        LIMIT ?
        """,
        [top_n],
    ).fetchall()
    no_denominator = con.execute(
        """
        WITH
        -- Outage counties with neither an MCC value nor a 2024 total_customers
        missing AS (
            SELECT fips5, STRING_AGG(DISTINCT year::VARCHAR, ', ' ORDER BY year::VARCHAR) AS seen_in
            FROM year_fips
            WHERE fips5 NOT IN (SELECT fips5 FROM mcc)
              AND fips5 NOT IN (SELECT fips5 FROM tc2024)
            GROUP BY fips5
        )
        SELECT * FROM missing ORDER BY fips5
        """
    ).fetchall()
    out.append(
        "\nOutage counties with no denominator (has_denominator = false under the rule)\n\n"
        + md_table(["fips", "outage years"], no_denominator)
    )
    out.append(
        f"\nLargest differences (top {top_n})\n\n"
        + md_table(["fips", "MCC", "2024 total_customers", "ratio"], biggest)
    )
    case_fips = prof["checks"]["undercount_fips"]
    case = con.execute(
        """
        SELECT ? AS fips5,
               (SELECT customers FROM mcc WHERE fips5 = ?),
               (SELECT total_customers FROM tc2024 WHERE fips5 = ?),
               (SELECT n_values FROM tc2024 WHERE fips5 = ?)
        """,
        [case_fips, case_fips, case_fips, case_fips],
    ).fetchall()
    out.append(
        f"\nCase check, FIPS {case_fips}\n\n"
        + md_table(["fips", "MCC", "2024 total_customers (max)", "distinct 2024 values"], case)
    )
    return "\n".join(out)


def profile_small_metadata(con: duckdb.DuckDBPyConnection, meta_dir: Path) -> str:
    out = ["## coverage_history.csv and DQI.csv\n"]
    cov = con.execute(
        f"""
        WITH
        -- Year is stored as a M/D/YY date string; parse it to a year number
        parsed AS (
            SELECT YEAR(STRPTIME(year, '%m/%d/%y'))::VARCHAR AS yr, state
            FROM read_csv({sql_path(meta_dir / "coverage_history.csv")}, all_varchar = true)
        )
        SELECT COUNT(*), MIN(yr), MAX(yr), COUNT(DISTINCT state) FROM parsed
        """
    ).fetchone()
    dqi = con.execute(
        f"""
        SELECT COUNT(*), MIN(year), MAX(year), COUNT(DISTINCT fema)
        FROM read_csv({sql_path(meta_dir / "DQI.csv")}, all_varchar = true)
        """
    ).fetchone()
    out.append(
        md_table(
            ["file", "rows", "first year", "last year", "distinct groups"],
            [
                ("coverage_history.csv (by state)", *cov),
                ("DQI.csv (by FEMA region)", *dqi),
            ],
        )
    )
    return "\n".join(out)


def profile_empty_values(
    con: duckdb.DuckDBPyConnection, empty_rows: int, step: int, top_n: int
) -> str:
    """Rows whose customers-out value is empty, and how long the runs of them last per county."""
    out = ["### Empty customers-out values\n"]
    if not empty_rows:
        out.append("No row has an empty customers-out value.\n")
        return "\n".join(out)
    summary = con.execute(
        """
        SELECT COUNT(DISTINCT fips5), COUNT(DISTINCT ts)
        FROM y WHERE customers_out IS NULL AND customers_bad IS NULL
        """
    ).fetchone()
    # A run is a stretch of consecutive slots in which one county reports only empty values.
    runs = con.execute(
        f"""
        WITH
        empty_slots AS (
            SELECT fips5, TIME_BUCKET(INTERVAL {step} MINUTE, ts) AS slot
            FROM y
            WHERE fips5 IS NOT NULL AND ts IS NOT NULL
            GROUP BY fips5, slot
            HAVING COUNT(customers_out) = 0 AND COUNT(customers_bad) = 0
        ),
        islands AS (
            SELECT fips5, slot,
                   CAST(EPOCH(slot) AS BIGINT) // {step * 60}
                       - ROW_NUMBER() OVER (PARTITION BY fips5 ORDER BY slot) AS grp
            FROM empty_slots
        ),
        run_lengths AS (
            SELECT fips5, grp, COUNT(*) AS slots
            FROM islands
            GROUP BY fips5, grp
        )
        SELECT
            CASE
                WHEN slots = 1 THEN '1 slot'
                WHEN slots <= 4 THEN '2 to 4 slots (up to 1 h)'
                WHEN slots <= 96 THEN '5 to 96 slots (up to 24 h)'
                ELSE 'over 96 slots'
            END AS run_length,
            COUNT(*) AS runs,
            SUM(slots) AS slots
        FROM run_lengths
        GROUP BY run_length
        ORDER BY MIN(slots)
        """
    ).fetchall()
    worst = con.execute(
        """
        SELECT ts, COUNT(*) FILTER (WHERE customers_out IS NULL) AS empty, COUNT(*) AS rows
        FROM y WHERE ts IS NOT NULL
        GROUP BY ts
        HAVING COUNT(*) FILTER (WHERE customers_out IS NULL) > 0
        ORDER BY empty * 1.0 / rows DESC, ts LIMIT ?
        """,
        [top_n],
    ).fetchall()
    every_county_empty = con.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT ts FROM y WHERE ts IS NOT NULL GROUP BY ts HAVING COUNT(customers_out) = 0
        )
        """
    ).fetchone()[0]
    out.append(
        md_table(
            ["metric", "value"],
            [
                ("rows with an empty value", empty_rows),
                ("counties with at least one", summary[0]),
                ("timestamps with at least one", summary[1]),
                ("timestamps where every row is empty", every_county_empty),
            ],
        )
    )
    out.append(
        "\nRuns of consecutive empty slots per county\n\n"
        + md_table(["run length", "runs", "slots"], runs)
    )
    out.append(
        f"\nTimestamps with the largest share of empty rows (top {top_n})\n\n"
        + md_table(["timestamp (UTC)", "empty rows", "rows"], worst)
    )
    return "\n".join(out)


def profile_fips_changes(con: duckdb.DuckDBPyConnection, years: list[int]) -> str:
    """FIPS codes that start or stop reporting from one profiled year to the next."""
    out = ["## FIPS codes that appear or disappear between years\n"]
    if len(years) < 2:
        out.append("Only one year was profiled.\n")
        return "\n".join(out)
    rows = con.execute(
        """
        WITH
        pairs AS (
            SELECT year, LAG(year) OVER (ORDER BY year) AS prev_year
            FROM (SELECT DISTINCT year FROM year_fips)
        )
        SELECT p.year::VARCHAR AS year, 'new' AS change, c.fips5, c.county, c.state, c.first_ts, c.last_ts, c.rows
        FROM pairs AS p
        JOIN year_fips AS c ON c.year = p.year
        WHERE p.prev_year IS NOT NULL
          AND c.fips5 NOT IN (SELECT fips5 FROM year_fips WHERE year < p.year)
        UNION ALL
        SELECT p.year::VARCHAR, 'gone', c.fips5, c.county, c.state, c.first_ts, c.last_ts, c.rows
        FROM pairs AS p
        JOIN year_fips AS c ON c.year = p.prev_year
        WHERE c.fips5 NOT IN (SELECT fips5 FROM year_fips WHERE year = p.year)
        ORDER BY 1, 2 DESC, 3
        """
    ).fetchall()
    out.append(
        "A code is new when no earlier profiled year has it, and gone when the year before had it "
        "but this year does not. First and last timestamps are within the year the row is listed "
        "under for new codes, and within the year before for gone codes.\n\n"
        + md_table(
            [
                "year",
                "change",
                "fips",
                "county",
                "state",
                "first timestamp",
                "last timestamp",
                "rows",
            ],
            rows,
        )
    )
    return "\n".join(out)


def profile_year(con: duckdb.DuckDBPyConnection, year: int, cfg: dict) -> str:
    ecfg = cfg["eaglei"]
    prof = ecfg["profile"]
    top_n = prof["top_n"]
    step = ecfg["interval_minutes"]
    path = (
        PROJECT_ROOT / ecfg["raw_dir"] / str(year) / ecfg["outage_file_pattern"].format(year=year)
    )
    src = sql_path(path)
    header, has_bom = read_header(path)

    aliases = ecfg["column_aliases"]["customers_out"]
    cust_col = next((c for c in header if c in aliases), None)
    if cust_col is None:
        raise SystemExit(
            f"{path.name}: no customers-out column among {aliases}; header is {header}"
        )
    has_total = "total_customers" in header

    out = [f"## {year}: {path.name}\n"]

    guessed = con.execute(f"DESCRIBE SELECT * FROM read_csv({src})").fetchall()
    out.append("### Columns\n")
    out.append(
        md_table(
            ["column", "type DuckDB would guess"],
            [(name, ctype) for name, ctype, *_ in guessed],
        )
    )
    bom_text = "starts" if has_bom else "does not start"
    out.append(
        f"\nThe customers-out column is `{cust_col}`. The file {bom_text} with a UTF-8 BOM.\n"
    )

    # Null counts per raw column, in one scan of the file read as text.
    null_exprs = ", ".join(f'COUNT(*) - COUNT("{c}")' for c in header)
    nulls = con.execute(f"SELECT {null_exprs} FROM read_csv({src}, all_varchar = true)").fetchone()

    # Load once and keep the raw text only where a value fails to parse, to save memory.
    total_raw = "total_customers" if has_total else "NULL"
    t0 = time.perf_counter()
    con.execute(
        f"""
        CREATE OR REPLACE TABLE y AS
        WITH
        -- Read every column as text so nothing is silently converted
        raw AS (
            SELECT * FROM read_csv({src}, all_varchar = true)
        )
        SELECT
            fips_code AS fips_raw,
            CASE WHEN fips_code ~ '^[0-9]+$' THEN LPAD(fips_code, 5, '0') END AS fips5,
            county,
            state,
            TRY_CAST("{cust_col}" AS BIGINT) AS customers_out,
            CASE WHEN TRY_CAST("{cust_col}" AS BIGINT) IS NULL THEN "{cust_col}" END AS customers_bad,
            TRY_CAST(run_start_time AS TIMESTAMP) AS ts,
            CASE WHEN TRY_CAST(run_start_time AS TIMESTAMP) IS NULL THEN run_start_time END AS ts_bad,
            TRY_CAST({total_raw} AS BIGINT) AS total_customers
        FROM raw
        """
    )
    load_s = time.perf_counter() - t0
    mem_mb = memory_used_mb(con)
    print(f"  {year}: loaded in {load_s:.0f}s, DuckDB memory {mem_mb:,.0f} MB")

    con.execute(
        """
        INSERT INTO year_fips
        SELECT ?, fips5, MIN(county), MIN(state), MIN(ts), MAX(ts), COUNT(*)
        FROM y WHERE fips5 IS NOT NULL
        GROUP BY fips5
        """,
        [year],
    )
    if has_total:
        con.execute(
            """
            INSERT INTO tc2024
            SELECT fips5, MAX(total_customers), COUNT(DISTINCT total_customers)
            FROM y WHERE fips5 IS NOT NULL AND total_customers IS NOT NULL
            GROUP BY fips5
            """
        )

    ov = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(DISTINCT fips_raw),
            COUNT(DISTINCT fips5),
            COUNT(DISTINCT state),
            MIN(ts), MAX(ts),
            COUNT(*) FILTER (WHERE ts_bad IS NOT NULL),
            COUNT(*) FILTER (WHERE YEAR(ts) <> ?),
            COUNT(*) FILTER (WHERE customers_bad IS NOT NULL),
            COUNT(*) FILTER (WHERE customers_out = 0),
            COUNT(*) FILTER (WHERE customers_out < 0),
            MAX(customers_out),
            COUNT(*) FILTER (WHERE fips5 IS NULL),
            COUNT(*) FILTER (WHERE LENGTH(fips_raw) < 5),
            COUNT(DISTINCT fips5) FILTER (WHERE fips5 LIKE '72%'),
            COUNT(DISTINCT fips5) FILTER (WHERE fips5 LIKE '78%'),
            COUNT(DISTINCT ts)
        FROM y
        """,
        [year],
    ).fetchone()
    zeros = con.execute(
        f"""
        WITH
        -- Previous reading for the same county, to see what a zero row follows
        lagged AS (
            SELECT customers_out,
                   LAG(customers_out) OVER w AS prev_out,
                   ts - LAG(ts) OVER w AS since_prev
            FROM y
            WINDOW w AS (PARTITION BY fips5 ORDER BY ts)
        )
        SELECT
            COUNT(*) FILTER (WHERE prev_out > 0 AND since_prev = INTERVAL {step} MINUTE),
            COUNT(*) FILTER (WHERE prev_out = 0 AND since_prev = INTERVAL {step} MINUTE),
            COUNT(*) FILTER (WHERE since_prev IS NULL OR since_prev <> INTERVAL {step} MINUTE)
        FROM lagged
        WHERE customers_out = 0
        """
    ).fetchone()
    out.append("### Overview\n")
    out.append(
        md_table(
            ["metric", "value"],
            [
                ("rows", ov[0]),
                ("distinct FIPS (raw text)", ov[1]),
                ("distinct FIPS (5-digit)", ov[2]),
                ("distinct state values", ov[3]),
                ("min timestamp", ov[4]),
                ("max timestamp", ov[5]),
                ("distinct timestamps", ov[16]),
                ("timestamps that fail to parse", ov[6]),
                (f"timestamps outside {year}", ov[7]),
                ("customers out that fail to parse", ov[8]),
                ("rows with customers out = 0", ov[9]),
                ("  zero right after a positive reading (15 min earlier)", zeros[0]),
                ("  zero right after another zero (15 min earlier)", zeros[1]),
                ("  zero with no reading 15 min earlier", zeros[2]),
                ("rows with customers out < 0", ov[10]),
                ("max customers out", ov[11]),
                ("non-numeric FIPS", ov[12]),
                ("FIPS shorter than 5 digits (leading zeros lost)", ov[13]),
                ("Puerto Rico counties (72xxx)", ov[14]),
                ("US Virgin Islands districts (78xxx)", ov[15]),
            ],
        )
    )
    out.append(
        "\nNull counts (raw text)\n\n"
        + md_table(["column", "nulls"], list(zip(header, nulls, strict=True)))
    )

    names = con.execute(
        """
        WITH
        -- FIPS codes reported under more than one county or state name
        multi AS (
            SELECT fips5, COUNT(DISTINCT county) AS n_county, COUNT(DISTINCT state) AS n_state,
                   STRING_AGG(DISTINCT county, ' / ') AS counties
            FROM y WHERE fips5 IS NOT NULL
            GROUP BY fips5
            HAVING COUNT(DISTINCT county) > 1 OR COUNT(DISTINCT state) > 1
        )
        SELECT * FROM multi ORDER BY fips5 LIMIT ?
        """,
        [top_n],
    ).fetchall()
    out.append(
        "\nFIPS with more than one county or state name\n\n"
        + md_table(["fips", "county names", "state names", "counties"], names)
    )

    top = con.execute(
        "SELECT fips5, county, state, ts, customers_out FROM y ORDER BY customers_out DESC NULLS LAST, fips5, ts LIMIT ?",
        [top_n],
    ).fetchall()
    out.append("### Largest customers-out readings\n")
    out.append(md_table(["fips", "county", "state", "timestamp (UTC)", "customers out"], top))

    dup = con.execute(
        """
        WITH
        -- Pairs that occur more than once, and whether their readings agree
        pairs AS (
            SELECT fips5, ts, COUNT(*) AS n, COUNT(DISTINCT customers_out) AS n_values
            FROM y
            GROUP BY fips5, ts
            HAVING COUNT(*) > 1
        )
        SELECT COUNT(*), COALESCE(SUM(n - 1), 0), COUNT(*) FILTER (WHERE n_values > 1)
        FROM pairs
        """
    ).fetchone()
    out.append("### Duplicate (fips, timestamp) pairs\n")
    out.append(
        md_table(
            ["metric", "value"],
            [
                ("pairs with more than one row", dup[0]),
                ("extra rows beyond the first", dup[1]),
                ("pairs with conflicting customers out", dup[2]),
            ],
        )
    )
    if dup[0]:
        dup_examples = con.execute(
            """
            SELECT fips5, ts, COUNT(*) AS n, STRING_AGG(customers_out::VARCHAR, ', ') AS readings
            FROM y GROUP BY fips5, ts HAVING COUNT(*) > 1
            ORDER BY n DESC, fips5, ts LIMIT ?
            """,
            [top_n],
        ).fetchall()
        out.append("\n" + md_table(["fips", "timestamp", "rows", "readings"], dup_examples))

    out.append(profile_empty_values(con, nulls[header.index(cust_col)], step, top_n))

    off = con.execute(
        """
        SELECT ts, COUNT(*) AS rows
        FROM y
        WHERE ts IS NOT NULL AND (MINUTE(ts) % ? <> 0 OR SECOND(ts) <> 0)
        GROUP BY ts ORDER BY ts
        """,
        [step],
    ).fetchall()
    collisions = con.execute(
        f"""
        WITH
        -- Off-grid rows floored to their slot
        floored AS (
            SELECT fips5, TIME_BUCKET(INTERVAL {step} MINUTE, ts) AS slot
            FROM y
            WHERE ts IS NOT NULL AND (MINUTE(ts) % {step} <> 0 OR SECOND(ts) <> 0)
        )
        -- Rows that would duplicate an existing on-grid row after flooring
        SELECT COUNT(*)
        FROM floored AS f
        JOIN y ON y.fips5 = f.fips5 AND y.ts = f.slot
        """
    ).fetchone()[0]
    out.append("### Off-grid timestamps\n")
    out.append(
        md_table(
            ["metric", "value"],
            [
                (f"distinct timestamps not on a {step}-minute mark", len(off)),
                ("rows at those timestamps", sum(r[1] for r in off)),
                (
                    "rows that would collide with an existing on-grid row after flooring",
                    collisions,
                ),
            ],
        )
        + "\n"
        + md_table(["timestamp", "rows"], off[:top_n])
    )

    # Timestamps missing nationwide, found with the gaps-and-islands pattern.
    con.execute(
        f"""
        CREATE OR REPLACE TABLE gaps AS
        WITH
        -- Every expected collection slot in the year
        grid AS (
            SELECT slot
            FROM generate_series(TIMESTAMP '{year}-01-01',
                                 TIMESTAMP '{year + 1}-01-01' - INTERVAL {step} MINUTE,
                                 INTERVAL {step} MINUTE) AS g(slot)
        ),
        -- Slots with at least one row anywhere (off-grid times floored to their slot)
        present AS (
            SELECT DISTINCT TIME_BUCKET(INTERVAL {step} MINUTE, ts) AS slot
            FROM y WHERE ts IS NOT NULL
        ),
        -- Slots with no row in any county: collection gaps
        missing AS (
            SELECT slot FROM grid
            ANTI JOIN present USING (slot)
        ),
        -- Consecutive missing slots share the same (slot number - row number)
        islands AS (
            SELECT slot,
                   CAST(EPOCH(slot) AS BIGINT) // {step * 60}
                       - ROW_NUMBER() OVER (ORDER BY slot) AS grp
            FROM missing
        )
        SELECT MIN(slot) AS gap_start,
               MAX(slot) + INTERVAL {step} MINUTE AS gap_end,
               COUNT(*) AS slots
        FROM islands
        GROUP BY grp
        """
    )
    expected = con.execute(
        f"SELECT COUNT(*) FROM generate_series(TIMESTAMP '{year}-01-01', "
        f"TIMESTAMP '{year + 1}-01-01' - INTERVAL {step} MINUTE, INTERVAL {step} MINUTE)"
    ).fetchone()[0]
    gsum = con.execute(
        "SELECT COUNT(*), COALESCE(SUM(slots), 0), MAX(slots), "
        "COUNT(*) FILTER (WHERE slots = 1) FROM gaps"
    ).fetchone()
    longest = con.execute(
        "SELECT gap_start, gap_end, slots, ROUND(slots * ? / 60.0, 2) FROM gaps "
        "ORDER BY slots DESC, gap_start LIMIT ?",
        [step, top_n],
    ).fetchall()
    out.append("### Timestamps missing nationwide\n")
    out.append(
        md_table(
            ["metric", "value"],
            [
                (f"expected {step}-minute slots in {year}", expected),
                ("slots with no row in any county", gsum[1]),
                ("share of slots missing (%)", f"{100 * gsum[1] / expected:.3f}"),
                ("separate gaps", gsum[0]),
                ("gaps of a single slot", gsum[3]),
                (f"longest gap ({step}-minute slots)", gsum[2]),
            ],
        )
    )
    out.append(
        f"\nLongest gaps (top {top_n})\n\n"
        + md_table(["gap start (UTC)", "gap end (UTC)", "slots", "hours"], longest)
    )

    out.append("### Customers out greater than total customers\n")
    if has_total:
        ex = con.execute(
            """
            SELECT COUNT(*), COUNT(DISTINCT fips5),
                   COUNT(*) FILTER (WHERE total_customers IS NULL OR total_customers = 0)
            FROM y WHERE customers_out > total_customers
            """
        ).fetchone()
        ex_top = con.execute(
            """
            SELECT fips5, county, state, ts, customers_out, total_customers,
                   ROUND(customers_out / total_customers, 2) AS ratio
            FROM y WHERE customers_out > total_customers AND total_customers > 0
            ORDER BY customers_out - total_customers DESC, fips5, ts LIMIT ?
            """,
            [top_n],
        ).fetchall()
        varying = con.execute("SELECT COUNT(*) FROM tc2024 WHERE n_values > 1").fetchone()[0]
        out.append(
            "Against the file's own `total_customers`\n\n"
            + md_table(
                ["metric", "value"],
                [
                    ("rows", ex[0]),
                    ("counties", ex[1]),
                    ("counties whose total_customers changes during the year", varying),
                ],
            )
            + f"\nLargest excess (top {top_n})\n\n"
            + md_table(
                [
                    "fips",
                    "county",
                    "state",
                    "timestamp",
                    "customers out",
                    "total customers",
                    "ratio",
                ],
                ex_top,
            )
        )
    mx = con.execute(
        """
        WITH
        -- Readings joined to the MCC modeled customer count on 5-digit FIPS
        joined AS (
            SELECT y.fips5, y.county, y.state, y.ts, y.customers_out, m.customers
            FROM y JOIN mcc AS m ON m.fips5 = y.fips5
        )
        SELECT COUNT(*) FILTER (WHERE customers_out > customers),
               COUNT(DISTINCT fips5) FILTER (WHERE customers_out > customers)
        FROM joined
        """
    ).fetchone()
    mx_top = con.execute(
        """
        WITH
        -- Worst reading per county where customers out exceeds MCC
        worst AS (
            SELECT y.fips5, y.county, y.state, y.ts, y.customers_out, m.customers,
                   ROW_NUMBER() OVER (PARTITION BY y.fips5 ORDER BY y.customers_out DESC, y.ts) AS rn
            FROM y JOIN mcc AS m ON m.fips5 = y.fips5
            WHERE y.customers_out > m.customers AND m.customers > 0
        )
        SELECT fips5, county, state, ts, customers_out, customers,
               ROUND(customers_out / customers, 2)
        FROM worst WHERE rn = 1
        ORDER BY customers_out / customers DESC, fips5 LIMIT ?
        """,
        [top_n],
    ).fetchall()
    out.append(
        "\nAgainst MCC modeled customers\n\n"
        + md_table(["metric", "value"], [("rows", mx[0]), ("counties", mx[1])])
        + f"\nCounties with the highest ratio (worst reading each, top {top_n})\n\n"
        + md_table(
            ["fips", "county", "state", "timestamp", "customers out", "MCC", "ratio"],
            mx_top,
        )
    )

    d = prof["checks"]["dropout"]
    if d["start_utc"].startswith(str(year)):
        drop = con.execute(
            """
            SELECT ts, customers_out
            FROM y
            WHERE fips5 = ? AND ts >= CAST(? AS TIMESTAMP) AND ts < CAST(? AS TIMESTAMP)
            ORDER BY ts
            """,
            [d["fips"], d["start_utc"], d["end_utc"]],
        ).fetchall()
        out.append(
            f"### Feed dropout check: FIPS {d['fips']}, {d['start_utc']} to {d['end_utc']} UTC\n"
        )
        out.append(md_table(["timestamp (UTC)", "customers out"], drop))

    con.execute("DROP TABLE y")
    con.execute("DROP TABLE gaps")
    return "\n".join(out)


def write_doc(doc_path: Path, body: str) -> None:
    """Replace the content between the profile markers, keeping everything else."""
    block = f"{START_MARKER}\n{body}\n{END_MARKER}"
    if doc_path.exists():
        text = doc_path.read_text(encoding="utf-8")
        if START_MARKER in text and END_MARKER in text:
            before = text.split(START_MARKER)[0]
            after = text.split(END_MARKER, 1)[1]
            doc_path.write_text(before + block + after, encoding="utf-8")
            return
        doc_path.write_text(text.rstrip() + "\n\n" + block + "\n", encoding="utf-8")
        return
    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text(
        "# EAGLE-I Data Profile\n\n## Key findings\n\n_To be written._\n\n" + block + "\n",
        encoding="utf-8",
    )


def main() -> int:
    cfg = load_config()
    ecfg = cfg["eaglei"]
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--years", nargs="+", type=int, default=ecfg["years"])
    years = sorted(set(parser.parse_args().years))

    raw_dir = PROJECT_ROOT / ecfg["raw_dir"]
    meta_dir = raw_dir / "metadata"
    con = connect(cfg)
    con.execute(
        "CREATE TABLE year_fips (year INTEGER, fips5 VARCHAR, county VARCHAR, state VARCHAR, "
        "first_ts TIMESTAMP, last_ts TIMESTAMP, rows BIGINT)"
    )
    con.execute("CREATE TABLE tc2024 (fips5 VARCHAR, total_customers BIGINT, n_values BIGINT)")
    load_mcc(con, meta_dir / "MCC.csv")

    started = time.perf_counter()
    sections = []
    for year in years:
        t0 = time.perf_counter()
        print(f"profiling {year} ...")
        sections.append(profile_year(con, year, cfg))
        print(f"  {year}: done in {time.perf_counter() - t0:.0f}s")
    sections.append(profile_fips_changes(con, years))
    print("profiling metadata ...")
    sections.append(profile_mcc(con, meta_dir / "MCC.csv", cfg))
    sections.append(profile_small_metadata(con, meta_dir))

    db = cfg["duckdb"]
    header = (
        "## Profile tables\n\n"
        f"Last refreshed {datetime.now(UTC):%Y-%m-%d %H:%M} UTC by "
        f"`uv run python scripts/profile_eaglei.py --years {' '.join(map(str, years))}` "
        f"(DuckDB {duckdb.__version__}, memory_limit {db['memory_limit']}, threads {db['threads']}). "
        "Raw files are read as text and never modified. Timestamps are shown as stored (UTC).\n"
    )
    doc_path = PROJECT_ROOT / ecfg["profile"]["output_doc"]
    write_doc(doc_path, header + "\n" + "\n\n".join(sections))
    print(
        f"wrote {doc_path.relative_to(PROJECT_ROOT).as_posix()} in {time.perf_counter() - started:.0f}s total"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
