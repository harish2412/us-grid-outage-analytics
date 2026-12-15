"""Profile the NOAA, NWS, EIA-861 and OE-417 raw files with DuckDB and measure county joins.

Reads data/raw/noaa_storms, nws_zones, eia861 and oe417 (read-only) and the EAGLE-I Parquet
copies for the county list, then refreshes the tables in docs/data_profile_sources.md between
the profile markers. Text outside the markers (my written findings) is kept.

County names are matched only to measure how far each source can reach EAGLE-I counties.
The pipeline itself joins on FIPS codes.

Usage:
    uv run python scripts/profile_sources.py
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd
from download_oe417 import read_summary_rows
from openpyxl import load_workbook
from profile_eaglei import (
    PROJECT_ROOT,
    connect,
    load_config,
    md_table,
    sql_path,
    write_doc,
)

# Stripped as many times as they repeat, so "Hillsborough" and "Hillsborough County" get the
# same key ("hills") even though one of them ends in "borough".
COUNTY_SUFFIX = re.compile(
    r"(county|parish|borough|censusarea|cityandborough|municipality)+$"
)
MONTHS = {
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
}
OE417_COLUMNS = {
    "Month": "event_month",
    "Event Month": "event_month",
    "Date Event Began": "date_began",
    "Date Began": "date_began",
    "Time Event Began": "time_began",
    "Time Began": "time_began",
    "Date of Restoration": "date_restored",
    "Date Restored": "date_restored",
    "Time of Restoration": "time_restored",
    "Time Restored": "time_restored",
    "Area Affected": "area_affected",
    "NERC Region": "nerc_region",
    "Alert Criteria": "alert_criteria",
    "Event Type": "event_type",
    "Demand Loss (MW)": "demand_loss_mw",
    "Number of Customers Affected": "customers_affected",
    "Customers Affected": "customers_affected",
}
# Known storms with documented times, used to check the NOAA time zone reading.
TIME_CHECKS = [
    (
        "Hurricane Ian landfall, Lee FL",
        "12",
        "202209",
        "Hurricane (Typhoon)",
        "COASTAL LEE",
        "2022-09-28 19:05",
    ),
    (
        "Rolling Fork tornado start, Issaquena MS",
        "28",
        "202303",
        "Tornado",
        "ISSAQUENA",
        "2023-03-25 00:57",
    ),
]


def name_key(text: object) -> str:
    return re.sub(r"[^a-z]", "", str(text).lower())


def county_key(text: object) -> str:
    return COUNTY_SUFFIX.sub("", name_key(text))


def pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 2) if whole else None


def table(headers: list[str], rows: list[tuple]) -> str:
    """md_table, with year columns printed without a thousands separator."""
    years = {i for i, h in enumerate(headers) if h == "year"}
    return md_table(
        headers,
        [
            tuple(
                str(v) if i in years and v is not None else v for i, v in enumerate(r)
            )
            for r in rows
        ],
    )


def rows_of(con: duckdb.DuckDBPyConnection, sql: str) -> list[tuple]:
    return con.execute(sql).fetchall()


def register_text_frame(
    con: duckdb.DuckDBPyConnection, name: str, columns: list[str], rows: list
) -> None:
    """Store Python rows as a DuckDB table of text columns. Empty cells become NULL."""

    def cell(value: object) -> str | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    frame = pd.DataFrame(
        [[cell(v) for v in row] for row in rows], columns=columns, dtype="object"
    )
    con.register("frame_view", frame)
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM frame_view")
    con.unregister("frame_view")


def load_reference(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    con.execute(
        f"""
        CREATE TABLE regions AS
        SELECT state_fips, state, state_abbr
        FROM read_csv({sql_path(PROJECT_ROOT / "data" / "reference" / "state_regions.csv")},
                      header = true, all_varchar = true)
        """
    )
    parquet = PROJECT_ROOT / cfg["databricks"]["parquet_dir"] / "*" / "*.parquet"
    counties = rows_of(
        con,
        f"""
        SELECT DISTINCT LPAD(fips_code, 5, '0'), county, state
        FROM read_parquet({sql_path(parquet)})
        """,
    )
    register_text_frame(
        con,
        "eaglei_counties",
        ["fips_code", "county", "state", "county_key"],
        [(f, c, s, county_key(c)) for f, c, s in counties],
    )
    parquet_2024 = (
        PROJECT_ROOT / cfg["databricks"]["parquet_dir"] / "2024" / "*.parquet"
    )
    con.execute(
        f"""
        CREATE TABLE eaglei_2024_counties AS
        SELECT LPAD(fips_code, 5, '0') AS fips_code, MAX(CAST(total_customers AS BIGINT)) AS customers
        FROM read_parquet({sql_path(parquet_2024)})
        GROUP BY 1
        """
    )
    # Read by position after the header line, so the BOM cannot touch a column name (D-019).
    mcc_path = PROJECT_ROOT / cfg["eaglei"]["raw_dir"] / "metadata" / "MCC.csv"
    con.execute(
        f"""
        CREATE TABLE mcc_counties AS
        SELECT LPAD(county_fips, 5, '0') AS fips_code, CAST(customers AS BIGINT) AS customers
        FROM read_csv({sql_path(mcc_path)}, header = false, skip = 1, all_varchar = true,
                      names = ['county_fips', 'customers'])
        WHERE TRY_CAST(county_fips AS INT) IS NOT NULL
        """
    )
    for name, source in [
        ("eaglei_2024_customers", "eaglei_2024_counties"),
        ("mcc_by_state", "mcc_counties"),
    ]:
        con.execute(
            f"""
            CREATE TABLE {name} AS
            SELECT r.state_abbr, SUM(c.customers) AS customers
            FROM {source} AS c
            INNER JOIN regions AS r ON r.state_fips = SUBSTR(c.fips_code, 1, 2)
            GROUP BY r.state_abbr
            """
        )


def manifest_rows(cfg: dict) -> list[tuple]:
    rows = []
    for source in ["noaa_storms", "nws_zones", "eia861", "oe417"]:
        raw_dir = PROJECT_ROOT / cfg["sources"][source]["raw_dir"]
        manifest = json.loads((raw_dir / "_manifest.json").read_text(encoding="utf-8"))
        for key, entry in manifest["files"].items():
            rows.append(
                (
                    source,
                    key,
                    round(entry["size_bytes"] / 1e6, 2),
                    entry["sha256"][:12],
                    entry["last_modified"] or "",
                )
            )
    return rows


def profile_noaa(con: duckdb.DuckDBPyConnection, cfg: dict) -> str:
    noaa = cfg["sources"]["noaa_storms"]
    raw_dir = PROJECT_ROOT / noaa["raw_dir"]
    files = sorted(raw_dir.glob("*/StormEvents_details-*.csv.gz"))
    con.execute(
        f"""
        CREATE TABLE noaa_raw AS
        SELECT *, CAST(regexp_extract(filename, '_d(\\d{{4}})_c', 1) AS INT) AS file_year
        FROM read_csv({sql_path(raw_dir / "*" / "StormEvents_details-*.csv.gz")},
                      header = true, all_varchar = true, filename = true)
        """
    )
    raw_columns = [
        c[0]
        for c in con.execute("DESCRIBE noaa_raw").fetchall()
        if c[0] not in ("filename", "file_year")
    ]

    # Python's csv module is an independent parser. Equal counts mean the quoted narratives,
    # with their commas and line breaks, were split into rows correctly.
    check_counts = []
    for path in files:
        with gzip.open(path, "rt", encoding="utf-8", newline="") as fh:
            python_rows = sum(1 for _ in csv.reader(fh)) - 1
        year = int(re.search(r"_d(\d{4})_c", path.name).group(1))
        (duck_rows,) = con.execute(
            "SELECT COUNT(*) FROM noaa_raw WHERE file_year = ?", [year]
        ).fetchall()[0]
        check_counts.append(
            (year, path.name, duck_rows, python_rows, duck_rows == python_rows)
        )

    con.execute(
        """
        CREATE TABLE noaa AS
        WITH typed AS (
            SELECT
                file_year AS year,
                EVENT_ID AS event_id,
                EPISODE_ID AS episode_id,
                STATE AS state_name,
                STATE_FIPS AS state_fips_raw,
                CASE STATE_FIPS WHEN '99' THEN '72' WHEN '96' THEN '78' ELSE LPAD(STATE_FIPS, 2, '0') END AS state_fips,
                CAST(STATE_FIPS AS INT) BETWEEN 80 AND 95 AS is_marine,
                CZ_TYPE AS cz_type,
                LPAD(CZ_FIPS, 3, '0') AS cz_fips,
                CZ_NAME AS cz_name,
                WFO AS wfo,
                EVENT_TYPE AS event_type,
                CZ_TIMEZONE AS cz_timezone,
                BEGIN_DATE_TIME AS begin_date_time,
                BEGIN_YEARMONTH AS begin_yearmonth,
                DAMAGE_PROPERTY AS damage_property,
                TRY_STRPTIME(BEGIN_YEARMONTH || LPAD(BEGIN_DAY, 2, '0') || LPAD(BEGIN_TIME, 4, '0'), '%Y%m%d%H%M') AS begin_local,
                TRY_STRPTIME(END_YEARMONTH || LPAD(END_DAY, 2, '0') || LPAD(END_TIME, 4, '0'), '%Y%m%d%H%M') AS end_local,
                CAST(regexp_extract(CZ_TIMEZONE, '(-?\\d+)$', 1) AS INT) AS utc_offset_hours
            FROM noaa_raw
        )
        -- NOAA times are local standard time with the offset written in CZ_TIMEZONE (CST-6).
        SELECT *, begin_local - INTERVAL 1 HOUR * utc_offset_hours AS begin_utc
        FROM typed
        """
    )
    out = ["## NOAA Storm Events details\n"]
    out.append("### Rows and parsing check\n")
    out.append(
        table(
            ["year", "file", "rows (DuckDB)", "rows (Python csv)", "equal"],
            check_counts,
        )
    )

    out.append("\n### Rows, events and date range by year\n")
    out.append(
        table(
            [
                "year",
                "rows",
                "distinct event_id",
                "distinct episodes",
                "first begin (local)",
                "last begin (local)",
                "unparsed begin",
                "ends next year",
            ],
            rows_of(
                con,
                """
                SELECT year, COUNT(*), COUNT(DISTINCT event_id), COUNT(DISTINCT episode_id),
                       STRFTIME(MIN(begin_local), '%Y-%m-%d %H:%M'), STRFTIME(MAX(begin_local), '%Y-%m-%d %H:%M'),
                       COUNT(*) - COUNT(begin_local), COUNT_IF(YEAR(end_local) > year)
                FROM noaa GROUP BY year ORDER BY year
                """,
            ),
        )
    )
    (mismatch,) = con.execute(
        "SELECT COUNT(*) FROM noaa WHERE SUBSTR(begin_date_time, 8, 2) <> SUBSTR(begin_yearmonth, 3, 2)"
    ).fetchall()[0]
    out.append(
        f"\n`BEGIN_DATE_TIME` is text like `13-FEB-22 04:00:00` with a two-digit year. The begin time above is built "
        f"from `BEGIN_YEARMONTH`, `BEGIN_DAY` and `BEGIN_TIME` instead. Rows where the two disagree on the year: {mismatch}.\n"
    )

    null_selects = ", ".join(f'COUNT(*) - COUNT("{c}")' for c in raw_columns)
    per_year = {
        r[0]: r[1:]
        for r in rows_of(
            con, f"SELECT file_year, {null_selects} FROM noaa_raw GROUP BY 1 ORDER BY 1"
        )
    }
    years = sorted(per_year)
    null_rows = [
        (c, *(per_year[y][i] for y in years))
        for i, c in enumerate(raw_columns)
        if any(per_year[y][i] for y in years)
    ]
    out.append(
        f"\n### Nulls by column ({len(raw_columns)} columns, only those with nulls)\n"
    )
    out.append(table(["column", *map(str, years)], null_rows))

    out.append("\n### Location coding\n")
    out.append(
        table(
            [
                "year",
                "CZ_TYPE C (county)",
                "CZ_TYPE Z (zone)",
                "of which marine zones",
                "other",
            ],
            rows_of(
                con,
                """
                SELECT year, COUNT_IF(cz_type = 'C'), COUNT_IF(cz_type = 'Z'),
                       COUNT_IF(cz_type = 'Z' AND is_marine), COUNT_IF(cz_type NOT IN ('C', 'Z'))
                FROM noaa GROUP BY year ORDER BY year
                """,
            ),
        )
    )
    out.append(
        "\nState codes that are not standard state FIPS (marine areas use 80 to 95, territories 96 to 99):\n"
    )
    out.append(
        table(
            ["STATE_FIPS", "STATE", "CZ_TYPE", "rows", "mapped to"],
            rows_of(
                con,
                """
                SELECT state_fips_raw, state_name, cz_type, COUNT(*),
                       CASE WHEN state_fips_raw IN ('99', '96') THEN state_fips ELSE '' END
                FROM noaa
                WHERE CAST(state_fips_raw AS INT) > 78
                GROUP BY ALL ORDER BY 1, 3
                """,
            ),
        )
    )

    out.append("\n### Time zones\n")
    out.append(
        table(
            ["CZ_TIMEZONE", "offset (hours)", "rows", "rows April to October", "WFOs"],
            rows_of(
                con,
                """
                SELECT cz_timezone, ANY_VALUE(utc_offset_hours), COUNT(*),
                       COUNT_IF(MONTH(begin_local) BETWEEN 4 AND 10),
                       STRING_AGG(DISTINCT wfo, ', ' ORDER BY wfo) FILTER (WHERE cz_timezone IN ('PDT-7', 'EDT-4', 'CDT-5'))
                FROM noaa GROUP BY 1 ORDER BY 3 DESC, 1
                """,
            ),
        )
    )
    checks = []
    for label, state_fips, yearmonth, event_type, cz_name, documented in TIME_CHECKS:
        found = rows_of(
            con,
            f"""
            SELECT STRFTIME(begin_local, '%Y-%m-%d %H:%M'), cz_timezone, STRFTIME(begin_utc, '%Y-%m-%d %H:%M')
            FROM noaa
            WHERE state_fips = '{state_fips}' AND begin_yearmonth = '{yearmonth}'
              AND event_type = '{event_type}' AND cz_name = '{cz_name}'
            ORDER BY begin_local LIMIT 1
            """,
        )
        checks.append((label, *(found[0] if found else ("", "", "")), documented))
    out.append("\nCheck against storms with documented times:\n")
    out.append(
        table(
            [
                "storm",
                "NOAA begin (local)",
                "CZ_TIMEZONE",
                "begin + offset = UTC",
                "documented (UTC)",
            ],
            checks,
        )
    )

    out.append("\n### Event types\n")
    by_type = rows_of(
        con,
        """
        SELECT event_type, COUNT_IF(year = 2022), COUNT_IF(year = 2023), COUNT_IF(year = 2024),
               COUNT_IF(cz_type = 'Z'), COUNT(*)
        FROM noaa GROUP BY 1 ORDER BY 6 DESC, 1
        """,
    )
    out.append(
        table(["event type", "2022", "2023", "2024", "zone coded", "total"], by_type)
    )

    out.append("\n### Damage values\n")
    out.append(
        table(
            ["DAMAGE_PROPERTY form", "rows"],
            rows_of(
                con,
                """
                SELECT CASE WHEN damage_property IS NULL THEN 'null'
                            WHEN regexp_matches(damage_property, '^[0-9.]+[KMB]$') THEN 'number + ' || RIGHT(damage_property, 1)
                            WHEN regexp_matches(damage_property, '^[0-9.]+$') THEN 'number only'
                            ELSE 'other' END, COUNT(*)
                FROM noaa GROUP BY 1 ORDER BY 2 DESC, 1
                """,
            ),
        )
    )
    return "\n".join(out)


def load_zones(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    nws = cfg["sources"]["nws_zones"]
    raw_dir = PROJECT_ROOT / nws["raw_dir"]
    versions = sorted(nws["versions"].items(), key=lambda item: item[1])
    register_text_frame(
        con,
        "zone_versions_text",
        ["version", "valid_from", "valid_to"],
        [
            (
                name,
                str(start),
                str(versions[i + 1][1]) if i + 1 < len(versions) else None,
            )
            for i, (name, start) in enumerate(versions)
        ],
    )
    con.execute(
        """
        CREATE TABLE zone_versions AS
        SELECT version, CAST(valid_from AS DATE) AS valid_from, CAST(valid_to AS DATE) AS valid_to
        FROM zone_versions_text
        """
    )
    names = "[" + ", ".join(f"'{c}'" for c in nws["columns"]) + "]"
    con.execute(
        f"""
        CREATE TABLE zones AS
        SELECT *, regexp_extract(filename, '(bp\\w+)\\.dbx', 1) AS version
        FROM read_csv({sql_path(raw_dir / "*" / "*.dbx")}, delim = '|', header = false, quote = '',
                      names = {names}, all_varchar = true, filename = true)
        """
    )
    con.execute(
        """
        CREATE TABLE zone_counties AS
        SELECT DISTINCT version, state_zone, fips
        FROM zones
        """
    )


def profile_zones(con: duckdb.DuckDBPyConnection) -> str:
    out = ["## NWS zone-county correlation files\n"]
    out.append(
        table(
            [
                "version",
                "in force from",
                "until",
                "lines",
                "distinct zone-county pairs",
                "repeated lines",
                "zones",
                "counties",
                "states",
            ],
            rows_of(
                con,
                """
                SELECT z.version, STRFTIME(v.valid_from, '%Y-%m-%d'), COALESCE(STRFTIME(v.valid_to - 1, '%Y-%m-%d'), ''),
                       COUNT(*), COUNT(DISTINCT z.state_zone || z.fips),
                       COUNT(*) - COUNT(DISTINCT z.state_zone || z.fips),
                       COUNT(DISTINCT z.state_zone), COUNT(DISTINCT z.fips), COUNT(DISTINCT z.state)
                FROM zones AS z INNER JOIN zone_versions AS v ON v.version = z.version
                GROUP BY ALL ORDER BY 2
                """,
            ),
        )
    )
    out.append(
        "\nA line is one polygon, so a zone that covers a county in two pieces repeats the same pair.\n"
    )
    out.append("\n### Changes between versions\n")
    out.append(
        table(
            [
                "version",
                "zones added",
                "zones removed",
                "zones with a changed county list",
            ],
            rows_of(
                con,
                """
                WITH sets AS (
                    SELECT v.version, v.valid_from, c.state_zone, LIST(c.fips ORDER BY c.fips) AS counties
                    FROM zone_counties AS c INNER JOIN zone_versions AS v ON v.version = c.version
                    GROUP BY ALL
                ),
                ordered AS (
                    SELECT version, valid_from, LAG(version) OVER (ORDER BY valid_from) AS previous
                    FROM zone_versions
                )
                SELECT o.version,
                       (SELECT COUNT(*) FROM sets AS s WHERE s.version = o.version
                          AND s.state_zone NOT IN (SELECT state_zone FROM sets WHERE version = o.previous)),
                       (SELECT COUNT(*) FROM sets AS s WHERE s.version = o.previous
                          AND s.state_zone NOT IN (SELECT state_zone FROM sets WHERE version = o.version)),
                       (SELECT COUNT(*) FROM sets AS s INNER JOIN sets AS p
                          ON p.state_zone = s.state_zone AND p.version = o.previous
                          WHERE s.version = o.version AND s.counties <> p.counties)
                FROM ordered AS o
                WHERE o.previous IS NOT NULL
                ORDER BY o.valid_from
                """,
            ),
        )
    )
    out.append("\n### Time zone codes (latest study version)\n")
    out.append(
        table(
            ["TIME_ZONE", "lines", "states"],
            rows_of(
                con,
                """
                SELECT time_zone, COUNT(*), STRING_AGG(DISTINCT state, ', ' ORDER BY state)
                FROM zones WHERE version = (SELECT MAX_BY(version, valid_from) FROM zone_versions)
                GROUP BY 1 ORDER BY 2 DESC, 1
                """,
            ),
        )
    )
    out.append("\n### Counties per zone and zones per county (latest study version)\n")
    out.append(
        table(
            ["measure", "min", "median", "max"],
            rows_of(
                con,
                """
                WITH latest AS (
                    SELECT * FROM zone_counties WHERE version = (SELECT MAX_BY(version, valid_from) FROM zone_versions)
                ),
                per_zone AS (SELECT state_zone, COUNT(*) AS n FROM latest GROUP BY 1),
                per_county AS (SELECT fips, COUNT(*) AS n FROM latest GROUP BY 1)
                SELECT 'counties per zone', MIN(n), MEDIAN(n), MAX(n) FROM per_zone
                UNION ALL
                SELECT 'zones per county', MIN(n), MEDIAN(n), MAX(n) FROM per_county
                """,
            ),
        )
    )
    out.append("\n### County codes against EAGLE-I\n")
    out.append(
        table(
            [
                "version",
                "EAGLE-I counties found",
                "EAGLE-I counties missing",
                "zone-file counties not in EAGLE-I",
                "Connecticut codes in the zone file",
            ],
            rows_of(
                con,
                """
                SELECT v.version,
                       (SELECT COUNT(*) FROM eaglei_counties AS e WHERE e.fips_code IN (SELECT fips FROM zone_counties AS c WHERE c.version = v.version)),
                       (SELECT COUNT(*) FROM eaglei_counties AS e WHERE e.fips_code NOT IN (SELECT fips FROM zone_counties AS c WHERE c.version = v.version)),
                       (SELECT COUNT(DISTINCT fips) FROM zone_counties AS c WHERE c.version = v.version AND c.fips NOT IN (SELECT fips_code FROM eaglei_counties)),
                       (SELECT STRING_AGG(DISTINCT fips, ' ' ORDER BY fips) FROM zone_counties AS c WHERE c.version = v.version AND c.fips LIKE '09%')
                FROM zone_versions AS v ORDER BY v.valid_from
                """,
            ),
        )
    )
    out.append("\nEAGLE-I counties missing from the latest study version:\n")
    out.append(
        table(
            ["fips", "county", "state"],
            rows_of(
                con,
                """
                SELECT fips_code, county, state FROM eaglei_counties
                WHERE fips_code NOT IN (
                    SELECT fips FROM zone_counties WHERE version = (SELECT MAX_BY(version, valid_from) FROM zone_versions)
                )
                ORDER BY 1
                """,
            ),
        )
    )
    return "\n".join(out)


def profile_noaa_joins(con: duckdb.DuckDBPyConnection) -> tuple[str, list[tuple]]:
    con.execute(
        """
        CREATE TABLE noaa_keys AS
        SELECT n.*, r.state_abbr,
               n.state_fips || n.cz_fips AS county_fips,
               r.state_abbr || n.cz_fips AS state_zone,
               (SELECT version FROM zone_versions AS v
                WHERE CAST(n.begin_local AS DATE) >= v.valid_from
                  AND (v.valid_to IS NULL OR CAST(n.begin_local AS DATE) < v.valid_to)) AS valid_version
        FROM noaa AS n
        LEFT JOIN regions AS r ON r.state_fips = n.state_fips
        """
    )
    out = ["## NOAA joins to EAGLE-I counties\n"]
    out.append("### County-coded events (CZ_TYPE C)\n")
    county_rows = rows_of(
        con,
        """
        SELECT year, COUNT(*),
               COUNT_IF(state_abbr IS NULL),
               COUNT_IF(county_fips IN (SELECT fips_code FROM eaglei_counties)),
               COUNT_IF(state_abbr IS NOT NULL AND county_fips NOT IN (SELECT fips_code FROM eaglei_counties))
        FROM noaa_keys WHERE cz_type = 'C' GROUP BY year ORDER BY year
        """,
    )
    out.append(
        table(
            [
                "year",
                "events",
                "outside EAGLE-I states (Guam, Samoa)",
                "county in EAGLE-I",
                "county not in EAGLE-I",
                "match rate % (in-area)",
            ],
            [(*r, pct(r[3], r[1] - r[2])) for r in county_rows],
        )
    )
    out.append(
        "\nWhy county codes in EAGLE-I states miss. A code found in a zone file is a real county:\n"
    )
    out.append(
        table(
            [
                "year",
                "events that miss",
                "Puerto Rico municipio (EAGLE-I has LUMA regions)",
                "real county EAGLE-I does not cover",
                "code in no zone file",
                "distinct counties",
            ],
            rows_of(
                con,
                """
                SELECT year, COUNT(*),
                       COUNT_IF(state_fips = '72'),
                       COUNT_IF(state_fips <> '72' AND county_fips IN (SELECT fips FROM zone_counties)),
                       COUNT_IF(state_fips <> '72' AND county_fips NOT IN (SELECT fips FROM zone_counties)),
                       COUNT(DISTINCT county_fips)
                FROM noaa_keys
                WHERE cz_type = 'C' AND state_abbr IS NOT NULL
                  AND county_fips NOT IN (SELECT fips_code FROM eaglei_counties)
                GROUP BY year ORDER BY year
                """,
            ),
        )
    )
    out.append("\nMost frequent county codes that miss:\n")
    out.append(
        table(
            ["county_fips", "state", "CZ_NAME", "events"],
            rows_of(
                con,
                """
                SELECT county_fips, state_abbr, MIN(cz_name), COUNT(*)
                FROM noaa_keys
                WHERE cz_type = 'C' AND state_abbr IS NOT NULL
                  AND county_fips NOT IN (SELECT fips_code FROM eaglei_counties)
                GROUP BY 1, 2 ORDER BY 4 DESC, 1 LIMIT 15
                """,
            ),
        )
    )

    out.append("\n### Zone-coded events (CZ_TYPE Z, land zones only)\n")
    con.execute(
        """
        CREATE TABLE zone_events AS
        SELECT k.*,
               EXISTS (SELECT 1 FROM zone_counties AS c WHERE c.version = k.valid_version AND c.state_zone = k.state_zone) AS in_valid,
               EXISTS (SELECT 1 FROM zone_counties AS c WHERE c.version = (SELECT MAX_BY(version, valid_from) FROM zone_versions) AND c.state_zone = k.state_zone) AS in_latest,
               EXISTS (SELECT 1 FROM zone_counties AS c WHERE c.state_zone = k.state_zone) AS in_any,
               EXISTS (SELECT 1 FROM zone_counties AS c INNER JOIN eaglei_counties AS e ON e.fips_code = c.fips
                       WHERE c.version = k.valid_version AND c.state_zone = k.state_zone) AS reaches_eaglei
        FROM noaa_keys AS k
        WHERE k.cz_type = 'Z' AND NOT k.is_marine AND k.state_abbr IS NOT NULL
        """
    )
    zone_rows = rows_of(
        con,
        """
        SELECT year, COUNT(*), COUNT_IF(in_valid), COUNT_IF(in_latest), COUNT_IF(in_any),
               COUNT_IF(in_valid AND NOT in_latest), COUNT_IF(in_latest AND NOT in_valid), COUNT_IF(reaches_eaglei)
        FROM zone_events GROUP BY year ORDER BY year
        """,
    )
    out.append(
        table(
            [
                "year",
                "land zone events",
                "zone in version valid on the date",
                "zone in latest study version",
                "zone in any version",
                "found only by the dated version",
                "found only by the latest",
                "reaches an EAGLE-I county",
                "dated match %",
                "latest match %",
                "any version match %",
                "reach %",
            ],
            [
                (*r, pct(r[2], r[1]), pct(r[3], r[1]), pct(r[4], r[1]), pct(r[7], r[1]))
                for r in zone_rows
            ],
        )
    )
    out.append("\nWhy zone events do not reach an EAGLE-I county:\n")
    out.append(
        table(
            [
                "year",
                "events that miss",
                "zone not in the dated version",
                "zone in Puerto Rico (municipios)",
                "zone counties not covered by EAGLE-I",
            ],
            rows_of(
                con,
                """
                SELECT year, COUNT_IF(NOT reaches_eaglei), COUNT_IF(NOT in_valid),
                       COUNT_IF(in_valid AND NOT reaches_eaglei AND state_abbr = 'PR'),
                       COUNT_IF(in_valid AND NOT reaches_eaglei AND state_abbr <> 'PR')
                FROM zone_events GROUP BY year ORDER BY year
                """,
            ),
        )
    )
    (outside,) = con.execute(
        "SELECT COUNT(*) FROM noaa_keys WHERE cz_type = 'Z' AND NOT is_marine AND state_abbr IS NULL"
    ).fetchall()[0]
    out.append(
        f"\nZone events in Guam and American Samoa (outside EAGLE-I): {outside}. Marine zone events are left out of the table.\n"
    )
    out.append("\nZones not found in the version valid on the event date:\n")
    out.append(
        table(
            ["state_zone", "CZ_NAME", "events", "first", "last", "in another version"],
            rows_of(
                con,
                """
                SELECT k.state_zone, MIN(k.cz_name), COUNT(*),
                       STRFTIME(MIN(k.begin_local), '%Y-%m-%d'), STRFTIME(MAX(k.begin_local), '%Y-%m-%d'),
                       COALESCE((SELECT STRING_AGG(DISTINCT version, ' ' ORDER BY version) FROM zone_counties AS c WHERE c.state_zone = k.state_zone), '')
                FROM noaa_keys AS k
                WHERE k.cz_type = 'Z' AND NOT k.is_marine AND k.state_abbr IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM zone_counties AS c WHERE c.version = k.valid_version AND c.state_zone = k.state_zone)
                GROUP BY k.state_zone ORDER BY 3 DESC, 1 LIMIT 15
                """,
            ),
        )
    )
    pairs = rows_of(
        con,
        """
        SELECT COUNT(*), COUNT(DISTINCT k.event_id), COUNT_IF(e.fips_code IS NOT NULL)
        FROM noaa_keys AS k
        INNER JOIN zone_counties AS c ON c.version = k.valid_version AND c.state_zone = k.state_zone
        LEFT JOIN eaglei_counties AS e ON e.fips_code = c.fips
        WHERE k.cz_type = 'Z' AND NOT k.is_marine
        """,
    )[0]
    out.append(
        f"\nMapped through the dated version, {pairs[1]:,} zone events become {pairs[0]:,} event-county pairs "
        f"({pairs[0] / pairs[1]:.2f} counties per event). {pairs[2]:,} of those pairs land on an EAGLE-I county.\n"
    )
    (reached, total) = con.execute(
        """
        WITH hit AS (
            SELECT county_fips AS fips FROM noaa_keys WHERE cz_type = 'C'
            UNION
            SELECT c.fips FROM noaa_keys AS k
            INNER JOIN zone_counties AS c ON c.version = k.valid_version AND c.state_zone = k.state_zone
            WHERE k.cz_type = 'Z'
        )
        SELECT (SELECT COUNT(*) FROM eaglei_counties WHERE fips_code IN (SELECT fips FROM hit)), (SELECT COUNT(*) FROM eaglei_counties)
        """
    ).fetchall()[0]
    out.append(
        f"\n{reached:,} of {total:,} EAGLE-I counties have at least one storm event in 2022-2024, by county code or through a zone.\n"
    )

    summary = []
    for r in county_rows:
        summary.append(
            (
                "NOAA county events",
                r[0],
                "state + county FIPS",
                r[1] - r[2],
                r[3],
                pct(r[3], r[1] - r[2]),
            )
        )
    for r in zone_rows:
        summary.append(
            (
                "NOAA land zone events",
                r[0],
                "zone, dated version",
                r[1],
                r[7],
                pct(r[7], r[1]),
            )
        )
    return "\n".join(out), summary


def read_eia_sheet(path: Path, sheet: str) -> tuple[list[str], list[tuple], int, int]:
    """Columns, data rows, header row count and footer row count of one EIA-861 sheet.

    Grouping rows above the 'Data Year' row are carried right across merged cells and joined
    into each column name, because the SAIDI and SAIFI names repeat under every group.
    """
    book = load_workbook(path, read_only=True, data_only=True)
    rows = list(book[sheet].iter_rows(values_only=True))
    book.close()
    header_at = next(i for i, row in enumerate(rows) if row and row[0] == "Data Year")
    width = len(rows[header_at])
    groups = []
    for row in rows[:header_at]:
        filled, current = [], ""
        for i in range(width):
            value = row[i] if i < len(row) else None
            if value not in (None, ""):
                current = str(value).strip()
            filled.append(current)
        groups.append(filled)
    columns, seen = [], set()
    for i, name in enumerate(rows[header_at]):
        parts = [
            g[i]
            for g in groups
            if g[i] and g[i] not in ("Utility Characteristics", "Characteristics", ".")
        ]
        label = " / ".join([*parts, str(name).replace("\n", " ").strip()])
        while label in seen:
            label += " (again)"
        seen.add(label)
        columns.append(label)
    data = [row for row in rows[header_at + 1 :] if isinstance(row[0], (int, float))]
    footer = len(rows) - header_at - 1 - len(data)
    return columns, data, header_at + 1, footer


def profile_eia(con: duckdb.DuckDBPyConnection, cfg: dict) -> tuple[str, list[tuple]]:
    eia = cfg["sources"]["eia861"]
    raw_dir = PROJECT_ROOT / eia["raw_dir"]
    inventory, value_forms, summary = [], [], []
    rel_frames, sales_frames, territory_frames = [], [], []
    for year in eia["years"]:
        for member in eia["members"]:
            path = raw_dir / str(year) / member.format(year=year)
            book = load_workbook(path, read_only=True)
            sheets = book.sheetnames
            book.close()
            for sheet in sheets:
                if sheet in ("Decoupled", "State Totals"):
                    inventory.append(
                        (year, path.name, sheet, "", "", "", "not profiled")
                    )
                    continue
                columns, data, header_rows, footer = read_eia_sheet(path, sheet)
                inventory.append(
                    (
                        year,
                        path.name,
                        sheet,
                        header_rows,
                        len(data),
                        footer,
                        len(columns),
                    )
                )
                frame = (columns, data)
                if member.startswith("Reliability"):
                    rel_frames.append(frame)
                elif member.startswith("Sales"):
                    sales_frames.append(frame)
                else:
                    territory_frames.append(frame)

    out = ["## EIA Form 861\n"]
    out.append("### Workbooks and sheets\n")
    out.append(
        table(
            [
                "year",
                "workbook",
                "sheet",
                "header rows",
                "data rows",
                "footer rows",
                "columns",
            ],
            inventory,
        )
    )

    def load(name: str, frames: list) -> list[str]:
        columns = frames[0][0]
        for cols, _ in frames:
            if cols != columns:
                raise ValueError(
                    f"{name}: column layout differs between sheets or years"
                )
        register_text_frame(
            con, name, columns, [row for _, data in frames for row in data]
        )
        return columns

    rel_cols = load("eia_reliability", rel_frames)
    sales_cols = load("eia_sales", sales_frames)
    load("eia_territory", territory_frames)

    metric_cols = [
        c for c in rel_cols if c.startswith(("IEEE Standard", "Other Standard"))
    ]
    selects = ", ".join(
        f"""COUNT_IF(TRY_CAST("{c}" AS DOUBLE) IS NOT NULL), COUNT_IF("{c}" = '.'), COUNT_IF("{c}" IS NULL),
            COUNT_IF("{c}" IS NOT NULL AND "{c}" <> '.' AND TRY_CAST("{c}" AS DOUBLE) IS NULL)"""
        for c in metric_cols
    )
    counts = rows_of(
        con,
        f'SELECT "Data Year", COUNT(*), {selects} FROM eia_reliability GROUP BY 1 ORDER BY 1',
    )
    for c_index, column in enumerate(metric_cols):
        for row in counts:
            base = 2 + 4 * c_index
            value_forms.append((column, row[0], row[1], *row[base : base + 4]))
    out.append("\n### Reliability values (states and territories)\n")
    out.append(
        table(
            ["year", "rows", "utilities", "states", "repeated utility + state"],
            rows_of(
                con,
                """
                SELECT "Data Year", COUNT(*), COUNT(DISTINCT "Utility Number"), COUNT(DISTINCT "State"),
                       COUNT(*) - COUNT(DISTINCT "Utility Number" || '-' || "State")
                FROM eia_reliability GROUP BY 1 ORDER BY 1
                """,
            ),
        )
    )
    out.append('\nEach metric column, by year. "." is EIA\'s missing value.\n')
    out.append(
        table(
            ["column", "year", "rows", "numeric", '"."', "blank", "other text"],
            value_forms,
        )
    )
    out.append("\nOther text values in the metric columns:\n")
    other_text = " UNION ALL ".join(
        f"""SELECT '{c}' AS col, "{c}" AS v FROM eia_reliability
            WHERE "{c}" IS NOT NULL AND "{c}" <> '.' AND TRY_CAST("{c}" AS DOUBLE) IS NULL"""
        for c in metric_cols
    )
    out.append(
        table(
            ["column", "value", "rows"],
            rows_of(
                con,
                f"SELECT col, v, COUNT(*) FROM ({other_text}) GROUP BY ALL ORDER BY 3 DESC, 1, 2 LIMIT 15",
            ),
        )
    )

    total_cust = next(
        c for c in sales_cols if c.startswith("TOTAL") and c.endswith("Count")
    )
    out.append("\n### Retail sales and customers\n")
    out.append(
        table(
            [
                "year",
                "rows",
                "utilities",
                "Part A",
                "Part B",
                "Part C",
                "Part D",
                '"." in total customers',
                "customers (Parts A, B, D)",
            ],
            rows_of(
                con,
                f"""
                SELECT "Data Year", COUNT(*), COUNT(DISTINCT "Utility Number"),
                       COUNT_IF("Part" = 'A'), COUNT_IF("Part" = 'B'), COUNT_IF("Part" = 'C'), COUNT_IF("Part" = 'D'),
                       COUNT_IF("{total_cust}" = '.'),
                       SUM(TRY_CAST("{total_cust}" AS BIGINT)) FILTER (WHERE "Part" IN ('A', 'B', 'D') AND COALESCE("Ownership", '') <> 'Behind the Meter')
                FROM eia_sales GROUP BY 1 ORDER BY 1
                """,
            ),
        )
    )
    out.append(
        f"\nCustomers come from `{total_cust}`. The sheet footnote says to add Parts A, B and D for customers and to leave out 'Behind the Meter' owners. EIA's Adjustment rows (utility 99999) have a blank owner and stay in, because they stand for small utilities on the short form.\n"
    )

    out.append("\n### Joins\n")
    joins = rows_of(
        con,
        f"""
        WITH rel AS (
            SELECT DISTINCT "Data Year" AS yr, "Utility Number" AS utility, "State" AS st,
                   TRY_CAST("IEEE Standard / Without Major Event Days / SAIDI (minutes per year)" AS DOUBLE) IS NOT NULL AS has_saidi
            FROM eia_reliability
        ),
        sales AS (
            SELECT "Data Year" AS yr, "Utility Number" AS utility, "State" AS st,
                   SUM(TRY_CAST("{total_cust}" AS BIGINT)) AS customers
            FROM eia_sales
            WHERE "Part" IN ('A', 'B', 'D') AND COALESCE("Ownership", '') <> 'Behind the Meter'
            GROUP BY ALL
        )
        SELECT r.yr, COUNT(*), COUNT(s.utility), COUNT_IF(r.has_saidi),
               (SELECT SUM(customers) FROM sales WHERE yr = r.yr),
               SUM(s.customers) FILTER (WHERE r.has_saidi)
        FROM rel AS r
        LEFT JOIN sales AS s ON s.yr = r.yr AND s.utility = r.utility AND s.st = r.st
        GROUP BY r.yr ORDER BY r.yr
        """,
    )
    out.append(
        table(
            [
                "year",
                "reliability utility-states",
                "found in sales",
                "with IEEE SAIDI without MED",
                "sales customers",
                "customers of SAIDI reporters",
                "match %",
                "customer coverage %",
            ],
            [(*r, pct(r[2], r[1]), pct(r[5] or 0, r[4])) for r in joins],
        )
    )
    unmatched_states = rows_of(
        con,
        """
        SELECT DISTINCT "State" FROM (
            SELECT "State" FROM eia_reliability UNION ALL SELECT "State" FROM eia_sales UNION ALL SELECT "State" FROM eia_territory
        ) WHERE "State" NOT IN (SELECT state_abbr FROM regions) ORDER BY 1
        """,
    )
    out.append(
        f"\nState codes not in `state_regions.csv`: {', '.join(r[0] for r in unmatched_states) or 'none'}.\n"
    )
    con.execute(
        f"""
        CREATE TABLE state_customers AS
        WITH eia AS (
            SELECT "State" AS state_abbr, SUM(TRY_CAST("{total_cust}" AS BIGINT)) AS customers
            FROM eia_sales
            WHERE "Data Year" = '2024' AND "Part" IN ('A', 'B', 'D') AND COALESCE("Ownership", '') <> 'Behind the Meter'
            GROUP BY 1
        )
        SELECT e.state_abbr, e.customers AS eia, g.customers AS eaglei_2024, m.customers AS mcc,
               g.customers / e.customers AS eaglei_ratio, m.customers / e.customers AS mcc_ratio
        FROM eia AS e
        INNER JOIN eaglei_2024_customers AS g ON g.state_abbr = e.state_abbr
        LEFT JOIN mcc_by_state AS m ON m.state_abbr = e.state_abbr
        """
    )
    state_cmp = rows_of(
        con,
        """
        SELECT COUNT(*), COUNT_IF(eaglei_ratio BETWEEN 0.9 AND 1.1), COUNT_IF(eaglei_ratio < 0.9), COUNT_IF(eaglei_ratio > 1.1),
               SUM(eaglei_2024) / SUM(eia), COUNT_IF(mcc_ratio BETWEEN 0.9 AND 1.1), SUM(mcc) / SUM(eia)
        FROM state_customers
        """,
    )[0]
    out.append(
        "\nCustomer counts by state for 2024, joined on the state code. EAGLE-I is the sum of its 2024 `total_customers` "
        f"and MCC the sum of `MCC.csv`, both over the counties each file lists. {state_cmp[0]} states compared. "
        f"EAGLE-I is within 10% of EIA in {state_cmp[1]} states, more than 10% lower in {state_cmp[2]} and more than 10% "
        f"higher in {state_cmp[3]}. Nationally it holds {state_cmp[4]:.3f} times the EIA count. MCC is within 10% in "
        f"{state_cmp[5]} states and holds {state_cmp[6]:.3f} times the EIA count.\n"
    )
    out.append("\nStates where EAGLE-I differs from EIA by more than 10%:\n")
    out.append(
        table(
            [
                "state",
                "EIA customers 2024",
                "EAGLE-I total_customers 2024",
                "EAGLE-I / EIA",
                "MCC",
                "MCC / EIA",
            ],
            rows_of(
                con,
                """
                SELECT state_abbr, eia, eaglei_2024, ROUND(eaglei_ratio, 3), mcc, ROUND(mcc_ratio, 3)
                FROM state_customers
                WHERE eaglei_ratio NOT BETWEEN 0.9 AND 1.1
                ORDER BY eaglei_ratio, state_abbr
                """,
            ),
        )
    )
    out.append(
        "\nCounty level, in the states where EAGLE-I is more than 1.5 times EIA:\n"
    )
    out.append(
        table(
            [
                "state",
                "counties with both values",
                "EAGLE-I more than 1.5x MCC",
                "median EAGLE-I / MCC",
                "largest county",
                "its EAGLE-I",
                "its MCC",
            ],
            rows_of(
                con,
                """
                WITH pairs AS (
                    SELECT r.state_abbr, e.fips_code, e.customers AS eaglei, m.customers AS mcc,
                           e.customers / m.customers AS ratio
                    FROM eaglei_2024_counties AS e
                    INNER JOIN mcc_counties AS m ON m.fips_code = e.fips_code
                    INNER JOIN regions AS r ON r.state_fips = SUBSTR(e.fips_code, 1, 2)
                    WHERE r.state_abbr IN (SELECT state_abbr FROM state_customers WHERE eaglei_ratio > 1.5)
                )
                SELECT state_abbr, COUNT(*), COUNT_IF(ratio > 1.5), ROUND(MEDIAN(ratio), 2),
                       ARG_MAX(fips_code, eaglei), MAX(eaglei), ARG_MAX(mcc, eaglei)
                FROM pairs GROUP BY 1 ORDER BY 1
                """,
            ),
        )
    )
    (above, both) = con.execute(
        """
        SELECT COUNT_IF(e.customers > 1.5 * m.customers), COUNT(*)
        FROM eaglei_2024_counties AS e INNER JOIN mcc_counties AS m ON m.fips_code = e.fips_code
        """
    ).fetchall()[0]
    out.append(
        f"\nNationally, {above:,} of {both:,} counties with both values have an EAGLE-I 2024 count above 1.5 times MCC.\n"
    )

    register_text_frame(
        con,
        "territory_keys",
        ["year", "utility", "state_abbr", "county", "county_key"],
        [
            (r[0], r[1], r[2], r[3], county_key(r[3]) if r[3] else None)
            for r in rows_of(
                con,
                'SELECT "Data Year", "Utility Number", "State", "County" FROM eia_territory',
            )
        ],
    )
    out.append(
        "\n### Service territory counties against EAGLE-I (by name, measurement only)\n"
    )
    territory = rows_of(
        con,
        """
        WITH lookup AS (
            SELECT r.state_abbr, e.county_key, COUNT(*) AS n
            FROM eaglei_counties AS e INNER JOIN regions AS r ON r.state = e.state
            GROUP BY ALL
        ),
        pairs AS (
            SELECT DISTINCT year, state_abbr, county_key FROM territory_keys WHERE county_key IS NOT NULL
        )
        SELECT p.year, COUNT(*), COUNT_IF(l.n = 1), COUNT_IF(l.n > 1), COUNT_IF(l.n IS NULL)
        FROM pairs AS p LEFT JOIN lookup AS l ON l.state_abbr = p.state_abbr AND l.county_key = p.county_key
        GROUP BY p.year ORDER BY p.year
        """,
    )
    out.append(
        table(
            [
                "year",
                "distinct state + county names",
                "match one EAGLE-I county",
                "match two or more",
                "no match",
                "match %",
            ],
            [(*r, pct(r[2], r[1])) for r in territory],
        )
    )
    out.append("\nMost common names with no match:\n")
    out.append(
        table(
            ["state", "county", "utility rows"],
            rows_of(
                con,
                """
                SELECT t.state_abbr, MIN(t.county), COUNT(*)
                FROM territory_keys AS t
                WHERE t.year = '2024' AND NOT EXISTS (
                    SELECT 1 FROM eaglei_counties AS e INNER JOIN regions AS r ON r.state = e.state
                    WHERE r.state_abbr = t.state_abbr AND e.county_key = t.county_key
                )
                GROUP BY t.state_abbr, t.county_key ORDER BY 3 DESC, 1, 2 LIMIT 15
                """,
            ),
        )
    )
    for r in joins:
        summary.append(
            (
                "EIA reliability to sales",
                int(r[0]),
                "utility number + state",
                r[1],
                r[2],
                pct(r[2], r[1]),
            )
        )
    for r in territory:
        summary.append(
            (
                "EIA service territory counties",
                int(r[0]),
                "state + county name",
                r[1],
                r[2],
                pct(r[2], r[1]),
            )
        )
    return "\n".join(out), summary


def date_form(value: object) -> str:
    if isinstance(value, float):
        return "Excel serial number"
    text = str(value or "").strip()
    if not text:
        return "blank"
    if text.lower() == "unknown":
        return "Unknown"
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", text):
        return "text mm/dd/yyyy"
    return "other text"


def time_form(value: object) -> str:
    if isinstance(value, float):
        return "fraction of a day"
    text = str(value or "").strip()
    if not text:
        return "blank"
    if text.lower() == "unknown":
        return "Unknown"
    if re.fullmatch(r"\d{1,2}:\d{2} [AP]M", text):
        return "text hh:mm AM/PM"
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        return "text hh:mm"
    return "other text"


def parse_area(
    text: str, states: dict[str, str]
) -> tuple[list[tuple[str, str | None]], bool]:
    """Split an OE-417 area into (state, county key) pairs. The county is None for a whole state.

    2022 and 2023 write 'State: County, County;' and 2024 writes 'County, State; County, State'.
    The second value is False when some part names no known state, such as a utility name.
    """
    pairs, all_known = [], True
    for segment in text.split(";"):
        if not segment.strip():
            continue
        if ":" in segment:
            *names, county_part = segment.split(":")
            counties = [c for c in county_part.split(",") if c.strip()]
        else:
            pieces = [p for p in segment.split(",") if p.strip()]
            names, counties = pieces[-1:], pieces[:-1]
        # Some areas list states with commas ("Montana: Idaho, Washington").
        names += [c for c in counties if name_key(c) in states]
        counties = [c for c in counties if name_key(c) not in states]
        names = [n for n in names if n.strip()]
        known = [states[name_key(n)] for n in names if name_key(n) in states]
        all_known = all_known and len(known) == len(names)
        if counties and known:
            pairs += [(known[-1], county_key(c)) for c in counties]
        else:
            pairs += [(state, None) for state in known]
    return pairs, all_known


def profile_oe417(con: duckdb.DuckDBPyConnection, cfg: dict) -> tuple[str, list[tuple]]:
    oe = cfg["sources"]["oe417"]
    raw_dir = PROJECT_ROOT / oe["raw_dir"]
    states = {}
    for state, abbr in rows_of(con, "SELECT state, state_abbr FROM regions"):
        states[name_key(state)] = state
        states[name_key(abbr)] = state
    layout, events, areas = [], [], []
    for year in oe["years"]:
        ext = "xlsx" if year >= oe["xlsx_from_year"] else "xls"
        path = raw_dir / str(year) / f"{year}_Annual_Summary.{ext}"
        rows = read_summary_rows(path, ext)
        header_at = next(i for i, row in enumerate(rows) if "Area Affected" in row)
        names = [OE417_COLUMNS.get(str(c).strip(), str(c)) for c in rows[header_at]]
        data = [
            row
            for row in rows[header_at + 1 :]
            if str(row[0] or "").strip().lower() in MONTHS
        ]
        footer = len(rows) - header_at - 1 - len(data)
        layout.append(
            (
                year,
                path.name,
                header_at,
                header_at + 1,
                len(data),
                footer,
                len(names),
                ", ".join(c for c in names if c not in OE417_COLUMNS.values())
                or "none",
            )
        )
        for i, row in enumerate(data):
            record = dict(zip(names, row, strict=False))
            pairs, all_known = parse_area(
                str(record.get("area_affected") or ""), states
            )
            events.append(
                (
                    year,
                    i,
                    date_form(record.get("date_began")),
                    time_form(record.get("time_began")),
                    date_form(record.get("date_restored")),
                    time_form(record.get("time_restored")),
                    *(
                        record.get(c)
                        for c in (
                            "date_began",
                            "date_restored",
                            "area_affected",
                            "nerc_region",
                            "alert_criteria",
                            "event_type",
                            "demand_loss_mw",
                            "customers_affected",
                        )
                    ),
                    len(pairs),
                    sum(1 for _, county in pairs if county),
                    all_known,
                )
            )
            areas += [(year, i, state, county) for state, county in pairs if county]

    register_text_frame(
        con,
        "oe417",
        [
            "year",
            "row_id",
            "date_form",
            "time_form",
            "restored_date_form",
            "restored_time_form",
            "date_began",
            "date_restored",
            "area_affected",
            "nerc_region",
            "alert_criteria",
            "event_type",
            "demand_loss_mw",
            "customers_affected",
            "area_pairs",
            "county_pairs",
            "all_parts_known",
        ],
        events,
    )
    register_text_frame(
        con, "oe417_counties", ["year", "row_id", "state", "county_key"], areas
    )

    out = ["## DOE-417 (OE-417) annual summaries\n"]
    out.append("### Layout\n")
    out.append(
        table(
            [
                "year",
                "file",
                "title rows",
                "header row",
                "data rows",
                "footer rows",
                "columns",
                "columns without a common name",
            ],
            layout,
        )
    )
    out.append(
        "\nColumns are renamed to one set of names here (`date_began`, `area_affected`, and so on). 2024 has no NERC Region column.\n"
    )
    out.append("\n### Date and time formats\n")
    out.append(
        table(
            ["year", "column", "form", "rows"],
            rows_of(
                con,
                """
                SELECT year, 'date began', date_form, COUNT(*) FROM oe417 GROUP BY ALL
                UNION ALL SELECT year, 'time began', time_form, COUNT(*) FROM oe417 GROUP BY ALL
                UNION ALL SELECT year, 'date restored', restored_date_form, COUNT(*) FROM oe417 GROUP BY ALL
                UNION ALL SELECT year, 'time restored', restored_time_form, COUNT(*) FROM oe417 GROUP BY ALL
                ORDER BY 1, 2, 4 DESC
                """,
            ),
        )
    )
    out.append("\nRestore dates that are not dates:\n")
    out.append(
        table(
            ["year", "date restored", "rows"],
            rows_of(
                con,
                """
                SELECT year, date_restored, COUNT(*) FROM oe417
                WHERE restored_date_form IN ('other text', 'Unknown')
                GROUP BY ALL ORDER BY 1, 3 DESC, 2
                """,
            ),
        )
    )
    out.append(
        "\nThe form asks the filer to tick a time zone next to each date and time (lines F and G of the "
        "DOE-417 instructions), but no summary year carries that column. A UTC time needs the zone of the affected area.\n"
    )
    out.append("\n### Unknown and blank values\n")
    out.append(
        table(
            [
                "year",
                "rows",
                "demand loss Unknown",
                "demand loss blank",
                "customers Unknown",
                "customers blank",
                "customers numeric",
                "customers affected (sum of numeric)",
            ],
            rows_of(
                con,
                """
                SELECT year, COUNT(*),
                       COUNT_IF(LOWER(demand_loss_mw) = 'unknown'), COUNT_IF(demand_loss_mw IS NULL),
                       COUNT_IF(LOWER(customers_affected) = 'unknown'), COUNT_IF(customers_affected IS NULL),
                       COUNT_IF(TRY_CAST(REPLACE(customers_affected, ',', '') AS DOUBLE) IS NOT NULL),
                       CAST(SUM(TRY_CAST(REPLACE(customers_affected, ',', '') AS DOUBLE)) AS BIGINT)
                FROM oe417 GROUP BY year ORDER BY year
                """,
            ),
        )
    )
    out.append("\n### Event types (most common raw values)\n")
    out.append(
        table(
            ["event type", "2022", "2023", "2024"],
            rows_of(
                con,
                """
                SELECT TRIM(event_type), COUNT_IF(year = '2022'), COUNT_IF(year = '2023'), COUNT_IF(year = '2024')
                FROM oe417 GROUP BY 1 ORDER BY COUNT(*) DESC, 1 LIMIT 20
                """,
            ),
        )
    )
    out.append("\n### Area affected\n")
    area_rows = rows_of(
        con,
        """
        SELECT year, COUNT(*),
               COUNT_IF(CAST(county_pairs AS INT) > 0),
               COUNT_IF(CAST(county_pairs AS INT) = 0 AND CAST(area_pairs AS INT) > 0),
               COUNT_IF(CAST(area_pairs AS INT) = 0),
               COUNT_IF(all_parts_known = 'False')
        FROM oe417 GROUP BY year ORDER BY year
        """,
    )
    out.append(
        table(
            [
                "year",
                "events",
                "name at least one county",
                "name states only",
                "name no known state",
                "contain a part that is not a state",
            ],
            area_rows,
        )
    )
    out.append("\nAreas that name no known state:\n")
    out.append(
        table(
            ["area affected", "events"],
            rows_of(
                con,
                "SELECT area_affected, COUNT(*) FROM oe417 WHERE CAST(area_pairs AS INT) = 0 GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 12",
            ),
        )
    )
    county_match = rows_of(
        con,
        """
        WITH lookup AS (SELECT state, county_key, COUNT(*) AS n FROM eaglei_counties GROUP BY ALL)
        SELECT c.year, COUNT(*), COUNT_IF(l.n = 1), COUNT_IF(l.n > 1), COUNT_IF(l.n IS NULL)
        FROM oe417_counties AS c LEFT JOIN lookup AS l ON l.state = c.state AND l.county_key = c.county_key
        GROUP BY c.year ORDER BY c.year
        """,
    )
    out.append(
        "\nCounty names against EAGLE-I (by state and name, measurement only):\n"
    )
    out.append(
        table(
            [
                "year",
                "county mentions",
                "match one EAGLE-I county",
                "match two or more",
                "no match",
                "match %",
            ],
            [(*r, pct(r[2], r[1])) for r in county_match],
        )
    )
    out.append("\nCounty mentions with no match:\n")
    out.append(
        table(
            ["state", "county key", "mentions"],
            rows_of(
                con,
                """
                SELECT c.state, c.county_key, COUNT(*)
                FROM oe417_counties AS c
                WHERE NOT EXISTS (SELECT 1 FROM eaglei_counties AS e WHERE e.state = c.state AND e.county_key = c.county_key)
                GROUP BY ALL ORDER BY 3 DESC, 1, 2 LIMIT 12
                """,
            ),
        )
    )
    summary = [
        (
            "OE-417 county mentions",
            int(r[0]),
            "state + county name",
            r[1],
            r[2],
            pct(r[2], r[1]),
        )
        for r in county_match
    ]
    summary += [
        (
            "OE-417 events with a county or state",
            int(r[0]),
            "state name",
            r[1],
            r[2] + r[3],
            pct(r[2] + r[3], r[1]),
        )
        for r in area_rows
    ]
    return "\n".join(out), summary


def main() -> int:
    cfg = load_config()
    started = time.perf_counter()
    con = connect(cfg)
    load_reference(con, cfg)
    print("profiling NOAA ...")
    noaa_text = profile_noaa(con, cfg)
    print("profiling NWS zones ...")
    load_zones(con, cfg)
    zones_text = profile_zones(con)
    joins_text, noaa_summary = profile_noaa_joins(con)
    print("profiling EIA-861 ...")
    eia_text, eia_summary = profile_eia(con, cfg)
    print("profiling OE-417 ...")
    oe_text, oe_summary = profile_oe417(con, cfg)

    db = cfg["duckdb"]
    header = (
        "## Profile tables\n\n"
        f"Last refreshed {datetime.now(UTC):%Y-%m-%d %H:%M} UTC by `uv run python scripts/profile_sources.py` "
        f"(DuckDB {duckdb.__version__}, memory_limit {db['memory_limit']}, threads {db['threads']}). "
        "Raw files are read as text and never modified. EAGLE-I counties are the "
        f"{con.execute('SELECT COUNT(*) FROM eaglei_counties').fetchall()[0][0]:,} FIPS codes in the 2022-2024 files.\n"
    )
    sections = [
        header,
        "## Files\n\n"
        + table(
            ["source", "file", "MB", "sha256 (first 12)", "server Last-Modified"],
            manifest_rows(cfg),
        ),
        "## Match rates\n\n"
        + table(
            ["join", "year", "key", "rows with a key", "matched", "match %"],
            noaa_summary + eia_summary + oe_summary,
        )
        + "\nNOAA county and zone rates count events whose location reaches an EAGLE-I county. "
        "Name-based rates are measurements, not pipeline joins.\n",
        noaa_text,
        joins_text,
        zones_text,
        eia_text,
        oe_text,
    ]
    doc_path = PROJECT_ROOT / cfg["sources"]["profile"]["output_doc"]
    write_doc(doc_path, "\n\n".join(sections))
    print(
        f"wrote {doc_path.relative_to(PROJECT_ROOT).as_posix()} in {time.perf_counter() - started:.0f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
