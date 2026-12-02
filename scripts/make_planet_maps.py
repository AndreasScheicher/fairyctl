"""Write fairyctl/scenes/planet_maps.py: small maps of the other planets.

Shrinks Solar System Scope's planet textures (CC BY 4.0, solarsystemscope.com,
made from NASA mission images) to one character per 3 x 3 degrees, and sorts each
cell into a few kinds by how bright and how colourful it is. The scenes choose a
colour for each kind (see fairyctl/scenes/planets.py), as the curtain can only
show full hues and white.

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
# saturation 0-1) and its latitude -> its kind.
Classify = Callable[[float, float, float], str]


def _mercury(rank: float, sat: float, lat: float) -> str:
    return "d" if rank < 0.35 else "b" if rank > 0.85 else "m"  # dark, middling, bright


def _venus(rank: float, sat: float, lat: float) -> str:
    return "d" if rank < 0.3 else "l"  # darker swirls in the clouds, and the rest


def _mars(rank: float, sat: float, lat: float) -> str:
    if sat < 0.3 and rank > 0.9:
        return "i"  # the polar caps
    return "d" if rank < 0.3 else "r"  # dark ground (Syrtis Major and friends), red dust


def _jupiter(rank: float, sat: float, lat: float) -> str:
    if sat > 0.28 and -26 < lat < -18:
        return "s"  # the Great Red Spot, alone in its pale zone
    if sat < 0.12:
        return "z" if rank > 0.45 else "p"  # pale zones, grey polar haze
    return "b" if rank < 0.4 else "o"  # dark belts, orange


def _saturn(rank: float, sat: float, lat: float) -> str:
    return "a" if rank < 0.25 else "b" if rank < 0.6 else "c" if rank < 0.85 else "d"


def _uranus(rank: float, sat: float, lat: float) -> str:
    return "l" if rank > 0.45 else "d"  # the bright polar collar, the darker rest


def _neptune(rank: float, sat: float, lat: float) -> str:
    if rank > 0.995:
        return "c"  # bright clouds
    return "d" if rank < 0.35 else "m" if rank < 0.75 else "l"


PLANETS: dict[str, tuple[str, Classify]] = {
    "mercury": ("2k_mercury.jpg", _mercury),
    "venus": ("2k_venus_atmosphere.jpg", _venus),
    "mars": ("2k_mars.jpg", _mars),
    "jupiter": ("2k_jupiter.jpg", _jupiter),
    "saturn": ("2k_saturn.jpg", _saturn),
    "uranus": ("2k_uranus.jpg", _uranus),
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


def classify(image: Image.Image, kind: Classify) -> list[str]:
    small = image.convert("RGB").resize((COLUMNS, ROWS), Image.Resampling.BOX)
    cells = [small.getpixel((x, y)) for y in range(ROWS) for x in range(COLUMNS)]
    lums = sorted(_luminance(c) for c in cells)
    kinds = []
    for i, (r, g, b) in enumerate(cells):
        rank = bisect.bisect_left(lums, _luminance((r, g, b))) / len(lums)
        _, sat, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        lat = 90 - STEP * (i // COLUMNS + 0.5)
        kinds.append(kind(rank, sat, lat))
    return ["".join(kinds[y * COLUMNS : (y + 1) * COLUMNS]) for y in range(ROWS)]


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    blocks = []
    for name, (texture, kind) in PLANETS.items():
        rows = classify(load(texture, folder), kind)
        lines = "\n".join(f'        "{row}",' for row in rows)
        blocks.append(f'    "{name}": (\n{lines}\n    ),')
    body = "\n".join(blocks)
    OUT.write_text(
        '"""The planets at 3 x 3 degrees, written by scripts/make_planet_maps.py from\n'
        "Solar System Scope's textures (CC BY 4.0, solarsystemscope.com, made from NASA\n"
        "mission images). Each character is a kind of ground or cloud, explained in the\n"
        "script. Rows run from the north pole to the south, columns east from 180\n"
        'degrees west."""\n\n'
        f"STEP = {STEP}  # degrees per character\n\n"
        f"MAPS = {{\n{body}\n}}\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
