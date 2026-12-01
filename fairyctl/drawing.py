"""Drawings made in the web app's editor: a JSON format that is easy to read and review.

    {
      "name": "Heart",
      "by": "someone",                      (optional credit)
      "speed": 40,                          (percent, for animations)
      "palette": {"r": 0, "w": "white"},    (hue in degrees, or "white")
      "frames": [["....rr....", ...], ...]  (1 to 8 frames of 20 rows of 20 letters)
    }

A "." is off, and every other letter is a colour from the palette. Colours are the
ones a curtain pixel can show: 180 hues in steps of 2 degrees, white, or off.
Drawings live in fairyctl/drawings/ (the public library) and in the config folder's
drawings/ (private, for the CLI only).
"""

from __future__ import annotations

import json
import re
import string
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain

SIZE = 20
OFF = "."
WHITE = "white"
HUE_STEP = 2  # degrees per pixel hue
HUES = 360 // HUE_STEP
NAME_LIMIT = 40
LIBRARY = Path(__file__).resolve().parent / "drawings"

# Readable letters for the colours people use most; any others get spare letters.
NAMED = {0: "r", 30: "o", 50: "y", 60: "y", 120: "g", 180: "c", 230: "b", 280: "p", 320: "m"}
SPARE = [
    c for c in string.ascii_lowercase + string.ascii_uppercase + string.digits if c not in "w"
] + [chr(code) for code in range(0xC0, 0x180)]  # Latin letters, once ASCII runs out

# A pixel as the light stores it: a hue byte (degrees / 2), white or off.
Pixel = int
PIXEL_WHITE = curtain.PIXEL_WHITE
PIXEL_OFF = curtain.PIXEL_OFF


class DrawingError(ValueError):
    """A drawing that doesn't follow the format."""


@dataclass(frozen=True)
class Drawing:
    name: str
    frames: tuple[tuple[Pixel, ...], ...]  # 400 pixels each, row by row from the top left
    speed: int = 40
    by: str = ""

    def __post_init__(self) -> None:
        name = self.name.strip()
        if not 1 <= len(name) <= NAME_LIMIT:
            raise DrawingError(f"name must be 1 to {NAME_LIMIT} characters")
        if not 1 <= len(self.frames) <= curtain.ANIMATION_SLOTS:
            raise DrawingError(f"a drawing has 1 to {curtain.ANIMATION_SLOTS} frames")
        if not 0 <= self.speed <= 100:
            raise DrawingError("speed must be between 0 and 100")
        if len(self.by) > NAME_LIMIT:
            raise DrawingError(f"`by` must be at most {NAME_LIMIT} characters")
        for frame in self.frames:
            if len(frame) != SIZE * SIZE:
                raise DrawingError(f"every frame needs {SIZE * SIZE} pixels")
            if any(not _valid_pixel(p) for p in frame):
                raise DrawingError("pixels are hue bytes 0-179, white or off")

    @property
    def slug(self) -> str:
        """The name as a file name: lower case, words joined by dashes."""
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-") or "drawing"

    def grids(self) -> list[curtain.Grid]:
        """The frames as RGB pictures for the curtain."""
        return [
            [[_rgb(frame[y * SIZE + x]) for x in range(SIZE)] for y in range(SIZE)]
            for frame in self.frames
        ]

    def to_json(self) -> dict[str, Any]:
        used = {p for frame in self.frames for p in frame}
        letters = {p: letter for p, letter in _letters(used).items() if p in used}
        data: dict[str, Any] = {"name": self.name.strip()}
        if self.by:
            data["by"] = self.by
        data["speed"] = self.speed
        data["palette"] = {
            letter: WHITE if pixel == PIXEL_WHITE else pixel * HUE_STEP
            for pixel, letter in sorted(letters.items())
            if pixel != PIXEL_OFF
        }
        data["frames"] = [
            ["".join(letters[frame[y * SIZE + x]] for x in range(SIZE)) for y in range(SIZE)]
            for frame in self.frames
        ]
        return data

    def dumps(self) -> str:
        """Pretty JSON with one row per line, so a diff shows what changed."""
        return json.dumps(self.to_json(), indent=2, ensure_ascii=False) + "\n"


def from_json(data: Any) -> Drawing:
    """Read and check a drawing. Raises DrawingError for anything off format."""
    if not isinstance(data, dict):
        raise DrawingError("a drawing is a JSON object")
    try:
        palette = data.get("palette", {})
        if not isinstance(palette, dict):
            raise DrawingError("palette must be an object")
        pixels = {OFF: PIXEL_OFF}
        for letter, value in palette.items():
            if len(letter) != 1 or letter == OFF:
                raise DrawingError(f"palette letter {letter!r} must be one character, not '.'")
            pixels[letter] = _pixel(value)
        frames = []
        for rows in data["frames"]:
            if len(rows) != SIZE or any(len(row) != SIZE for row in rows):
                raise DrawingError(f"every frame is {SIZE} rows of {SIZE} letters")
            if unknown := set("".join(rows)) - pixels.keys():
                raise DrawingError(f"letters not in the palette: {''.join(sorted(unknown))}")
            frames.append(tuple(pixels[letter] for row in rows for letter in row))
        return Drawing(
            name=str(data["name"]),
            frames=tuple(frames),
            speed=int(data.get("speed", 40)),
            by=str(data.get("by", "")),
        )
    except KeyError as exc:
        raise DrawingError(f"missing {exc}") from None
    except (TypeError, ValueError) as exc:
        if isinstance(exc, DrawingError):
            raise
        raise DrawingError(f"not a drawing: {exc}") from None


def loads(text: str) -> Drawing:
    try:
        return from_json(json.loads(text))
    except json.JSONDecodeError as exc:
        raise DrawingError(f"not valid JSON: {exc.msg}") from None


def load_folder(folder: Path) -> dict[str, Drawing]:
    """Every *.json drawing in a folder, by file name (without .json)."""
    if not folder.is_dir():
        return {}
    return {
        path.stem: loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))
    }


def _valid_pixel(pixel: Pixel) -> bool:
    return isinstance(pixel, int) and (0 <= pixel < HUES or pixel in (PIXEL_WHITE, PIXEL_OFF))


def _pixel(value: Any) -> Pixel:
    if value == WHITE:
        return PIXEL_WHITE
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < 360:
        raise DrawingError(f"a colour is a hue 0-358 in degrees or 'white', got {value!r}")
    if value % HUE_STEP:
        raise DrawingError(f"hues go in steps of {HUE_STEP} degrees, got {value}")
    return value // HUE_STEP


def _rgb(pixel: Pixel) -> render.RGB:
    if pixel == PIXEL_OFF:
        return render.OFF
    if pixel == PIXEL_WHITE:
        return render.WHITE
    return render.hue(pixel * HUE_STEP)


def _letters(pixels: set[Pixel]) -> dict[Pixel, str]:
    letters = {PIXEL_OFF: OFF, PIXEL_WHITE: "w"}
    used = set(letters.values())
    spare = iter(SPARE)
    for pixel in sorted(p for p in pixels if p < HUES):
        letter = NAMED.get(pixel * HUE_STEP)
        if letter is None or letter in used:
            letter = next(c for c in spare if c not in used and c not in NAMED.values())
        letters[pixel] = letter
        used.add(letter)
    return letters


def from_issue(body: str) -> Drawing:
    """The drawing in a "Drawing for the library" issue, with its optional credit."""
    found = re.search(r"```(?:json)?\s*\n(.*?)\n```", body, re.DOTALL)
    if not found:
        raise DrawingError("the issue has no drawing in a ```json block")
    art = loads(found.group(1))
    credit = re.search(r"^### Credit\s*\n+(.+?)\s*$", body, re.MULTILINE)
    by = credit.group(1).strip() if credit else ""
    if by == "_No response_":
        by = ""
    return Drawing(art.name, art.frames, art.speed, by)
