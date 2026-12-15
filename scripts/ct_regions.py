"""Write data/reference/ct_planning_regions.csv: how Connecticut's old counties split into its
planning regions, with each piece's share of the old county's 2024 population.

EAGLE-I reports Connecticut by its eight old counties until 2025-05-29 and by its nine planning
regions after (D-105). Each town lies in one old county and one planning region. The Census
crosswalk gives both for every town, and the Census town estimates give each town's population.
A region's denominator is the sum of the old counties' denominators times these shares.

Both Census files are saved under data/raw/census_ct/2024/ and recorded in its manifest.

Usage:
    uv run python scripts/ct_regions.py
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from pathlib import Path

from download_utils import PROJECT_ROOT, Downloader, load_config, run

OUTPUT_PATH = PROJECT_ROOT / "data" / "reference" / "ct_planning_regions.csv"
TOWNS = 169
OLD_COUNTIES = 8
REGIONS = 9


def read_crosswalk(path: Path) -> list[dict[str, str]]:
    """One row per town. The file ends with a glossary, and five rows are water areas with no
    town (COUSUBFP 00000), so both are left out."""
    # Header names hold line breaks inside quotes, like "STATEFP\n(INCITS38)", so keep the first line.
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh, delimiter="|")
        header = [name.splitlines()[0] for name in next(reader)]
        rows = [dict(zip(header, row, strict=True)) for row in reader if len(row) == len(header)]
    return [row for row in rows if row["COUSUBFP"] != "00000"]


def read_population(path: Path, column: str) -> dict[tuple[str, str], int]:
    """Town population keyed by (planning region code, county subdivision code)."""
    with path.open(encoding="latin-1", newline="") as fh:
        return {
            (row["COUNTY"], row["COUSUB"]): int(row[column])
            for row in csv.DictReader(fh)
            if row["SUMLEV"] == "061" and row["STATE"] == "09"
        }


def crosswalk_check(path: Path) -> None:
    head = path.read_bytes()[:400].decode("utf-8-sig", errors="replace")
    if "NEW_COUNTYFP" not in head or "OLD_COUNTYFP" not in head:
        raise ValueError("no OLD_COUNTYFP and NEW_COUNTYFP columns")


def population_check(column: str):
    def check(path: Path) -> None:
        with path.open(encoding="latin-1", newline="") as fh:
            header = next(csv.reader(io.StringIO(fh.readline())))
        if "SUMLEV" not in header or column not in header:
            raise ValueError(f"no SUMLEV and {column} columns")

    return check


def build_rows(towns: list[dict[str, str]], population: dict[tuple[str, str], int]) -> list[dict]:
    pieces: dict[tuple[str, str], dict] = {}
    old_totals: dict[str, int] = defaultdict(int)
    missing = []
    for town in towns:
        key = (town["NEW_COUNTYFP"], town["COUSUBFP"])
        if key not in population:
            missing.append(town["COUSUB_NAMELSAD"])
            continue
        old_fips = "09" + town["OLD_COUNTYFP"]
        region_fips = "09" + town["NEW_COUNTYFP"]
        piece = pieces.setdefault(
            (old_fips, region_fips),
            {
                "old_county_fips": old_fips,
                "old_county": town["OLD_COUNTY_NAMELSAD"],
                "region_fips": region_fips,
                "region": town["NEW_COUNTY_NAMELSAD"],
                "towns": 0,
                "population_2024": 0,
            },
        )
        piece["towns"] += 1
        piece["population_2024"] += population[key]
        old_totals[old_fips] += population[key]
    if missing:
        raise SystemExit(f"Towns without a population estimate: {', '.join(missing)}")
    for piece in pieces.values():
        piece["old_county_share"] = round(
            piece["population_2024"] / old_totals[piece["old_county_fips"]], 6
        )
    return sorted(pieces.values(), key=lambda p: (p["old_county_fips"], p["region_fips"]))


def check_rows(towns: list[dict[str, str]], rows: list[dict]) -> None:
    olds = {row["old_county_fips"] for row in rows}
    regions = {row["region_fips"] for row in rows}
    problems = []
    if len(towns) != TOWNS:
        problems.append(f"{len(towns)} towns in the crosswalk, expected {TOWNS}")
    if len(olds) != OLD_COUNTIES or len(regions) != REGIONS:
        problems.append(f"{len(olds)} old counties and {len(regions)} regions")
    for old in sorted(olds):
        share = sum(row["old_county_share"] for row in rows if row["old_county_fips"] == old)
        if abs(share - 1) > 1e-5:
            problems.append(f"shares of {old} add up to {share}")
    if problems:
        raise SystemExit("Crosswalk check failed. " + ". ".join(problems))


def main() -> None:
    cfg = load_config()["sources"]
    ct = cfg["census_ct"]
    raw_dir = PROJECT_ROOT / ct["raw_dir"]
    year_dir = raw_dir / "2024"
    crosswalk_path = year_dir / Path(ct["crosswalk_url"]).name
    population_path = year_dir / Path(ct["population_url"]).name
    dl = Downloader(
        raw_dir,
        cfg["download"],
        {
            "source": "Census Connecticut county to planning region crosswalk and town estimates",
            "page_url": ct["page_url"],
        },
    )
    try:
        dl.get(
            ct["crosswalk_url"],
            crosswalk_path,
            crosswalk_check,
            ct["page_url"],
            "OLD_COUNTYFP and NEW_COUNTYFP columns",
        )
        dl.get(
            ct["population_url"],
            population_path,
            population_check(ct["population_column"]),
            ct["page_url"],
            f"SUMLEV and {ct['population_column']} columns",
        )
    finally:
        dl.save_manifest()
    dl.summary()

    towns = read_crosswalk(crosswalk_path)
    rows = build_rows(towns, read_population(population_path, ct["population_column"]))
    check_rows(towns, rows)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {OUTPUT_PATH.relative_to(PROJECT_ROOT).as_posix()}, {len(rows)} rows")
    for row in rows:
        print(
            f"  {row['old_county_fips']} {row['old_county']:<20} -> {row['region_fips']} "
            f"{row['region']:<45} {row['towns']:>3} towns  share {row['old_county_share']:.4f}"
        )


if __name__ == "__main__":
    raise SystemExit(run(main))
