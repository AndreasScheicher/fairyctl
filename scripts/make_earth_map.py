"""Write fairyctl/scenes/earth_map.py: a small world map for the Earth scene.

Rasterises Natural Earth's land, glaciers and deserts (public domain,
naturalearthdata.com) to one character per 3 x 3 degrees:
"." sea, "#" land, "d" desert, "i" ice.

    python scripts/make_earth_map.py [folder with the .geojson files]

Without a folder, the files are downloaded from Natural Earth's GitHub repository.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
LAND = "ne_110m_land.geojson"
ICE = "ne_110m_glaciated_areas.geojson"
REGIONS = "ne_50m_geography_regions_polys.geojson"
NOT_DESERT = {"CAATINGAS", "PUNJAB"}  # scrubland and farmland, classed as desert
STEP = 3  # degrees per character
OUT = Path(__file__).resolve().parent.parent / "fairyctl" / "scenes" / "earth_map.py"

Ring = list[tuple[float, float]]


def load(name: str, folder: Path | None) -> dict:
    if folder:
        return json.loads((folder / name).read_text(encoding="utf-8"))
    with urllib.request.urlopen(SOURCE + name, timeout=60) as response:
        return json.loads(response.read())


def polygons(features: list[dict]) -> list[tuple[tuple[float, float, float, float], list[Ring]]]:
    """Each polygon as (bounding box, rings), the first ring outside, the rest holes."""
    result = []
    for feature in features:
        geometry = feature["geometry"]
        parts = geometry["coordinates"]
        if geometry["type"] == "Polygon":
            parts = [parts]
        for rings in parts:
            outer = rings[0]
            xs, ys = [p[0] for p in outer], [p[1] for p in outer]
            box = (min(xs), min(ys), max(xs), max(ys))
            result.append((box, [[(p[0], p[1]) for p in ring] for ring in rings]))
    return result


def inside_ring(x: float, y: float, ring: Ring) -> bool:
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def covers(shapes, x: float, y: float) -> bool:
    for (left, bottom, right, top), rings in shapes:
        if (
            left <= x <= right
            and bottom <= y <= top
            and inside_ring(x, y, rings[0])
            and not any(inside_ring(x, y, hole) for hole in rings[1:])
        ):
            return True
    return False


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    land = polygons(load(LAND, folder)["features"])
    ice = polygons(load(ICE, folder)["features"])
    deserts = polygons(
        f
        for f in load(REGIONS, folder)["features"]
        if f["properties"].get("FEATURECLA") == "Desert"
        and f["properties"].get("NAME") not in NOT_DESERT
    )
    rows = []
    for i in range(180 // STEP):
        lat = 90 - STEP * (i + 0.5)  # cell centres, north to south
        row = []
        for j in range(360 // STEP):
            lon = -180 + STEP * (j + 0.5)
            if not covers(land, lon, lat):
                row.append(".")
            elif lat < -60 or covers(ice, lon, lat):  # the glaciers leave out Antarctica
                row.append("i")
            else:
                row.append("d" if covers(deserts, lon, lat) else "#")
        rows.append("".join(row))
    lines = "\n".join(f'    "{row}",' for row in rows)
    OUT.write_text(
        '"""The world at 3 x 3 degrees, written by scripts/make_earth_map.py from Natural\n'
        'Earth (public domain). "." sea, "#" land, "d" desert, "i" ice. Rows run from the\n'
        'north pole to the south, columns east from 180 degrees west."""\n\n'
        f"STEP = {STEP}  # degrees per character\n\n"
        f"MAP = (\n{lines}\n)\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT} ({len(rows)} x {len(rows[0])})")


if __name__ == "__main__":
    main()
