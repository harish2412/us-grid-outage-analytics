"""Build the hex tile maps of the states for the two stacked Shape maps on Overview."""

import csv
import json
import math
from pathlib import Path

from matplotlib.font_manager import FontProperties
from matplotlib.path import Path as GlyphPath
from matplotlib.textpath import TextPath

MAPS = Path(__file__).resolve().parent
STATES = MAPS.parents[1] / "data" / "reference" / "state_regions.csv"

# Pointy-top hexagons in rows from the north. Odd rows sit half a tile to the right.
# The gap in row 2 is Lake Michigan. Puerto Rico and the Virgin Islands sit off Florida.
ROWS = [
    {"AK": 0, "ME": 10},
    {"VT": 8, "NH": 9},
    {"WA": 0, "ID": 1, "MT": 2, "ND": 3, "MN": 4, "WI": 5, "MI": 7, "NY": 8, "MA": 9, "RI": 10},
    {
        "OR": 0,
        "NV": 1,
        "WY": 2,
        "SD": 3,
        "IA": 4,
        "IL": 5,
        "IN": 6,
        "OH": 7,
        "PA": 8,
        "NJ": 9,
        "CT": 10,
    },
    {"CA": 1, "UT": 2, "CO": 3, "NE": 4, "MO": 5, "KY": 6, "WV": 7, "VA": 8, "MD": 9, "DE": 10},
    {"AZ": 1, "NM": 2, "KS": 3, "AR": 4, "TN": 5, "NC": 6, "SC": 7, "DC": 8},
    {"OK": 3, "LA": 4, "MS": 5, "AL": 6, "GA": 7},
    {"HI": 0, "TX": 3, "FL": 7},
    {"PR": 9, "VI": 10},
]

# Degrees per hexagon side. The grid sits on the equator, so the Mercator projection
# of the Shape map stretches it by less than 1%.
SIDE = 0.8
LETTER_HEIGHT = 0.62 * SIDE
LETTER_WIDTH = 1.25 * SIDE
FONT = FontProperties(family="DejaVu Sans", weight="bold")
QUANTUM = 1e-5


def signed_area(ring):
    return (
        sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1], strict=True))
        / 2
    )


def oriented(ring, clockwise):
    # d3 draws a ring as an exterior when it runs clockwise and as a hole otherwise
    return ring if (signed_area(ring) < 0) == clockwise else ring[::-1]


def centers():
    width = math.sqrt(3) * SIDE
    places = {
        abbr: (col + 0.5 * (r % 2), r) for r, row in enumerate(ROWS) for abbr, col in row.items()
    }
    top = (len(ROWS) - 1) * 1.5 * SIDE / 2
    return {abbr: (x * width, top - r * 1.5 * SIDE) for abbr, (x, r) in places.items()}


def hexagon(cx, cy):
    return [
        (cx + SIDE * math.cos(math.radians(a)), cy + SIDE * math.sin(math.radians(a)))
        for a in range(90, 450, 60)
    ]


def letters(abbr, cx, cy):
    """Outlines and counters of the state letters, centered on the hexagon."""
    # Each letter is set on its own with a gap, because kerned outlines can overlap
    # and two overlapping holes would flip the fill back to the tile color
    glyphs, x = [], 0.0
    for char in abbr:
        polys = TextPath((0, 0), char, size=1, prop=FONT).to_polygons(closed_only=True)
        left = min(px for poly in polys for px, _ in poly)
        right = max(px for poly in polys for px, _ in poly)
        glyphs.append([[(px - left + x, py) for px, py in poly[:-1]] for poly in polys])
        x += right - left + 0.08
    rings = [ring for glyph in glyphs for ring in glyph]
    xs = [px for ring in rings for px, _ in ring]
    ys = [py for ring in rings for _, py in ring]
    scale = min(LETTER_HEIGHT / (max(ys) - min(ys)), LETTER_WIDTH / (max(xs) - min(xs)))
    shift_x = cx - (min(xs) + max(xs)) / 2 * scale
    shift_y = cy - (min(ys) + max(ys)) / 2 * scale

    outlines, counters = [], []
    for glyph in glyphs:
        placed = [
            [(px * scale + shift_x, py * scale + shift_y) for px, py in ring] for ring in glyph
        ]
        for i, ring in enumerate(placed):
            inside = any(
                j != i and GlyphPath(other).contains_point(ring[0])
                for j, other in enumerate(placed)
            )
            (counters if inside else outlines).append(ring)
    return outlines, counters


def encode(ring, translate):
    arc, last = [], (0, 0)
    for x, y in ring + ring[:1]:
        q = (round((x - translate[0]) / QUANTUM), round((y - translate[1]) / QUANTUM))
        arc.append([q[0] - last[0], q[1] - last[1]])
        last = q
    return arc


def topology(shapes, translate, bbox):
    """shapes maps a state FIPS code to (abbr, list of polygons as lists of rings)."""
    arcs, geometries = [], []
    for fips, (abbr, polygons) in shapes.items():
        indexed = []
        for polygon in polygons:
            rings = []
            for ring in polygon:
                rings.append([len(arcs)])
                arcs.append(encode(ring, translate))
            indexed.append(rings)
        geometry = (
            {"type": "MultiPolygon", "arcs": indexed}
            if len(indexed) > 1
            else {"type": "Polygon", "arcs": indexed[0]}
        )
        geometries.append({**geometry, "id": fips, "properties": {"name": abbr}})
    return {
        "type": "Topology",
        "bbox": bbox,
        "transform": {"scale": [QUANTUM, QUANTUM], "translate": translate},
        "objects": {"states": {"type": "GeometryCollection", "geometries": geometries}},
        "arcs": arcs,
    }


def main():
    with STATES.open(encoding="utf-8", newline="") as f:
        fips_by_abbr = {row["state_abbr"]: row["state_fips"] for row in csv.DictReader(f)}
    places = centers()
    missing = set(fips_by_abbr) ^ set(places)
    if missing:
        raise SystemExit(f"Layout and state_regions.csv disagree on {sorted(missing)}")

    tiles, cut = {}, {}
    for abbr, (cx, cy) in places.items():
        outer = oriented(hexagon(cx, cy), clockwise=True)
        outlines, counters = letters(abbr, cx, cy)
        holes = [oriented(r, clockwise=False) for r in outlines]
        islands = [[oriented(r, clockwise=True)] for r in counters]
        tiles[fips_by_abbr[abbr]] = (abbr, [[outer]])
        cut[fips_by_abbr[abbr]] = (abbr, [[outer, *holes], *islands])

    points = [p for _, polygons in tiles.values() for p in polygons[0][0]]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    translate = [min(xs), min(ys)]
    bbox = [min(xs), min(ys), max(xs), max(ys)]
    for name, shapes in (("us-states-hex.json", cut), ("us-states-hex-labels.json", tiles)):
        topo = topology(dict(sorted(shapes.items())), translate, bbox)
        (MAPS / name).write_text(json.dumps(topo, separators=(",", ":")), encoding="utf-8")
        print(
            f"{name}: {len(shapes)} states, {len(topo['arcs'])} rings, bbox {[round(v, 3) for v in bbox]}"
        )


if __name__ == "__main__":
    main()
