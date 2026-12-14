"""Write data/reference/state_regions.csv: state FIPS, name, abbreviation, census region,
census division and FEMA region for the 50 states, DC, Puerto Rico and the US Virgin Islands.

Sources: US Census Bureau "Census Regions and Divisions of the United States" and the
FEMA regional office list. Territories get census region and division 'Territory' (D-029).

Usage:
    uv run python scripts/census_regions.py
"""

from __future__ import annotations

import csv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = PROJECT_ROOT / "data" / "reference" / "state_regions.csv"

STATES = [
    ("01", "Alabama", "AL"),
    ("02", "Alaska", "AK"),
    ("04", "Arizona", "AZ"),
    ("05", "Arkansas", "AR"),
    ("06", "California", "CA"),
    ("08", "Colorado", "CO"),
    ("09", "Connecticut", "CT"),
    ("10", "Delaware", "DE"),
    ("11", "District of Columbia", "DC"),
    ("12", "Florida", "FL"),
    ("13", "Georgia", "GA"),
    ("15", "Hawaii", "HI"),
    ("16", "Idaho", "ID"),
    ("17", "Illinois", "IL"),
    ("18", "Indiana", "IN"),
    ("19", "Iowa", "IA"),
    ("20", "Kansas", "KS"),
    ("21", "Kentucky", "KY"),
    ("22", "Louisiana", "LA"),
    ("23", "Maine", "ME"),
    ("24", "Maryland", "MD"),
    ("25", "Massachusetts", "MA"),
    ("26", "Michigan", "MI"),
    ("27", "Minnesota", "MN"),
    ("28", "Mississippi", "MS"),
    ("29", "Missouri", "MO"),
    ("30", "Montana", "MT"),
    ("31", "Nebraska", "NE"),
    ("32", "Nevada", "NV"),
    ("33", "New Hampshire", "NH"),
    ("34", "New Jersey", "NJ"),
    ("35", "New Mexico", "NM"),
    ("36", "New York", "NY"),
    ("37", "North Carolina", "NC"),
    ("38", "North Dakota", "ND"),
    ("39", "Ohio", "OH"),
    ("40", "Oklahoma", "OK"),
    ("41", "Oregon", "OR"),
    ("42", "Pennsylvania", "PA"),
    ("44", "Rhode Island", "RI"),
    ("45", "South Carolina", "SC"),
    ("46", "South Dakota", "SD"),
    ("47", "Tennessee", "TN"),
    ("48", "Texas", "TX"),
    ("49", "Utah", "UT"),
    ("50", "Vermont", "VT"),
    ("51", "Virginia", "VA"),
    ("53", "Washington", "WA"),
    ("54", "West Virginia", "WV"),
    ("55", "Wisconsin", "WI"),
    ("56", "Wyoming", "WY"),
    ("72", "Puerto Rico", "PR"),
    ("78", "U.S. Virgin Islands", "VI"),
]

CENSUS_DIVISIONS = {
    ("Northeast", "New England"): ["CT", "ME", "MA", "NH", "RI", "VT"],
    ("Northeast", "Middle Atlantic"): ["NJ", "NY", "PA"],
    ("Midwest", "East North Central"): ["IL", "IN", "MI", "OH", "WI"],
    ("Midwest", "West North Central"): ["IA", "KS", "MN", "MO", "NE", "ND", "SD"],
    ("South", "South Atlantic"): ["DE", "DC", "FL", "GA", "MD", "NC", "SC", "VA", "WV"],
    ("South", "East South Central"): ["AL", "KY", "MS", "TN"],
    ("South", "West South Central"): ["AR", "LA", "OK", "TX"],
    ("West", "Mountain"): ["AZ", "CO", "ID", "MT", "NV", "NM", "UT", "WY"],
    ("West", "Pacific"): ["AK", "CA", "HI", "OR", "WA"],
    ("Territory", "Territory"): ["PR", "VI"],
}

FEMA_REGIONS = {
    1: ["CT", "ME", "MA", "NH", "RI", "VT"],
    2: ["NJ", "NY", "PR", "VI"],
    3: ["DE", "DC", "MD", "PA", "VA", "WV"],
    4: ["AL", "FL", "GA", "KY", "MS", "NC", "SC", "TN"],
    5: ["IL", "IN", "MI", "MN", "OH", "WI"],
    6: ["AR", "LA", "NM", "OK", "TX"],
    7: ["IA", "KS", "MO", "NE"],
    8: ["CO", "MT", "ND", "SD", "UT", "WY"],
    9: ["AZ", "CA", "HI", "NV"],
    10: ["AK", "ID", "OR", "WA"],
}


def invert(groups: dict) -> dict[str, object]:
    lookup = {}
    for key, abbrs in groups.items():
        for abbr in abbrs:
            if abbr in lookup:
                raise ValueError(f"{abbr} is listed in more than one group")
            lookup[abbr] = key
    return lookup


def build_rows() -> list[dict]:
    division_of = invert(CENSUS_DIVISIONS)
    fema_of = invert(FEMA_REGIONS)
    abbrs = [abbr for _, _, abbr in STATES]
    for name, lookup in (("census division", division_of), ("FEMA region", fema_of)):
        if set(lookup) != set(abbrs):
            missing = sorted(set(abbrs) - set(lookup))
            extra = sorted(set(lookup) - set(abbrs))
            raise ValueError(
                f"{name} lookup mismatch: missing {missing}, extra {extra}"
            )
    if len({fips for fips, _, _ in STATES}) != len(STATES):
        raise ValueError("duplicate state FIPS code")

    rows = []
    for fips, name, abbr in STATES:
        region, division = division_of[abbr]
        rows.append(
            {
                "state_fips": fips,
                "state": name,
                "state_abbr": abbr,
                "census_region": region,
                "census_division": division,
                "fema_region": fema_of[abbr],
            }
        )
    return rows


def main() -> None:
    rows = build_rows()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(
        f"Wrote {len(rows)} rows to {OUTPUT_PATH.relative_to(PROJECT_ROOT).as_posix()}"
    )


if __name__ == "__main__":
    main()
