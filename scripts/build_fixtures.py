"""Cut the test fixture in tests/fixtures/ from the raw files in data/raw/ (D-090).

The sample keeps every reading of a few counties in a few time windows, so each case runs
through the real SQL with the readings around it. tests/fixtures/README.md describes each case.
The EIA-861 and OE-417 rows come from the Parquet copies, so run the convert step first.

Usage:
    uv run python scripts/build_fixtures.py
"""

from __future__ import annotations

import csv
import gzip
import sys
from pathlib import Path

import duckdb
from sql_params import PROJECT_ROOT, load_config
from test_silver_duckdb import YEAR_COLUMNS, sql_path

FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
HEARTBEAT = "20147"
# Window name: first and last raw run_start_time kept (UTC), and the counties kept in it.
# Phillips KS reports a few customers in every slot the feed collected and never reaches the
# event floor, so the sample does not turn the slots it lacks into nationwide feed gaps.
WINDOWS = {
    "new_year": ("2022-12-30 06:00:00", "2023-01-02 05:59:59", ["22095", HEARTBEAT]),
    "off_grid": ("2023-03-22 18:00:00", "2023-03-22 22:59:59", ["17031"]),
    "spike": ("2024-07-03 18:00:00", "2024-07-04 03:59:59", ["04003", HEARTBEAT]),
    "beryl": ("2024-07-07 12:00:00", "2024-07-19 23:59:59", ["48201", "48373", HEARTBEAT]),
    "milton": ("2024-10-09 06:00:00", "2024-10-20 05:59:59", ["12057", HEARTBEAT]),
}
NOAA_EVENTS = {
    2022: {"1071292"},
    2024: {"1209175", "1221579", "1221580", "1223911", "1223913"},
}
NWS_VERSION = ("2024", "bp10se24")
NWS_ZONES = {"FL151", "FL251"}
# Harris sets the main Texas time zone. One El Paso and one Escambia line keep the second zone
# of Texas and Florida, so OE-417 times there stay approximate as in the full data (D-064).
NWS_COUNTIES = {"48201"}
NWS_FIRST_LINE_COUNTIES = ["48141", "12033"]
# The other states the OE-417 sample names keep one line per time zone and a second line for
# their main zone, so each gets the same main zone and zone count as in the full file.
NWS_STATES = ["AL", "KY", "MS", "PR", "TN"]
OE417_SOURCE_ROWS = {
    2022: {"363"},
    2023: {"333"},
    2024: {"423", "425", "560", "561", "562", "563", "571"},
}
EIA_YEAR = 2024
EIA_STATE = "FL"


def eaglei_counties() -> set[str]:
    return {fips for _, _, counties in WINDOWS.values() for fips in counties}


def write_eaglei(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    raw = PROJECT_ROOT / cfg["eaglei"]["raw_dir"]
    windows = " OR ".join(
        f"(LPAD(fips_code, 5, '0') IN ({', '.join(repr(f) for f in counties)}) "
        f"AND run_start_time BETWEEN '{first}' AND '{last}')"
        for first, last, counties in WINDOWS.values()
    )
    for year, columns in YEAR_COLUMNS.items():
        name = cfg["eaglei"]["outage_file_pattern"].format(year=year)
        target = FIXTURES / "eaglei" / str(year) / name
        target.parent.mkdir(parents=True, exist_ok=True)
        con.execute(
            f"""
            COPY (
                SELECT {", ".join(columns)}
                FROM read_csv({sql_path(raw / str(year) / name)}, header = true, all_varchar = true)
                WHERE {windows}
                ORDER BY run_start_time, fips_code, {columns[3]}
            ) TO {sql_path(target)} (HEADER, DELIMITER ',')
            """
        )


def write_mcc(cfg: dict) -> None:
    """MCC rows of the sample counties, as published, with the BOM and the Grand Total row."""
    source = PROJECT_ROOT / cfg["eaglei"]["raw_dir"] / "metadata" / "MCC.csv"
    header, *rows = source.read_text(encoding="utf-8").splitlines()
    wanted = eaglei_counties()
    kept = [
        row for row in rows if row.split(",")[0].zfill(5) in wanted or row.startswith("Grand Total")
    ]
    target = FIXTURES / "eaglei" / "metadata" / "MCC.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join([header, *kept]) + "\n", encoding="utf-8", newline="\n")


def write_noaa(cfg: dict) -> None:
    noaa = cfg["sources"]["noaa_storms"]
    for year, events in NOAA_EVENTS.items():
        name = noaa["file_pattern"].format(year=year, created=noaa["created"][year])
        with gzip.open(
            PROJECT_ROOT / noaa["raw_dir"] / str(year) / name, "rt", encoding="utf-8", newline=""
        ) as fh:
            reader = csv.reader(fh)
            header = next(reader)
            event_column = header.index("EVENT_ID")
            rows = [row for row in reader if row[event_column] in events]
        if len(rows) != len(events):
            sys.exit(f"Found {len(rows)} of the {len(events)} NOAA events listed for {year}")
        target = FIXTURES / "noaa_storms" / str(year) / name.removesuffix(".gz")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(sorted(rows, key=lambda row: int(row[event_column])))


def write_nws(cfg: dict) -> None:
    year, version = NWS_VERSION
    columns = cfg["sources"]["nws_zones"]["columns"]
    zone, fips = columns.index("state_zone"), columns.index("fips")
    state, time_zone = columns.index("state"), columns.index("time_zone")
    source = PROJECT_ROOT / cfg["sources"]["nws_zones"]["raw_dir"] / year / f"{version}.dbx"
    lines = source.read_text(encoding="utf-8").splitlines()
    kept = [
        line
        for line in lines
        if line.split("|")[zone] in NWS_ZONES or line.split("|")[fips] in NWS_COUNTIES
    ]
    for county in NWS_FIRST_LINE_COUNTIES:
        kept.append(next(line for line in lines if line.split("|")[fips] == county))
    for name in NWS_STATES:
        # 04_silver_sources.sql reads the zone from the first letter, so CE counts as C.
        by_zone: dict[str, list[str]] = {}
        for line in lines:
            fields = line.split("|")
            if fields[state] == name:
                by_zone.setdefault(fields[time_zone][0], []).append(line)
        main = max(by_zone, key=lambda z: len(by_zone[z]))
        for code in sorted(by_zone):
            kept += by_zone[code][: 2 if code == main else 1]
    target = FIXTURES / "nws_zones" / year / f"{version}.dbx"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")


def copy_parquet_rows(
    con: duckdb.DuckDBPyConnection, source: Path, where: str, target: Path
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_parquet({sql_path(source)})
            WHERE {where}
            ORDER BY TRY_CAST(source_row AS INT)
        ) TO {sql_path(target)} (HEADER, DELIMITER ',')
        """
    )


def write_oe417(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    parquet_dir = PROJECT_ROOT / cfg["databricks"]["oe417_parquet_dir"]
    for year, source_rows in OE417_SOURCE_ROWS.items():
        name = f"{year}_Annual_Summary"
        copy_parquet_rows(
            con,
            parquet_dir / str(year) / f"{name}.parquet",
            f"source_row IN ({', '.join(repr(row) for row in sorted(source_rows))})",
            FIXTURES / "oe417" / str(year) / f"{name}.csv",
        )


def write_eia861(con: duckdb.DuckDBPyConnection, cfg: dict) -> None:
    parquet_dir = PROJECT_ROOT / cfg["databricks"]["eia861_parquet_dir"] / str(EIA_YEAR)
    for name in (f"Reliability_{EIA_YEAR}", f"Sales_Ult_Cust_{EIA_YEAR}"):
        copy_parquet_rows(
            con,
            parquet_dir / f"{name}.parquet",
            f"state = '{EIA_STATE}'",
            FIXTURES / "eia861" / str(EIA_YEAR) / f"{name}.csv",
        )


def main() -> int:
    cfg = load_config()
    parquet = [
        PROJECT_ROOT / cfg["databricks"][key] for key in ("eia861_parquet_dir", "oe417_parquet_dir")
    ]
    if not all(path.exists() for path in parquet):
        sys.exit(
            "The EIA-861 and OE-417 Parquet copies are missing. Make them with: "
            "uv run python scripts/run_databricks.py --steps convert"
        )
    con = duckdb.connect()
    write_eaglei(con, cfg)
    write_mcc(cfg)
    write_noaa(cfg)
    write_nws(cfg)
    write_oe417(con, cfg)
    write_eia861(con, cfg)
    con.close()
    for path in sorted(p for p in FIXTURES.rglob("*") if p.is_file() and p.name != "README.md"):
        print(
            f"  {path.stat().st_size / 1000:8.1f} KB  {path.relative_to(PROJECT_ROOT).as_posix()}"
        )
    total = sum(p.stat().st_size for p in FIXTURES.rglob("*") if p.is_file())
    print(
        f"Wrote the fixture to {FIXTURES.relative_to(PROJECT_ROOT).as_posix()}/, {total / 1000:.1f} KB in all"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
