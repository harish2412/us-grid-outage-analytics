"""Write data/reference/pr_municipio_regions.csv: each Puerto Rico municipio and its LUMA region.

Source: "LUMA Energy Operational Regions, Districts and Customer Counts", a map made by LUMA's
Engineering and Asset Management unit on 2024-02-01 and filed with the Puerto Rico Energy Bureau,
https://energia.pr.gov/wp-content/uploads/sites/7/2025/10/LUMA-Energy-Operational-Regions-Districts-and-Costumer-Counts.pdf
The map shades each municipio by region and prints its customer count. The rows below are read
off that map. The script checks them against the region totals printed on the map and against
the municipio codes in the NWS zone-county file.

EAGLE-I files each region under the FIPS code of the municipio it is named after (D-029), so
region_fips is the key that joins a municipio to EAGLE-I.

Usage:
    uv run python scripts/pr_regions.py
"""

from __future__ import annotations

import csv
import sys
import unicodedata
from collections import defaultdict

from sql_params import PROJECT_ROOT, load_config

OUTPUT_PATH = PROJECT_ROOT / "data" / "reference" / "pr_municipio_regions.csv"

REGION_FIPS = {
    "Arecibo": "72013",
    "Bayamón": "72021",
    "Caguas": "72025",
    "Mayagüez": "72097",
    "Ponce": "72113",
    "San Juan": "72127",
}

# Region totals and the island total as printed on the map.
REGION_TOTALS = {
    "Arecibo": 198_089,
    "Bayamón": 211_700,
    "Caguas": 250_514,
    "Mayagüez": 217_846,
    "Ponce": 231_319,
    "San Juan": 358_755,
}
ISLAND_TOTAL = 1_468_223

# municipio FIPS, municipio, LUMA region, customers printed on the map
MUNICIPIOS = [
    ("72001", "Adjuntas", "Arecibo", 7_419),
    ("72003", "Aguada", "Mayagüez", 9_849),
    ("72005", "Aguadilla", "Mayagüez", 28_711),
    ("72007", "Aguas Buenas", "Caguas", 6_830),
    ("72009", "Aibonito", "Caguas", 12_126),
    ("72011", "Añasco", "Mayagüez", 7_193),
    ("72013", "Arecibo", "Arecibo", 44_595),
    ("72015", "Arroyo", "Ponce", 7_542),
    ("72017", "Barceloneta", "Arecibo", 10_517),
    ("72019", "Barranquitas", "Caguas", 15_025),
    ("72021", "Bayamón", "Bayamón", 80_363),
    ("72023", "Cabo Rojo", "Mayagüez", 22_864),
    ("72025", "Caguas", "Caguas", 53_713),
    ("72027", "Camuy", "Arecibo", 8_029),
    ("72029", "Canóvanas", "San Juan", 26_194),
    ("72031", "Carolina", "San Juan", 54_312),
    ("72033", "Cataño", "Bayamón", 3_667),
    ("72035", "Cayey", "Caguas", 21_476),
    ("72037", "Ceiba", "San Juan", 5_054),
    ("72039", "Ciales", "Arecibo", 6_514),
    ("72041", "Cidra", "Caguas", 17_475),
    ("72043", "Coamo", "Ponce", 15_299),
    ("72045", "Comerío", "Caguas", 5_097),
    ("72047", "Corozal", "Bayamón", 15_551),
    ("72049", "Culebra", "San Juan", 1_508),
    ("72051", "Dorado", "Bayamón", 11_660),
    ("72053", "Fajardo", "San Juan", 21_056),
    ("72054", "Florida", "Arecibo", 6_108),
    ("72055", "Guánica", "Ponce", 7_809),
    ("72057", "Guayama", "Ponce", 19_094),
    ("72059", "Guayanilla", "Ponce", 8_497),
    ("72061", "Guaynabo", "Bayamón", 35_976),
    ("72063", "Gurabo", "Caguas", 17_068),
    ("72065", "Hatillo", "Arecibo", 12_659),
    ("72067", "Hormigueros", "Mayagüez", 14_513),
    ("72069", "Humacao", "Caguas", 25_952),
    ("72071", "Isabela", "Mayagüez", 20_228),
    ("72073", "Jayuya", "Arecibo", 6_208),
    ("72075", "Juana Díaz", "Ponce", 13_767),
    ("72077", "Juncos", "Caguas", 16_193),
    ("72079", "Lajas", "Ponce", 9_667),
    ("72081", "Lares", "Mayagüez", 11_835),
    ("72083", "Las Marías", "Mayagüez", 3_462),
    ("72085", "Las Piedras", "Caguas", 19_533),
    ("72087", "Loíza", "San Juan", 3_080),
    ("72089", "Luquillo", "San Juan", 6_080),
    ("72091", "Manatí", "Arecibo", 19_001),
    ("72093", "Maricao", "Mayagüez", 3_963),
    ("72095", "Maunabo", "Ponce", 5_839),
    ("72097", "Mayagüez", "Mayagüez", 41_574),
    ("72099", "Moca", "Mayagüez", 10_462),
    ("72101", "Morovis", "Arecibo", 10_162),
    ("72103", "Naguabo", "Caguas", 8_063),
    ("72105", "Naranjito", "Bayamón", 9_433),
    ("72107", "Orocovis", "Caguas", 8_007),
    ("72109", "Patillas", "Ponce", 7_452),
    ("72111", "Peñuelas", "Ponce", 8_572),
    ("72113", "Ponce", "Ponce", 70_584),
    ("72115", "Quebradillas", "Arecibo", 14_153),
    ("72117", "Rincón", "Mayagüez", 9_733),
    ("72119", "Río Grande", "San Juan", 24_790),
    ("72121", "Sabana Grande", "Ponce", 9_320),
    ("72123", "Salinas", "Ponce", 11_892),
    ("72125", "San Germán", "Mayagüez", 13_232),
    ("72127", "San Juan", "San Juan", 176_128),
    ("72129", "San Lorenzo", "Caguas", 13_420),
    ("72131", "San Sebastián", "Mayagüez", 20_227),
    ("72133", "Santa Isabel", "Ponce", 9_736),
    ("72135", "Toa Alta", "Bayamón", 17_740),
    ("72137", "Toa Baja", "Bayamón", 37_310),
    ("72139", "Trujillo Alto", "San Juan", 35_560),
    ("72141", "Utuado", "Arecibo", 11_952),
    ("72143", "Vega Alta", "Arecibo", 16_388),
    ("72145", "Vega Baja", "Arecibo", 24_384),
    ("72147", "Vieques", "San Juan", 4_993),
    ("72149", "Villalba", "Ponce", 8_316),
    ("72151", "Yabucoa", "Caguas", 10_536),
    ("72153", "Yauco", "Ponce", 17_933),
]


def plain(name: str) -> str:
    """Lowercase without accents, so Mayagüez and Mayaguez compare equal."""
    text = unicodedata.normalize("NFKD", name)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def nws_names() -> dict[str, str]:
    """Puerto Rico county FIPS and names from the newest NWS zone-county file."""
    nws = load_config()["sources"]["nws_zones"]
    version, start = max(nws["versions"].items(), key=lambda item: item[1])
    path = PROJECT_ROOT / nws["raw_dir"] / str(start.year) / f"{version}.dbx"
    names = {}
    with path.open(encoding="ascii") as fh:
        for line in fh:
            fields = line.rstrip("\r\n").split("|")
            if fields[0] == "PR":
                names[fields[6]] = fields[5]
    return names


def check() -> list[str]:
    problems = []
    fips = [m[0] for m in MUNICIPIOS]
    if len(fips) != 78 or len(set(fips)) != 78:
        problems.append(f"expected 78 distinct municipios, found {len(set(fips))}")
    totals = defaultdict(int)
    for _, _, region, customers in MUNICIPIOS:
        totals[region] += customers
    for region, expected in REGION_TOTALS.items():
        if totals[region] != expected:
            problems.append(f"{region} adds up to {totals[region]:,}, the map prints {expected:,}")
    if sum(totals.values()) != ISLAND_TOTAL:
        problems.append(
            f"island adds up to {sum(totals.values()):,}, the map prints {ISLAND_TOTAL:,}"
        )
    names = nws_names()
    if set(names) != set(fips):
        problems.append(f"FIPS codes differ from the NWS file: {sorted(set(names) ^ set(fips))}")
    for code, name, _, _ in MUNICIPIOS:
        if code in names and plain(names[code]) != plain(name):
            problems.append(f"{code} is {name} here and {names[code]} in the NWS file")
    for region, code in REGION_FIPS.items():
        if (code, region) not in {(m[0], m[2]) for m in MUNICIPIOS}:
            problems.append(f"region {region} is not filed under its own municipio {code}")
    return problems


def main() -> int:
    problems = check()
    if problems:
        print("Not written. The table fails its checks.")
        for problem in problems:
            print(f"  {problem}")
        return 1
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            ["municipio_fips", "municipio", "luma_region", "region_fips", "luma_customers"]
        )
        for code, name, region, customers in MUNICIPIOS:
            writer.writerow([code, name, region, REGION_FIPS[region], customers])
    print(
        f"Wrote {len(MUNICIPIOS)} municipios in {len(REGION_FIPS)} regions to {OUTPUT_PATH.relative_to(PROJECT_ROOT).as_posix()}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
