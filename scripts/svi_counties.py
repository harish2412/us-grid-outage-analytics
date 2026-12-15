"""Write data/reference/county_svi.csv: the CDC/ATSDR Social Vulnerability Index by county.

The raw county file is saved under data/raw/svi/<edition>/ and recorded in its manifest. The
reference file keeps the county code, the overall percentile rank and the four theme ranks
(D-121). CDC marks a value it could not compute with -999, which becomes an empty cell.

Usage:
    uv run python scripts/svi_counties.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from download_utils import PROJECT_ROOT, Downloader, load_config, run

OUTPUT_PATH = PROJECT_ROOT / "data" / "reference" / "county_svi.csv"
MISSING = "-999"
# Output column, source column.
COLUMNS = [
    ("fips_code", "FIPS"),
    ("state_abbr", "ST_ABBR"),
    ("county", "COUNTY"),
    ("total_population", "E_TOTPOP"),
    ("rpl_socioeconomic", "RPL_THEME1"),
    ("rpl_household", "RPL_THEME2"),
    ("rpl_minority", "RPL_THEME3"),
    ("rpl_housing_transport", "RPL_THEME4"),
    ("rpl_themes", "RPL_THEMES"),
]
RANKS = [name for name, _ in COLUMNS if name.startswith("rpl_")]


def svi_check(path: Path) -> None:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        header = next(csv.reader(fh))
    missing = [source for _, source in COLUMNS if source not in header]
    if missing:
        raise ValueError(f"no {', '.join(missing)} columns")


def build_rows(path: Path, edition: int) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = [
            {
                "svi_edition": str(edition),
                **{name: "" if row[source] == MISSING else row[source] for name, source in COLUMNS},
            }
            for row in csv.DictReader(fh)
        ]
    for row in rows:
        row["fips_code"] = row["fips_code"].zfill(5)
    return sorted(rows, key=lambda r: r["fips_code"])


def check_rows(rows: list[dict[str, str]]) -> None:
    codes = [row["fips_code"] for row in rows]
    problems = []
    if len(set(codes)) != len(codes):
        problems.append("duplicate county codes")
    if any(len(code) != 5 or not code.isdigit() for code in codes):
        problems.append("a county code that is not five digits")
    for name in RANKS:
        values = [float(row[name]) for row in rows if row[name]]
        if any(not 0 <= value <= 1 for value in values):
            problems.append(f"{name} outside 0 to 1")
    if problems:
        raise SystemExit("SVI check failed. " + ". ".join(problems))


def main() -> None:
    cfg = load_config()["sources"]
    svi = cfg["svi"]
    edition = int(svi["edition"])
    raw_dir = PROJECT_ROOT / svi["raw_dir"]
    url = svi["file_url"].format(edition=edition)
    target = raw_dir / str(edition) / Path(url).name
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {
            "source": "CDC/ATSDR Social Vulnerability Index, county level",
            "page_url": svi["page_url"],
        },
    )
    try:
        dl.get(url, target, svi_check, svi["page_url"], "FIPS and RPL_THEMES columns")
    finally:
        dl.save_manifest()
    dl.summary()

    rows = build_rows(target, edition)
    check_rows(rows)
    fields = ["fips_code", "state_abbr", "county", "svi_edition", "total_population", *RANKS]
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    empty = sum(1 for row in rows if not row["rpl_themes"])
    print(f"wrote {OUTPUT_PATH.relative_to(PROJECT_ROOT).as_posix()}, {len(rows)} rows")
    print(f"  {empty} counties without an overall rank")


if __name__ == "__main__":
    raise SystemExit(run(main))
