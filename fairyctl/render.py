"""Draw text and pixel art onto 20x20 pictures for curtain lights.

Pixels on the curtain are a fully bright hue, white, or off; there is no shading.
So everything here is bold pixel art. Bitmaps are lists of strings in which '.'
leaves a pixel untouched and other characters pick a colour from a palette.
"""

from __future__ import annotations

import colorsys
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


def between(start: float, end: float, share: float, steps: int) -> RGB:
    """A hue `share` (0 to 1, clamped) of the way from `start` to `end` degrees, in
    `steps` even steps. Shading comes from hue alone, and the steps keep it coarse
    enough that a slow change moves few pixels from one frame to the next."""
    step = round(min(max(share, 0.0), 1.0) * (steps - 1))
    return hue(start + (end - start) * step / (steps - 1))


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
        "%": ["#.#", "..#", ".#.", "#..", "#.#"],
        "'": ["#", "#", ".", ".", "."],
        "°": ["##", "##", "..", "..", ".."],
        ":": [".", "#", ".", "#", "."],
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
