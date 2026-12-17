"""Cut the us-atlas county TopoJSON into lower-48, Alaska and Hawaii maps for the Shape map visuals."""

import json
from pathlib import Path

MAPS = Path(__file__).resolve().parent
SOURCE = MAPS / "counties-10m.json"

OUTSIDE_LOWER48 = {"02", "15", "60", "66", "69", "72", "78"}
REGIONS = {
    "us-counties-lower48.json": lambda fips: fips[:2] not in OUTSIDE_LOWER48,
    "us-counties-alaska.json": lambda fips: fips[:2] == "02",
    "us-counties-hawaii.json": lambda fips: fips[:2] == "15",
}


def arc_ids(geometry):
    rings = (
        geometry["arcs"]
        if geometry["type"] == "Polygon"
        else [r for p in geometry["arcs"] for r in p]
    )
    return [i for ring in rings for i in ring]


def remap(geometry, new_index):
    def ring(r):
        return [new_index[i] if i >= 0 else ~new_index[~i] for i in r]

    if geometry["type"] == "Polygon":
        arcs = [ring(r) for r in geometry["arcs"]]
    else:
        arcs = [[ring(r) for r in polygon] for polygon in geometry["arcs"]]
    return {**geometry, "arcs": arcs}


def decode(arc, scale, translate):
    x = y = 0
    points = []
    for dx, dy in arc:
        x += dx
        y += dy
        points.append((x * scale[0] + translate[0], y * scale[1] + translate[1]))
    return points


def encode(points, scale, translate):
    arc, last = [], (0, 0)
    for lon, lat in points:
        q = (round((lon - translate[0]) / scale[0]), round((lat - translate[1]) / scale[1]))
        arc.append([q[0] - last[0], q[1] - last[1]])
        last = q
    return arc


def build(topo, keep):
    scale, translate = topo["transform"]["scale"], topo["transform"]["translate"]
    geometries = [g for g in topo["objects"]["counties"]["geometries"] if keep(g["id"])]
    used = sorted({i if i >= 0 else ~i for g in geometries for i in arc_ids(g)})
    new_index = {old: new for new, old in enumerate(used)}

    arcs = [decode(topo["arcs"][i], scale, translate) for i in used]
    # The Aleutians cross the 180th meridian; moving their eastern points west keeps Alaska in one frame
    if any(lon > 0 for arc in arcs for lon, _ in arc):
        arcs = [[(lon - 360 if lon > 0 else lon, lat) for lon, lat in arc] for arc in arcs]

    lons = [lon for arc in arcs for lon, _ in arc]
    lats = [lat for arc in arcs for _, lat in arc]
    new_translate = [min(lons), min(lats)]
    return {
        "type": "Topology",
        "bbox": [min(lons), min(lats), max(lons), max(lats)],
        "transform": {"scale": scale, "translate": new_translate},
        "objects": {
            "counties": {
                "type": "GeometryCollection",
                "geometries": [remap(g, new_index) for g in geometries],
            }
        },
        "arcs": [encode(arc, scale, new_translate) for arc in arcs],
    }


def main():
    topo = json.loads(SOURCE.read_text(encoding="utf-8"))
    for name, keep in REGIONS.items():
        cut = build(topo, keep)
        (MAPS / name).write_text(json.dumps(cut, separators=(",", ":")), encoding="utf-8")
        counties = len(cut["objects"]["counties"]["geometries"])
        print(
            f"{name}: {counties} counties, {len(cut['arcs'])} arcs, bbox {[round(v, 2) for v in cut['bbox']]}"
        )


if __name__ == "__main__":
    main()
