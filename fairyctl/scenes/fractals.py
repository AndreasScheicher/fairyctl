"""Fractals, live: three different ways that endless detail comes out of a simple rule.

- Julia morph: iterate z -> z^2 + c. As c glides between famous values, the Julia
  set changes from a rabbit to a basilica, an airplane, spirals and a dendrite.
- Newton's fractal: Newton's method finding the roots of a cubic. The borders
  between the regions that end on each root are fractal; the roots drift, and the
  picture drifts with them.
- The chaos game: jump halfway (or a third of the way) towards a random corner,
  again and again. Out of pure chance comes a Sierpinski triangle, a carpet, a
  pentaflake or a snowflake.
"""

from __future__ import annotations

import cmath
import contextlib
import math
import random
from collections.abc import Callable, Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


def _plane(width: float, centre: complex = 0j) -> list[complex]:
    """The middle of every pixel, row by row, for a view `width` across."""
    return [
        centre + complex(px - (SIZE - 1) / 2, py - (SIZE - 1) / 2) * width / SIZE
        for py in range(SIZE)
        for px in range(SIZE)
    ]


def _rows(pixels: list[RGB]) -> curtain.Grid:
    return [pixels[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]


ESCAPE = 256.0  # |z|^2 beyond which an orbit has escaped: far, so the count is smooth


def escape_time(z: complex, c: complex, steps: int) -> float | None:
    """How many steps of z -> z^2 + c it takes z to escape, smoothed to a fraction
    so that it changes continuously from one point to the next (the "normalized
    iteration count"); None if it hasn't escaped after `steps`."""
    for n in range(steps):
        z = z * z + c
        size = z.real * z.real + z.imag * z.imag
        if size > ESCAPE:
            return n + 1 - math.log2(math.log(size) / 2 / math.log(2))
    return None


def cycle(start: float, per_step: float, steps: float) -> RGB:
    """The hue `steps` escape steps round a colour wheel from `start` degrees, at
    `per_step` degrees a step. Every hue the light has: a stream sends the slight
    changes a glide makes only when there's room (see fairyctl.streaming)."""
    return hue(start + per_step * steps)


# Julia morph ---------------------------------------------------------------------------

JULIA_WIDTH = 3.2
JULIA_STEPS = 60  # iterations before a point counts as inside
JULIA_HUE = 230  # degrees: blue for the points that escape soonest, then round
JULIA_TURN = 30  # degrees round the colour wheel per escape step
JULIA_FAR = 2  # points escaping this fast stay dark, so the set stands out
# Famous values of c, each with a Julia set of its own character.
JULIA_STOPS = (
    complex(-0.123, 0.745),  # Douady's rabbit: three ears round every hole
    complex(-0.391, -0.587),  # a Siegel disk: an orbit turning round and round
    complex(-0.75, 0.0),  # San Marco: the basilica and its reflection
    complex(-1.755, 0.0),  # the airplane
    complex(-0.8, 0.156),  # a spiral
    complex(0.285, 0.01),  # a pair of seahorse spirals
    complex(0.0, 1.0),  # the dendrite: all branches, no inside at all
)
JULIA_GLIDE = 120  # frames from one stop to the next
JULIA_PAUSE = 50  # frames at each


def julia_frame(c: complex, width: float = JULIA_WIDTH) -> curtain.Grid:
    """The filled Julia set of z^2 + c: dark where the orbit stays bounded, and
    outside it colours running round the wheel by how many steps it takes to
    escape, closer and closer to the set; the far field, escaping at once, stays
    dark too."""
    pixels = []
    for z in _plane(width):
        n = escape_time(z, c, JULIA_STEPS)
        far = n is None or n < JULIA_FAR
        pixels.append(OFF if far else cycle(JULIA_HUE, JULIA_TURN, n))
    return _rows(pixels)


def julia(rng: random.Random) -> Callable[[float], curtain.Grid]:
    """Julia sets for c gliding from one famous value to the next, pausing at each.
    In between, as c leaves the Mandelbrot set, the set crumbles into dust and
    gathers again. The picture at any step, fractions too, so a stream can draw as
    many frames as the light can take."""
    stops = list(JULIA_STOPS)
    rng.shuffle(stops)
    leg = JULIA_PAUSE + JULIA_GLIDE - 1  # steps from one stop to the next
    drawn: dict[complex, curtain.Grid] = {}  # the last one, so a pause is one picture

    def at(step: float) -> curtain.Grid:
        number, into = divmod(step, leg)
        here = stops[int(number) % len(stops)]
        there = stops[(int(number) + 1) % len(stops)]
        glided = max(into - JULIA_PAUSE + 1, 0) / JULIA_GLIDE
        c = here + (there - here) * (1 - math.cos(math.pi * glided)) / 2
        if c not in drawn:
            drawn.clear()
            drawn[c] = julia_frame(c)
        return drawn[c]

    return at


# Newton's fractal ----------------------------------------------------------------------

NEWTON_WIDTH = 3.0
NEWTON_STEPS = 24
ROOT_HUES = (0, 120, 220)
NEWTON_DRIFT = 0.006  # radians per frame of each root's own little circle
NEWTON_CLOSE = 0.05  # this near a root counts as landed on it
NEWTON_BAND, NEWTON_SHADE = 3, 30  # steps per band, and degrees its shade turns


def newton_roots(t: float) -> tuple[complex, complex, complex]:
    """The cubic's roots at time t: the cube roots of 1, each circling on its own."""
    return tuple(
        cmath.exp(2j * math.pi * k / 3) + 0.35 * cmath.exp(1j * (t * (k + 1) + 2 * k))
        for k in range(3)
    )


def newton_steps(n: int, near: float) -> float:
    """Steps to land on a root, counted smoothly: Newton's method squares the
    distance each step, so how far below NEWTON_CLOSE the last one fell says how
    much of that step was needed. Runs from n (just below it squared) to n + 1."""
    return n + 1 - math.log2(math.log(max(near, 1e-300)) / math.log(NEWTON_CLOSE))


def newton_frame(roots: tuple[complex, complex, complex]) -> curtain.Grid:
    """Each pixel is a starting guess for Newton's method on (z - a)(z - b)(z - c).
    It takes the colour of the root it lands on, shaded in bands by how many steps
    it took (counted smoothly, see newton_steps). Where the colours meet, every
    colour meets."""
    a, b, c = roots
    pixels = []
    for z in _plane(NEWTON_WIDTH):
        colour = OFF
        for n in range(NEWTON_STEPS):
            # Newton's step for a product of factors: f/f' = 1 / sum(1 / (z - root))
            with contextlib.suppress(ZeroDivisionError):
                z -= 1 / (1 / (z - a) + 1 / (z - b) + 1 / (z - c))
            near = [abs(z - root) for root in roots]
            closest = min(range(3), key=near.__getitem__)
            if near[closest] < NEWTON_CLOSE:
                band = newton_steps(n, near[closest]) / NEWTON_BAND % 2  # 0 to 2
                colour = hue(ROOT_HUES[closest] + NEWTON_SHADE * (1 - abs(band - 1)))
                break
        pixels.append(colour)
    grid = _rows(pixels)
    for root in roots:  # the roots themselves, in white
        x, y = (
            round(root.real * SIZE / NEWTON_WIDTH + (SIZE - 1) / 2),
            round(root.imag * SIZE / NEWTON_WIDTH + (SIZE - 1) / 2),
        )
        if 0 <= x < SIZE and 0 <= y < SIZE:
            grid[y][x] = WHITE
    return grid


def newton(rng: random.Random) -> Frames:
    """Newton's fractal for a cubic whose three roots (white) drift slowly."""
    t = rng.uniform(0, 100)
    while True:
        yield newton_frame(newton_roots(t))
        t += NEWTON_DRIFT


# The chaos game ------------------------------------------------------------------------


def _polygon(corners: int, radius: float = 9.6, turn: float = -math.pi / 2) -> list[complex]:
    return [
        complex(9.5, 9.5) + radius * cmath.exp(1j * (turn + 2 * math.pi * k / corners))
        for k in range(corners)
    ]


# (name, the points to jump towards, the share of the way to jump)
GAMES = (
    ("triangle", [complex(9.5, 0.2), complex(0.2, 19), complex(18.8, 19)], 0.5),
    (
        "carpet",
        [complex(x, y) for x in (0, 9.5, 19) for y in (0, 9.5, 19) if (x, y) != (9.5, 9.5)],
        2 / 3,
    ),  # fmt: skip
    ("pentaflake", _polygon(5), 0.618),
    ("snowflake", [*_polygon(6), complex(9.5, 9.5)], 2 / 3),
)
CHAOS_FRAMES = 500  # frames per shape
CHAOS_HOLD = 40
CHAOS_WARM_UP = 10  # the first jumps aren't on the shape yet: don't draw them


CHAOS_KNOBS = (
    Knob(
        "jump",
        "Share of the way to jump",
        0.3,
        0.9,
        0.01,
        hint="Each shape has its own share (a half for the triangle): the copies of the "
        "whole then just touch. Shorter and they fall apart into dust; longer and they "
        "overlap into a blur.",
        auto="each shape's own",
    ),
)


def chaos_game(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """The chaos game: a white point jumps towards a corner picked at random, and
    leaves a dot in that corner's colour where it lands. Slowly at first, then
    faster, a fractal appears out of the noise, every part a copy of the whole. A
    turn of the jump clears the picture and starts the shape again."""
    knobs = knobs or Settings()
    order = list(range(len(GAMES)))
    rng.shuffle(order)
    while True:
        for index in order:
            _, corners, auto = GAMES[index]
            share = knobs("jump", auto)
            colours = [hue(360 * k / len(corners)) for k in range(len(corners))]
            grid = [[OFF] * SIZE for _ in range(SIZE)]
            z = complex(rng.uniform(0, 19), rng.uniform(0, 19))
            jumped = 0
            for frame in range(CHAOS_FRAMES):
                if knobs("jump", auto) != share:  # turned, or back to auto
                    share = knobs("jump", auto)
                    grid = [[OFF] * SIZE for _ in range(SIZE)]
                    jumped = 0
                for _ in range(1 + frame // 60):  # faster and faster
                    k = rng.randrange(len(corners))
                    z += (corners[k] - z) * share
                    jumped += 1
                    if jumped > CHAOS_WARM_UP:
                        grid[round(z.imag)][round(z.real)] = colours[k]
                shown = [row[:] for row in grid]
                shown[round(z.imag)][round(z.real)] = WHITE
                yield shown
            for _ in range(CHAOS_HOLD):
                yield grid
