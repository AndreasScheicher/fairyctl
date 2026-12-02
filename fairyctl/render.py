"""Draw text and pixel art onto 20x20 pictures for curtain lights.

Pixels on the curtain are a fully bright hue, white, or off; there is no shading.
So everything here is bold pixel art. Bitmaps are lists of strings in which '.'
leaves a pixel untouched and other characters pick a colour from a palette.
"""

from __future__ import annotations

import colorsys
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain

RGB = curtain.RGB

OFF: RGB = (0, 0, 0)
WHITE: RGB = (255, 255, 255)


def hue(degrees: float) -> RGB:
    """A fully saturated, fully bright colour, as the curtain shows them."""
    r, g, b = colorsys.hsv_to_rgb((degrees % 360) / 360, 1.0, 1.0)
    return round(r * 255), round(g * 255), round(b * 255)


def ramp(start: float, end: float, share: float) -> RGB:
    """The hue `share` (0 to 1, clamped) of the way from `start` to `end` degrees.
    Shading comes from hue alone. Streams hold back changes too small to see (see
    fairyctl.streaming), so a slow change through every hue on the way costs little."""
    return hue(start + (end - start) * min(max(share, 0.0), 1.0))


RED = hue(0)
ORANGE = hue(30)
YELLOW = hue(50)
GREEN = hue(120)
CYAN = hue(185)
BLUE = hue(230)


@dataclass(frozen=True)
class Font:
    height: int
    glyphs: Mapping[str, Sequence[str]]
    spacing: int = 1

    def width(self, text: str) -> int:
        if not text:
            return 0
        return sum(len(self._glyph(char)[0]) for char in text) + self.spacing * (len(text) - 1)

    def _glyph(self, char: str) -> Sequence[str]:
        try:
            return self.glyphs[char]
        except KeyError:
            raise ValueError(f"no glyph for {char!r}") from None


# 3x5 pixels: numbers, signs and small icons ("p" person, "w" wind, "d" drop).
SMALL = Font(
    height=5,
    glyphs={
        "0": ["###", "#.#", "#.#", "#.#", "###"],
        "1": [".#.", "##.", ".#.", ".#.", "###"],
        "2": ["###", "..#", "###", "#..", "###"],
        "3": ["###", "..#", ".##", "..#", "###"],
        "4": ["#.#", "#.#", "###", "..#", "..#"],
        "5": ["###", "#..", "###", "..#", "###"],
        "6": ["###", "#..", "###", "#.#", "###"],
        "7": ["###", "..#", "..#", ".#.", ".#."],
        "8": ["###", "#.#", "###", "#.#", "###"],
        "9": ["###", "#.#", "###", "..#", "###"],
        "-": ["...", "...", "###", "...", "..."],
        "+": ["...", ".#.", "###", ".#.", "..."],
        "%": ["#.#", "..#", ".#.", "#..", "#.#"],
        "'": ["#", "#", ".", ".", "."],
        "°": ["##", "##", "..", "..", ".."],
        ":": [".", "#", ".", "#", "."],
        ".": [".", ".", ".", ".", "#"],
        "p": [".#.", "###", ".#.", "#.#", "#.#"],
        "w": [".##", "...", "###", "...", "##."],
        "d": [".#.", ".#.", "###", "###", ".#."],
    },
)

# 4x7 pixels: big numbers for the main value.
BIG = Font(
    height=7,
    glyphs={
        "0": [".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."],
        "1": ["..#.", ".##.", "..#.", "..#.", "..#.", "..#.", ".###"],
        "2": [".##.", "#..#", "...#", "..#.", ".#..", "#...", "####"],
        "3": [".##.", "#..#", "...#", "..#.", "...#", "#..#", ".##."],
        "4": ["..#.", ".##.", "#.#.", "#.#.", "####", "..#.", "..#."],
        "5": ["####", "#...", "###.", "...#", "...#", "#..#", ".##."],
        "6": [".##.", "#...", "###.", "#..#", "#..#", "#..#", ".##."],
        "7": ["####", "...#", "..#.", "..#.", ".#..", ".#..", ".#.."],
        "8": [".##.", "#..#", "#..#", ".##.", "#..#", "#..#", ".##."],
        "9": [".##.", "#..#", "#..#", ".###", "...#", "..#.", ".##."],
        "-": ["..", "..", "..", "##", "..", "..", ".."],
        "'": ["#", "#", ".", ".", ".", ".", "."],
        "°": ["##", "##", "..", "..", "..", "..", ".."],
    },
)


class Canvas:
    """A picture being drawn. Drawing outside the edges is silently clipped."""

    def __init__(
        self, width: int = curtain.CURTAIN_COLUMNS, height: int = curtain.CURTAIN_ROWS
    ) -> None:
        self.width = width
        self.height = height
        self._pixels = [[OFF] * width for _ in range(height)]

    def set(self, x: int, y: int, colour: RGB) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self._pixels[y][x] = colour

    def fill(self, x: int, y: int, width: int, height: int, colour: RGB) -> None:
        for dy in range(height):
            for dx in range(width):
                self.set(x + dx, y + dy, colour)

    def line(self, start: tuple[float, float], end: tuple[float, float], colour: RGB) -> None:
        """A straight line between two points, which needn't be on whole pixels."""
        (x0, y0), (x1, y1) = start, end
        steps = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0)) * 2))
        for i in range(steps + 1):
            f = i / steps
            self.set(round(x0 + (x1 - x0) * f), round(y0 + (y1 - y0) * f), colour)

    def ring(self, cx: float, cy: float, radius: float, colour: RGB) -> None:
        """The pixels within half a pixel of a circle, symmetric even round a centre
        between pixels."""
        for y in range(math.floor(cy - radius - 1), math.ceil(cy + radius + 2)):
            for x in range(math.floor(cx - radius - 1), math.ceil(cx + radius + 2)):
                if abs(math.hypot(x - cx, y - cy) - radius) < 0.5:
                    self.set(x, y, colour)

    def disc(self, cx: float, cy: float, radius: float, colour: RGB) -> None:
        """The pixels whose centres are within `radius` of (cx, cy)."""
        for y in range(math.floor(cy - radius), math.ceil(cy + radius) + 1):
            for x in range(math.floor(cx - radius), math.ceil(cx + radius) + 1):
                if math.hypot(x - cx, y - cy) <= radius:
                    self.set(x, y, colour)

    def bitmap(self, x: int, y: int, rows: Sequence[str], palette: Mapping[str, RGB]) -> None:
        for dy, row in enumerate(rows):
            for dx, char in enumerate(row):
                if char != ".":
                    self.set(x + dx, y + dy, palette[char])

    def text(self, x: int, y: int, text: str, colour: RGB, font: Font = SMALL) -> int:
        """Draw text with its top-left corner at (x, y). Returns the width drawn."""
        cursor = x
        for char in text:
            glyph = font._glyph(char)
            self.bitmap(cursor, y, glyph, {"#": colour})
            cursor += len(glyph[0]) + font.spacing
        return font.width(text)

    def text_right(self, right: int, y: int, text: str, colour: RGB, font: Font = SMALL) -> int:
        """Draw text so that its last column is `right`. Returns its left x."""
        left = right - font.width(text) + 1
        self.text(left, y, text, colour, font)
        return left

    def grid(self) -> list[list[RGB]]:
        return [list(row) for row in self._pixels]


def as_shown(rgb: RGB) -> RGB:
    """The colour the curtain will actually show for `rgb`."""
    byte = curtain.pixel_byte(*rgb)
    if byte == curtain.PIXEL_OFF:
        return OFF
    if byte == curtain.PIXEL_WHITE:
        return WHITE
    return hue(byte * 2)


def preview(grid: curtain.Grid) -> str:
    """The picture as coloured blocks for a terminal with 24-bit colour."""
    lines = []
    for row in grid:
        cells = []
        for rgb in row:
            r, g, b = as_shown(rgb)
            cells.append("  " if (r, g, b) == OFF else f"\x1b[38;2;{r};{g};{b}m██\x1b[0m")
        lines.append("".join(cells) + "│")
    border = "─" * (2 * len(grid[0])) + "┘"
    return "\n".join([*lines, border])
