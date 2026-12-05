"""Write fairyctl/scenes/planet_maps.py: small maps of the other planets.

Shrinks Solar System Scope's planet textures (CC BY 4.0, solarsystemscope.com,
made from NASA mission images) to one character per 3 x 3 degrees and grades each
cell "0" (darkest) to "9" (brightest) by how its brightness ranks on its planet, so
every grade covers a tenth of the surface. A few things that aren't simply darker
or lighter get a letter of their own: Mars's polar ice, the Great Red Spot,
Neptune's white clouds. The scenes shade the grades from a dark hue to a light one
(see fairyctl/scenes/planets.py), as the curtain can only show full hues and white.

    pip install pillow
    python scripts/make_planet_maps.py [folder with the 2k_*.jpg textures]

Without a folder, the textures are downloaded.
"""

from __future__ import annotations

import bisect
import colorsys
import io
import sys
import urllib.request
from collections.abc import Callable
from pathlib import Path

from PIL import Image

SOURCE = "https://www.solarsystemscope.com/textures/download/"
STEP = 3  # degrees per character
COLUMNS, ROWS = 360 // STEP, 180 // STEP
OUT = Path(__file__).resolve().parent.parent / "fairyctl" / "scenes" / "planet_maps.py"

# A cell's colour as (luminance as the share of the planet's cells darker than it,
# saturation 0-1) and its latitude -> a letter of its own, or "" for its grade.
Special = Callable[[float, float, float], str]


def _none(rank: float, sat: float, lat: float) -> str:
    return ""


def _mars(rank: float, sat: float, lat: float) -> str:
    return "i" if sat < 0.3 and rank > 0.9 else ""  # the polar caps


def _jupiter(rank: float, sat: float, lat: float) -> str:
    return "s" if sat > 0.28 and -26 < lat < -18 else ""  # the Great Red Spot


def _neptune(rank: float, sat: float, lat: float) -> str:
    return "c" if rank > 0.995 else ""  # bright clouds


PLANETS: dict[str, tuple[str, Special]] = {
    "mercury": ("2k_mercury.jpg", _none),
    "venus": ("2k_venus_atmosphere.jpg", _none),
    "mars": ("2k_mars.jpg", _mars),
    "jupiter": ("2k_jupiter.jpg", _jupiter),
    "saturn": ("2k_saturn.jpg", _none),
    "uranus": ("2k_uranus.jpg", _none),
    "neptune": ("2k_neptune.jpg", _neptune),
}


def load(name: str, folder: Path | None) -> Image.Image:
    if folder:
        return Image.open(folder / name)
    with urllib.request.urlopen(SOURCE + name, timeout=60) as response:
        return Image.open(io.BytesIO(response.read()))


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return 0.299 * r + 0.587 * g + 0.114 * b


def classify(image: Image.Image, special: Special) -> list[str]:
    small = image.convert("RGB").resize((COLUMNS, ROWS), Image.Resampling.BOX)
    cells = [small.getpixel((x, y)) for y in range(ROWS) for x in range(COLUMNS)]
    lums = sorted(_luminance(c) for c in cells)
    kinds = []
    for i, (r, g, b) in enumerate(cells):
        rank = bisect.bisect_left(lums, _luminance((r, g, b))) / len(lums)
        _, sat, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        lat = 90 - STEP * (i // COLUMNS + 0.5)
        kinds.append(special(rank, sat, lat) or str(min(int(rank * 10), 9)))
    return ["".join(kinds[y * COLUMNS : (y + 1) * COLUMNS]) for y in range(ROWS)]


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    blocks = []
    for name, (texture, special) in PLANETS.items():
        rows = classify(load(texture, folder), special)
        lines = "\n".join(f'        "{row}",' for row in rows)
        blocks.append(f'    "{name}": (\n{lines}\n    ),')
    body = "\n".join(blocks)
    OUT.write_text(
        '"""The planets at 3 x 3 degrees, written by scripts/make_planet_maps.py from\n'
        "Solar System Scope's textures (CC BY 4.0, solarsystemscope.com, made from NASA\n"
        'mission images). "0" to "9" grade each cell from darkest to brightest on its\n'
        "planet; letters are kinds of their own, explained in the script. Rows run from\n"
        'the north pole to the south, columns east from 180 degrees west."""\n\n'
        f"STEP = {STEP}  # degrees per character\n\n"
        f"MAPS = {{\n{body}\n}}\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
