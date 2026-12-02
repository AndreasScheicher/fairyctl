"""Nuclear physics by chance: radioactive decay and a fission chain reaction.

Both are simulations in which every nucleus rolls its own dice, so they're
generators of frames seeded by a random.Random, never the same twice.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
NUCLEUS = hue(120)


# Radioactive decay -----------------------------------------------------------------
#
# Each atom has the same chance of decaying in every frame, whatever has happened
# before, so nobody can say when one will go. Yet half of them are gone after one
# half-life, half the rest after the next, and so on: the count falls exponentially.

ATOM_ROWS = 14  # rows of atoms; the graph is below
HALF_LIFE = 32  # frames
COLUMN_FRAMES = HALF_LIFE // 4  # the graph's columns: four per half-life
GRAPH_ROWS = SIZE - ATOM_ROWS - 1
HOLD = 40  # frames to show the finished graph before starting again


def decay(rng: random.Random) -> Frames:
    """Radioactive decay: atoms (green) decay at random, each flashing white and
    vanishing, with a half-life of about 3 seconds. Below, the share left over
    time (yellow) follows the exponential curve (white), halving every four columns
    (marked in blue)."""
    chance = 1 - 0.5 ** (1 / HALF_LIFE)  # of decaying in any one frame
    while True:
        since = [[None] * SIZE for _ in range(ATOM_ROWS)]  # frames since each decayed
        left = SIZE * ATOM_ROWS
        counts = [left]
        for frame in range(SIZE * COLUMN_FRAMES + HOLD):
            if frame < (SIZE - 1) * COLUMN_FRAMES:
                for row in since:
                    for x, gone in enumerate(row):
                        if gone is not None:
                            row[x] = gone + 1
                        elif rng.random() < chance:
                            row[x] = 0
                            left -= 1
                if (frame + 1) % COLUMN_FRAMES == 0:
                    counts.append(left)
            yield _decay_frame(since, counts)


def _decay_frame(since: list[list[int | None]], counts: list[int]) -> curtain.Grid:
    canvas = render.Canvas()
    for y, row in enumerate(since):
        for x, gone in enumerate(row):
            colour = NUCLEUS if gone is None else (WHITE if gone < 2 else OFF)
            canvas.set(x, y, colour)
    for x in range(4, SIZE, 4):
        canvas.set(x, ATOM_ROWS, hue(230))  # each half-life
    whole = counts[0]
    for x in range(SIZE):
        expected = 0.5 ** (x / 4)
        canvas.set(x, SIZE - 1 - round(expected * (GRAPH_ROWS - 1)), WHITE)
    for x, count in enumerate(counts[:SIZE]):
        canvas.set(x, SIZE - 1 - round(count / whole * (GRAPH_ROWS - 1)), hue(50))
    return canvas.grid()


# Chain reaction --------------------------------------------------------------------
#
# A neutron that hits a uranium nucleus splits it, and the split sets free two or
# three more neutrons, which fly off and may split more. Too few nuclei in reach and
# most neutrons escape, so it fizzles out (subcritical); enough and each split leads
# to more than one more, so it runs away (supercritical).

DENSITIES = (0.04, 0.3)  # nuclei per pixel: subcritical, then supercritical
NEUTRON_SPEED = 0.5  # pixels per frame
FLASH = (WHITE, hue(55), hue(30))  # a split, frame by frame
PRODUCTS = hue(0)  # what's left of a split nucleus
PAUSE = 30  # frames between runs


CHAIN_KNOBS = (
    Knob(
        "density",
        "Uranium nuclei",
        2,
        50,
        1,
        "% of pixels",
        hint="Packed sparsely, most neutrons escape; past a critical density each split "
        "leads to more than one more, and it runs away. Here that's about 8 to 10%.",
        auto=f"{DENSITIES[0]:.0%}, then {DENSITIES[1]:.0%}, in turn",
    ),
)


def chain_reaction(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """A fission chain reaction: a neutron (white) splits a uranium nucleus (green)
    in a flash, setting free two or three more neutrons that may split others; what's
    left of each split nucleus stays red. With few nuclei most neutrons escape and it
    fizzles out; packed closer, every split leads to more and it runs away. A turn of
    the density starts a new run."""
    knobs = knobs or Settings()
    run = 0
    while True:
        yield from _chain_run(rng, DENSITIES[run % len(DENSITIES)], knobs)
        run += 1


def _chain_run(rng: random.Random, auto: float, knobs: Settings | None = None) -> Frames:
    """One run with a share `auto` of the pixels holding a nucleus (unless the density
    knob, in percent, is turned), until it's over or the density is turned."""
    knobs = knobs or Settings()
    density = knobs("density", 100 * auto)
    nuclei = {(x, y) for y in range(SIZE) for x in range(SIZE) if rng.random() < density / 100}
    split: dict[tuple[int, int], int] = {}  # frames since each split
    neutrons = [[-0.5, (SIZE - 1) / 2, NEUTRON_SPEED, 0.0]]
    quiet = 0
    while quiet < PAUSE and knobs("density", 100 * auto) == density:
        moved = []
        for x, y, vx, vy in neutrons:
            x, y = x + vx, y + vy
            spot = (round(x), round(y))
            if spot in nuclei:
                nuclei.discard(spot)
                split[spot] = 0
                for _ in range(rng.choice((2, 3))):
                    a = rng.uniform(0, math.tau)
                    moved.append([x, y, NEUTRON_SPEED * math.cos(a), NEUTRON_SPEED * math.sin(a)])
            elif -1 <= x <= SIZE and -1 <= y <= SIZE:
                moved.append([x, y, vx, vy])
        neutrons = moved
        quiet = quiet + 1 if not neutrons else 0
        canvas = render.Canvas()
        for x, y in nuclei:
            canvas.set(x, y, NUCLEUS)
        for spot, age in split.items():
            canvas.set(*spot, FLASH[age] if age < len(FLASH) else PRODUCTS)
            split[spot] = age + 1
        for x, y, _, _ in neutrons:
            canvas.set(round(x), round(y), WHITE)
        yield canvas.grid()
