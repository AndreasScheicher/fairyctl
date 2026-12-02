"""Chaos, live: the Burning Ship, the logistic map and strange attractors.

- The Burning Ship: the Mandelbrot set's odd cousin, z -> (|Re z| + i|Im z|)^2 + c.
  A dive into the armada of little ships along its mast, in the colours of fire.
- The logistic map x -> r x (1 - x), the simplest road to chaos: its bifurcation
  diagram drawn column by column with the live orbit hopping in white, and Markus
  and Lyapunov's fractal, which drives it with two values of r in turn.
- Clifford attractors: a cloud of points hopping by a pair of sine rules, drawn as a
  glowing density while the rules' four numbers drift.

Colours change smoothly through every hue: a stream sends the slight changes only
when there's room (see fairyctl.streaming).
"""

from __future__ import annotations

import bisect
import math
import random
from collections.abc import Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, ramp

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


# The Burning Ship ----------------------------------------------------------------------

SHIP_STEPS = 100
SHIP_START = (complex(-0.45, -0.5), 3.6)  # (centre, width): the whole ship
SHIP_TARGETS = (  # little ships in the armada along the mast
    complex(-1.762, -0.028),
    complex(-1.765, -0.015),
)
SHIP_DEEPEST = 0.05  # width at which the dive starts again
SHIP_ZOOM = 1.02  # per frame
SHIP_HOLD = 40  # frames at the deepest
SHIP_DARK = 0.3  # the share of escaping pixels, the quickest, left dark as sky


def ship_escape(c: complex, steps: int = SHIP_STEPS) -> float | None:
    """Smooth escape time of the Burning Ship's rule from 0, None if it stays."""
    x = y = 0.0
    for n in range(steps):
        x, y = x * x - y * y + c.real, 2 * abs(x * y) + c.imag
        size = x * x + y * y
        if size > 256:
            return n + 1 - math.log2(math.log(size) / 2 / math.log(2))
    return None


def ship_frame(centre: complex, width: float) -> curtain.Grid:
    """The Burning Ship `width` across round `centre`, the right way up: black
    where the orbit stays, and round it fire, from deep red where points escape
    quickly to yellow close to the ship. The scale fits each view (by rank, not
    by count), so the flames burn as brightly at every depth; the quickest third
    stays dark."""
    times = [
        ship_escape(centre + complex(px - 9.5, py - 9.5) * width / SIZE)
        for py in range(SIZE)
        for px in range(SIZE)
    ]
    escaped = sorted(math.log(n + 1) for n in times if n is not None)
    pixels = []
    for n in times:
        if n is None:
            pixels.append(OFF)
            continue
        rank = bisect.bisect_left(escaped, math.log(n + 1)) / len(escaped)
        share = (rank - SHIP_DARK) / (1 - SHIP_DARK)
        pixels.append(OFF if share < 0 else ramp(0, 58, share))
    return [pixels[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]


def burning_ship(rng: random.Random) -> Frames:
    """Dives from the whole ship towards little ships in its armada, the view
    gliding over as it zooms, so the target comes to the middle as it grows."""
    start, start_width = SHIP_START
    while True:
        target = rng.choice(SHIP_TARGETS)
        width = start_width
        while width > SHIP_DEEPEST:
            glide = min(math.log(start_width / width) / math.log(start_width / 0.4), 1.0)
            yield ship_frame(start + (target - start) * (3 - 2 * glide) * glide * glide, width)
            width /= SHIP_ZOOM
        deepest = ship_frame(target, width)
        for _ in range(SHIP_HOLD):
            yield deepest


# The logistic map -----------------------------------------------------------------------

BIFURCATION_VIEWS = (  # ranges of r: the whole road to chaos, then two close-ups
    (2.8, 4.0),
    (3.44, 3.98),
    (3.82, 3.87),  # the window of period 3 and its own doublings
)
BIFURCATION_POINTS = 200  # iterates plotted per column, after settling
BIFURCATION_COLUMN = 4  # frames per column
BIFURCATION_HOLD = 60
BIFURCATION_RARE = 0.02  # share of an orbit's points a pixel needs to light


def lyapunov_exponent(
    rs: list[float], x: float = 0.5, settle: int = 120, count: int = 240
) -> float:
    """How fast nearby orbits part, driving the map with the values in `rs` in
    turn: below zero the orbit settles to a cycle, above zero it's chaos."""
    for k in range(settle):
        x = rs[k % len(rs)] * x * (1 - x)
    total = 0.0
    for k in range(count):
        r = rs[k % len(rs)]
        x = r * x * (1 - x)
        total += math.log(max(abs(r * (1 - 2 * x)), 1e-12))
    return total / count


def orbit(
    r: float, x: float = 0.5, settle: int = 300, count: int = BIFURCATION_POINTS
) -> list[float]:
    for _ in range(settle):
        x = r * x * (1 - x)
    points = []
    for _ in range(count):
        x = r * x * (1 - x)
        points.append(x)
    return points


def bifurcation(rng: random.Random) -> Frames:
    """The bifurcation diagram drawn column by column: each column one r, its
    orbit's points after settling. Settled cycles are blue-green; in chaos the
    colour runs from violet where the orbit rarely goes to pink where it crowds,
    and the bands where it crowds show the cycles hiding in chaos. A white
    dot hops along the live orbit at the newest column: one value, two, four,
    then everywhere."""
    while True:
        for low, high in BIFURCATION_VIEWS:
            grid = [[OFF] * SIZE for _ in range(SIZE)]
            for column in range(SIZE):
                r = low + (high - low) * (column + 0.5) / SIZE
                points = orbit(r)
                hits = [0] * SIZE
                for x in points:
                    hits[SIZE - 1 - min(int(x * SIZE), SIZE - 1)] += 1
                periodic = lyapunov_exponent([r]) < 0
                for y, count in enumerate(hits):
                    share = count / len(points)
                    if share >= BIFURCATION_RARE:
                        grid[y][column] = (
                            ramp(195, 165, share * 4)
                            if periodic
                            else ramp(270, 340, math.log(share / BIFURCATION_RARE) / 2.5)
                        )
                for _ in range(BIFURCATION_COLUMN):
                    shown = [row[:] for row in grid]
                    hop = rng.choice(points)
                    shown[SIZE - 1 - min(int(hop * SIZE), SIZE - 1)][column] = WHITE
                    yield shown
            for _ in range(BIFURCATION_HOLD):
                yield grid


LYAPUNOV_VIEWS = (  # (sequence, a from, a to, b from, b to)
    ("AB", 3.0, 4.0, 3.0, 4.0),  # the swallow's crossing wings
    ("AABAB", 3.0, 4.0, 3.0, 4.0),
    ("BBBBBBAAAAAA", 3.4, 4.0, 2.5, 3.4),  # Zircon Zity
    ("ABBBA", 2.6, 4.0, 2.6, 4.0),
)
LYAPUNOV_SAMPLES = 2  # per side of a pixel, averaged
LYAPUNOV_HOLD = 80


def lyapunov_frame(
    sequence: str, a_from: float, a_to: float, b_from: float, b_to: float
) -> curtain.Grid:
    """Markus-Lyapunov fractal: r alternates between a (across) and b (up) in the
    order the sequence says; each pixel is coloured by its Lyapunov exponent,
    order in yellows and oranges, chaos in blue."""
    grid = []
    for py in range(SIZE):
        row = []
        for px in range(SIZE):
            total = 0.0
            for sx in range(LYAPUNOV_SAMPLES):
                for sy in range(LYAPUNOV_SAMPLES):
                    a = a_from + (px + (sx + 0.5) / LYAPUNOV_SAMPLES) * (a_to - a_from) / SIZE
                    b = b_to - (py + (sy + 0.5) / LYAPUNOV_SAMPLES) * (b_to - b_from) / SIZE
                    rs = [a if letter == "A" else b for letter in sequence]
                    total += lyapunov_exponent(rs, settle=60, count=120)
            exponent = total / LYAPUNOV_SAMPLES**2
            if exponent < 0:
                row.append(ramp(58, 10, -exponent / 1.2))
            else:
                row.append(OFF if exponent > 0.25 else ramp(240, 215, exponent / 0.25))
        grid.append(row)
    return grid


def lyapunov(rng: random.Random) -> Frames:
    """Lyapunov fractals for a few sequences, each wiping in from the top a row a
    frame over the one before."""
    order = list(LYAPUNOV_VIEWS)
    rng.shuffle(order)
    shown = [[OFF] * SIZE for _ in range(SIZE)]
    while True:
        for view in order:
            picture = lyapunov_frame(*view)
            for y in range(SIZE):
                shown[y] = picture[y][:]
                yield [row[:] for row in shown]
            for _ in range(LYAPUNOV_HOLD):
                yield picture


# Clifford attractors -------------------------------------------------------------------

CLIFFORD_POINTS = 2500  # points hopping together, each once a frame
CLIFFORD_KEEP = 0.9  # share of the glow that stays from one frame to the next
CLIFFORD_BASE = (-1.4, 1.6, 1.0, 0.7)  # a, b, c, d: a well-known pretty one
CLIFFORD_SWAY = (0.25, 0.2, 0.25, 0.2)
CLIFFORD_PERIODS = (900, 1300, 1100, 1700)  # frames for each number's slow swing
CLIFFORD_FAINT = 0.2  # glow at which a pixel lights, as a share of the crowded tenth's
CLIFFORD_SPAN = math.log(1 / CLIFFORD_FAINT)  # from faint to the crowded tenth
CLIFFORD_HUES = (250, 410)  # blue, violet, magenta, red, to orange where crowded


def clifford_rule(
    params: tuple[float, float, float, float], x: float, y: float
) -> tuple[float, float]:
    a, b, c, d = params
    return math.sin(a * y) + c * math.cos(a * x), math.sin(b * x) + d * math.cos(b * y)


def clifford(rng: random.Random) -> Frames:
    """A Clifford attractor: hundreds of points each hopping by the rule once a
    frame, drawn as a glow that keeps a little of every frame before. As the four
    numbers drift the cloud folds into new shapes; colour runs from violet where
    the points are few to warm where they crowd."""
    points = [(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(CLIFFORD_POINTS)]
    glow = [[0.0] * SIZE for _ in range(SIZE)]
    phase = rng.uniform(0, 1000)
    t = 0
    while True:
        params = tuple(
            base + sway * math.sin(2 * math.pi * (t + phase) / period)
            for base, sway, period in zip(
                CLIFFORD_BASE, CLIFFORD_SWAY, CLIFFORD_PERIODS, strict=True
            )
        )
        reach_x, reach_y = 1 + abs(params[2]), 1 + abs(params[3])
        hits = [[0] * SIZE for _ in range(SIZE)]
        moved = []
        for x, y in points:
            x, y = clifford_rule(params, x, y)
            moved.append((x, y))
            px = int((x / reach_x + 1) / 2 * SIZE)
            py = int((y / reach_y + 1) / 2 * SIZE)
            if 0 <= px < SIZE and 0 <= py < SIZE:
                hits[py][px] += 1
        points = moved
        for y in range(SIZE):
            for x in range(SIZE):
                glow[y][x] = glow[y][x] * CLIFFORD_KEEP + hits[y][x] * (1 - CLIFFORD_KEEP)
        levels = sorted(level for row in glow for level in row if level > 0)
        bright = levels[int(len(levels) * 0.9)] if levels else 1.0  # the crowded tenth
        faint = bright * CLIFFORD_FAINT
        grid = [
            [
                OFF
                if level < faint
                else ramp(*CLIFFORD_HUES, math.log(level / faint) / CLIFFORD_SPAN)
                for level in row
            ]
            for row in glow
        ]
        yield grid
        t += 1
