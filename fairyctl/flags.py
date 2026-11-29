"""Tiny country flags, 5x3 pixels, to show which place a picture is about.

The curtain can't show black, so flags with a black stripe (Germany, Belgium) are
left out. To add one, draw it with the letters in PALETTE.
"""

from __future__ import annotations

from fairyctl.render import BLUE, GREEN, RED, RGB, WHITE, YELLOW

WIDTH = 5
HEIGHT = 3

PALETTE: dict[str, RGB] = {"r": RED, "w": WHITE, "g": GREEN, "y": YELLOW, "b": BLUE}

FLAGS: dict[str, tuple[str, ...]] = {
    "at": ("rrrrr", "wwwww", "rrrrr"),
    "br": ("ggygg", "gybyg", "ggygg"),  # the yellow diamond with the blue globe
    "fr": ("bbwrr", "bbwrr", "bbwrr"),
    "is": ("brbbb", "rrrrr", "brbbb"),  # the red Nordic cross; too small for its white edge
    "it": ("ggwrr", "ggwrr", "ggwrr"),
    "nl": ("rrrrr", "wwwww", "bbbbb"),
}


def flag(code: str) -> tuple[str, ...]:
    try:
        return FLAGS[code.lower()]
    except KeyError:
        known = ", ".join(sorted(FLAGS))
        raise ValueError(f"no flag for {code!r}; known flags: {known}") from None
