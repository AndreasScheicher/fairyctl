"""Built-in test pictures for 20x20 curtain lights, as grid[y][x] of (r, g, b)."""

from __future__ import annotations

import colorsys
from collections.abc import Callable

from fairyctl.drivers.hello_fairy import CURTAIN_COLUMNS, CURTAIN_ROWS, RGB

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


def _hue(degrees: float) -> RGB:
    r, g, b = colorsys.hsv_to_rgb(degrees / 360, 1.0, 1.0)
    return round(r * 255), round(g * 255), round(b * 255)


PATTERNS: dict[str, Callable[[], list[list[RGB]]]] = {
    "orientation": orientation,
    "rainbow": rainbow,
}
