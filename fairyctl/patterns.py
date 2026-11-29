"""Built-in test pictures for 20x20 curtain lights, as grid[y][x] of (r, g, b)."""

from __future__ import annotations

import colorsys
from collections.abc import Callable

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.drivers.hello_fairy_curtain import CURTAIN_COLUMNS, CURTAIN_ROWS, RGB

OFF: RGB = (0, 0, 0)
RED: RGB = (255, 0, 0)
GREEN: RGB = (0, 255, 0)
BLUE: RGB = (0, 0, 255)


def blank() -> list[list[RGB]]:
    return [[OFF] * CURTAIN_COLUMNS for _ in range(CURTAIN_ROWS)]


def rainbow() -> list[list[RGB]]:
    """A different hue in every column, red on the left."""
    row = [_hue(360 * x / CURTAIN_COLUMNS) for x in range(CURTAIN_COLUMNS)]
    return [list(row) for _ in range(CURTAIN_ROWS)]


def orientation() -> list[list[RGB]]:
    """3x3 blocks in three corners: red top left, green top right, blue bottom left."""
    grid = blank()
    for dy in range(3):
        for dx in range(3):
            grid[dy][dx] = RED
            grid[dy][CURTAIN_COLUMNS - 1 - dx] = GREEN
            grid[CURTAIN_ROWS - 1 - dy][dx] = BLUE
    return grid


def from_text(rows: list[str], colour: RGB) -> list[list[RGB]]:
    """A picture drawn as text: '#' is lit in `colour`, anything else is off."""
    if len(rows) != CURTAIN_ROWS or any(len(row) != CURTAIN_COLUMNS for row in rows):
        raise ValueError(f"text picture must be {CURTAIN_COLUMNS}x{CURTAIN_ROWS} characters")
    return [[colour if char == "#" else OFF for char in row] for row in rows]


BIG_HEART = [
    "....................",
    "....................",
    "....................",
    "....####....####....",
    "...######..######...",
    "..################..",
    "..################..",
    "..################..",
    "...##############...",
    "....############....",
    ".....##########.....",
    "......########......",
    ".......######.......",
    "........####........",
    ".........##.........",
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
]

SMALL_HEART = [
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
    "......##....##......",
    ".....####..####.....",
    ".....##########.....",
    ".....##########.....",
    "......########......",
    ".......######.......",
    "........####........",
    ".........##.........",
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
    "....................",
]


def heartbeat() -> tuple[list[list[RGB]], list[list[RGB]]]:
    """A red heart that grows and shrinks."""
    return from_text(BIG_HEART, RED), from_text(SMALL_HEART, RED)


def checker() -> tuple[list[list[RGB]], list[list[RGB]]]:
    """A red and blue checkerboard whose squares swap colours."""
    first = [
        [RED if (x // 2 + y // 2) % 2 == 0 else BLUE for x in range(CURTAIN_COLUMNS)]
        for y in range(CURTAIN_ROWS)
    ]
    second = [[BLUE if rgb == RED else RED for rgb in row] for row in first]
    return first, second


def solid(colour: RGB) -> list[list[RGB]]:
    return [[colour] * CURTAIN_COLUMNS for _ in range(CURTAIN_ROWS)]


def rgb3() -> tuple[list[list[RGB]], ...]:
    """Three solid frames: red, green, blue. Showed that the light plays more than two."""
    return solid(RED), solid(GREEN), solid(BLUE)


def count(frames: int = 8) -> tuple[list[list[RGB]], ...]:
    """Frames showing 1, 2, 3, ... in big digits, each in its own colour.

    Played as an animation, it shows how many frames the light really cycles through.
    That is how the limit of 8 was found.
    """
    limit = curtain.ANIMATION_SLOTS
    if not 2 <= frames <= limit:
        raise ValueError(f"frames must be between 2 and {limit}, got {frames}")
    pictures = []
    for number in range(1, frames + 1):
        canvas = render.Canvas()
        text = str(number)
        left = (CURTAIN_COLUMNS - render.BIG.width(text)) // 2
        top = (CURTAIN_ROWS - render.BIG.height) // 2
        canvas.text(left, top, text, _hue(number * 137.5), render.BIG)  # golden-angle hues
        pictures.append(canvas.grid())
    return tuple(pictures)


def _hue(degrees: float) -> RGB:
    r, g, b = colorsys.hsv_to_rgb(degrees / 360, 1.0, 1.0)
    return round(r * 255), round(g * 255), round(b * 255)


PATTERNS: dict[str, Callable[[], list[list[RGB]]]] = {
    "orientation": orientation,
    "rainbow": rainbow,
}

ANIMATIONS: dict[str, Callable[[], tuple[list[list[RGB]], ...]]] = {
    "checker": checker,
    "count": count,
    "heartbeat": heartbeat,
    "rgb3": rgb3,
}
