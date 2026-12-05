"""Write fairyctl/scenes/earth_map.py: a small world map for the Earth scenes.

Rasterises Natural Earth's land and glaciers (public domain, naturalearthdata.com)
to one character per 3 x 3 degrees, and grades the land by how green it is from
Solar System Scope's Earth texture (CC BY 4.0, solarsystemscope.com, made from
NASA's Blue Marble): the hue of the cell's land pixels, from the sand of deserts
(about 20 degrees) to forest (about 90). Cold land that shows grey (no hue to
speak of) is tundra.

"." sea, "i" ice, "t" tundra, "0" to "9" land from bare desert to dense forest.

    pip install pillow
    python scripts/make_earth_map.py [folder with the .geojson files and 2k_earth_daymap.jpg]

Without a folder, the files are downloaded.
"""

from __future__ import annotations

import colorsys
import io
import json
import sys
import urllib.request
from pathlib import Path

from PIL import Image

SOURCE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
TEXTURES = "https://www.solarsystemscope.com/textures/download/"
LAND = "ne_110m_land.geojson"
ICE = "ne_110m_glaciated_areas.geojson"
DAYMAP = "2k_earth_daymap.jpg"
STEP = 3  # degrees per character
COLUMNS, ROWS = 360 // STEP, 180 // STEP
BARE, LUSH = 20.0, 92.0  # true hues (degrees) of the barest and the greenest land
GREY = 0.1  # saturation below which a cold cell is tundra, not a colour
TUNDRA_LATITUDE = 50  # degrees north or south from which grey land is tundra
OUT = Path(__file__).resolve().parent.parent / "fairyctl" / "scenes" / "earth_map.py"

Ring = list[tuple[float, float]]


def load(name: str, folder: Path | None) -> bytes:
    if folder:
        return (folder / name).read_bytes()
    url = (TEXTURES if name.endswith(".jpg") else SOURCE) + name
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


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


def land_colour(image: Image.Image, column: int, row: int) -> tuple[float, float] | None:
    """The (hue in degrees, saturation) of a cell's land pixels, leaving out water
    (bluer than it is red or green), or None if it is all water in the texture."""
    width, height = image.size
    pixels = image.load()
    total = [0, 0, 0]
    count = 0
    for y in range(row * height // ROWS, (row + 1) * height // ROWS):
        for x in range(column * width // COLUMNS, (column + 1) * width // COLUMNS):
            r, g, b = pixels[x, y]
            if b > r and b >= g:
                continue
            total = [total[0] + r, total[1] + g, total[2] + b]
            count += 1
    if not count:
        return None
    h, s, _ = colorsys.rgb_to_hsv(*(c / count / 255 for c in total))
    return h * 360, s


def grade(colour: tuple[float, float] | None, lat: float) -> str:
    """A land cell's character: tundra, or how green it is from 0 to 9."""
    if colour is None:
        return "5"  # a coastal cell the texture shows as water: middling
    hue, saturation = colour
    if saturation < GREY and abs(lat) > TUNDRA_LATITUDE:
        return "t"
    share = (min(hue, 180) - BARE) / (LUSH - BARE)
    return str(round(min(max(share, 0.0), 1.0) * 9))


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    land = polygons(json.loads(load(LAND, folder))["features"])
    ice = polygons(json.loads(load(ICE, folder))["features"])
    daymap = Image.open(io.BytesIO(load(DAYMAP, folder))).convert("RGB")
    rows = []
    for i in range(ROWS):
        lat = 90 - STEP * (i + 0.5)  # cell centres, north to south
        row = []
        for j in range(COLUMNS):
            lon = -180 + STEP * (j + 0.5)
            if not covers(land, lon, lat):
                row.append(".")
            elif lat < -60 or covers(ice, lon, lat):  # the glaciers leave out Antarctica
                row.append("i")
            else:
                row.append(grade(land_colour(daymap, j, i), lat))
        rows.append("".join(row))
    lines = "\n".join(f'    "{row}",' for row in rows)
    OUT.write_text(
        '"""The world at 3 x 3 degrees, written by scripts/make_earth_map.py from Natural\n'
        "Earth (public domain) and Solar System Scope's Earth texture (CC BY 4.0,\n"
        'solarsystemscope.com, from NASA\'s Blue Marble). "." sea, "i" ice, "t" tundra,\n'
        '"0" to "9" land from bare desert to dense forest. Rows run from the north pole\n'
        'to the south, columns east from 180 degrees west."""\n\n'
        f"STEP = {STEP}  # degrees per character\n\n"
        f"MAP = (\n{lines}\n)\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT} ({len(rows)} x {len(rows[0])})")


if __name__ == "__main__":
    main()
