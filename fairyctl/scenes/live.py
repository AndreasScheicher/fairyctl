"""Endless scenes for `fairyctl stream`: they never loop.

The light can only store eight frames, so the other scenes repeat every eight.
Streamed frame by frame (see display.stream), a scene can run forever instead.
Each one here is a generator of frames that keeps its own state, with fresh
randomness from the given random.Random. Between frames only a few pixels change,
which keeps the stream light.
"""

from __future__ import annotations

import math
import random
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import earth_map, physics

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


# Game of Life ----------------------------------------------------------------------

LIFE_DENSITY = 0.35  # share of cells alive in a fresh patch
LIFE_PATCH = 8  # side of the patch of new cells dropped in when the board goes stale
LIFE_STALE = 40  # generations of only repeats (or almost nothing alive) before that


def life(rng: random.Random) -> Frames:
    """Conway's Game of Life on a board whose edges wrap round. Newborn cells are
    white; then a cell turns from cyan through blue and violet to red as it ages,
    so still lifes glow red and gliders stay bright. When the board dies down or
    only repeats itself, a patch of random cells drops in somewhere."""
    cells = _soup(rng, 0, 0, SIZE)
    ages = dict.fromkeys(cells, 0)
    seen: deque[frozenset[tuple[int, int]]] = deque(maxlen=LIFE_STALE)
    stale = 0
    while True:
        yield [
            [_life_colour(ages[(x, y)]) if (x, y) in ages else OFF for x in range(SIZE)]
            for y in range(SIZE)
        ]
        state = frozenset(cells)
        stale = stale + 1 if state in seen or len(cells) < 6 else 0
        seen.append(state)
        if stale >= LIFE_STALE:
            x, y = rng.randrange(SIZE), rng.randrange(SIZE)
            cells |= _soup(rng, x, y, LIFE_PATCH)
            seen.clear()
            stale = 0
        cells = _wrapped_generation(cells)
        ages = {cell: ages.get(cell, -1) + 1 for cell in cells}


def _soup(rng: random.Random, left: int, top: int, side: int) -> set[tuple[int, int]]:
    return {
        ((left + dx) % SIZE, (top + dy) % SIZE)
        for dy in range(side)
        for dx in range(side)
        if rng.random() < LIFE_DENSITY
    }


def _wrapped_generation(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
    counts: dict[tuple[int, int], int] = {}
    for x, y in cells:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx or dy:
                    spot = ((x + dx) % SIZE, (y + dy) % SIZE)
                    counts[spot] = counts.get(spot, 0) + 1
    return {spot for spot, n in counts.items() if n == 3 or (n == 2 and spot in cells)}


def _life_colour(age: int) -> RGB:
    if age == 0:
        return WHITE
    return hue(180 + min(age - 1, 18) * 10)  # cyan to red over 18 generations


# Lorenz attractor ------------------------------------------------------------------

LORENZ_STEPS = 2  # integration steps per frame
LORENZ_TAIL = 240  # positions remembered for the tail
LORENZ_BANDS = 8  # tail colours; a band at a time changes, which keeps the stream small
LORENZ_TURN = 2 * math.pi / 600  # view rotation per frame


def lorenz(rng: random.Random) -> Frames:
    """One point following the Lorenz equations, live: a white head with a tail
    that cools from yellow through red to blue, while the view slowly turns round
    the butterfly's upright axis. The path is chaotic, so it never repeats."""
    p = (rng.uniform(-1, 1), rng.uniform(-1, 1), 20.0)
    tail: deque[tuple[float, float, float]] = deque(maxlen=LORENZ_TAIL)
    angle = rng.uniform(0, 2 * math.pi)
    while True:
        for _ in range(LORENZ_STEPS):
            p = physics._lorenz_step(p, 0.01)
            tail.append(p)
        angle += LORENZ_TURN
        cos, sin = math.cos(angle), math.sin(angle)
        canvas = render.Canvas()
        drawn = set()
        for age, (x, y, z) in enumerate(reversed(tail)):  # newest first, so it stays on top
            spot = (
                # Seen from any side the butterfly is about 52 wide (rarely more) and 42 tall.
                round((x * cos - y * sin + 26) * (SIZE - 1) / 52),
                round((46 - z) * (SIZE - 1) / 42),
            )
            if spot not in drawn:
                drawn.add(spot)
                band = age * LORENZ_BANDS // LORENZ_TAIL
                colour = WHITE if age < LORENZ_STEPS else hue((60 - 30 * band) % 360)
                canvas.set(*spot, colour)
        yield canvas.grid()


# Flames ----------------------------------------------------------------------------

WIND_CHANGE = 0.08  # how fast the wind wanders


def flames(rng: random.Random) -> Frames:
    """The heat simulation from physics.flames, with fresh randomness every frame
    instead of a pattern that repeats, and a wind that wanders, so the flames lean
    one way and then the other. The fuel underneath flickers too."""
    heat = [[0] * SIZE for _ in range(SIZE)]
    wind = 0.0
    while True:
        wind = max(-0.6, min(0.6, wind + rng.uniform(-WIND_CHANGE, WIND_CHANGE)))
        fuel = [physics.HEAT_MAX - (rng.random() < 0.15) for _ in range(SIZE)]
        below = [*heat[1:], fuel]
        new = []
        for y in range(SIZE):
            row = []
            for x in range(SIZE):
                side = round(rng.uniform(-1, 1) + wind)
                cooling = rng.choice((0, 0, 1, 1, 1, 2))
                row.append(max(below[y][(x - side) % SIZE] - cooling, 0))
            new.append(row)
        heat = new
        yield [[physics._heat_colour(h) for h in row] for row in heat]


# Matrix ----------------------------------------------------------------------------


@dataclass
class _Stream:
    head: float
    speed: float  # rows per frame
    trail: int


def matrix(rng: random.Random) -> Frames:
    """Green code raining down, never the same twice: each column's stream has its
    own speed and length, and when one runs off the bottom a new one starts after
    a random pause. Heads are white, and trail glyphs flicker as they change."""

    def new_stream() -> _Stream:
        speed = rng.choice((0.5, 0.75, 1.0, 1.0, 1.5))
        return _Stream(head=-rng.randrange(2, 25), speed=speed, trail=rng.randint(4, 11))

    streams = [new_stream() for _ in range(SIZE)]
    for stream in streams:
        stream.head = rng.randrange(-10, SIZE)
    while True:
        canvas = render.Canvas()
        for x, stream in enumerate(streams):
            head = math.floor(stream.head)
            for y in range(head - stream.trail, head):
                if rng.random() > 0.12:
                    canvas.set(x, y, hue(120 if rng.random() > 0.05 else 100))
            canvas.set(x, head, WHITE)
            stream.head += stream.speed
            if stream.head - stream.trail > SIZE:
                streams[x] = new_stream()
        yield canvas.grid()


# Rain on a pond (the wave equation) ------------------------------------------------

POND_CELLS = 2  # simulation cells along each side of a pixel
POND_STEPS = 2  # simulation steps per frame
POND_COURANT = 0.25  # (wave speed x time step / cell)^2; stable below 0.5 in 2D
POND_DAMPING = 0.01  # share of the motion lost each step
POND_DROP_CHANCE = 0.08  # per frame


def pond(rng: random.Random) -> Frames:
    """Raindrops falling on a pond, simulated with the wave equation: each drop
    sends out a ring that spreads, bounces off the banks and runs through the
    others. Crests are white, the water cyan, and troughs deep blue."""
    n = SIZE * POND_CELLS
    now = [[0.0] * n for _ in range(n)]
    before = [row[:] for row in now]
    while True:
        if rng.random() < POND_DROP_CHANCE or not any(map(any, now)):
            _drop(now, rng.uniform(4, n - 5), rng.uniform(4, n - 5))
        for _ in range(POND_STEPS):
            now, before = _wave_step(now, before), now
        yield [[_pond_colour(_pond_pixel(now, px, py)) for px in range(SIZE)] for py in range(SIZE)]


def _drop(height: list[list[float]], cx: float, cy: float) -> None:
    """A drop pushes the water down in a small round dip and up in a rim around it,
    as much up as down, so the pond's level stays the same."""
    for y, row in enumerate(height):
        for x in range(len(row)):
            r2 = ((x - cx) ** 2 + (y - cy) ** 2) / 4
            if r2 < 9:
                row[x] -= 5 * (1 - r2) * math.exp(-r2)  # a "Mexican hat": sums to zero


def _wave_step(now: list[list[float]], before: list[list[float]]) -> list[list[float]]:
    n = len(now)
    new = []
    for y in range(n):
        up, here, down = now[max(y - 1, 0)], now[y], now[min(y + 1, n - 1)]  # banks reflect
        row = []
        for x in range(n):
            centre = here[x]
            laplacian = up[x] + down[x] + here[max(x - 1, 0)] + here[min(x + 1, n - 1)] - 4 * centre
            row.append(
                (2 - POND_DAMPING) * centre
                - (1 - POND_DAMPING) * before[y][x]
                + POND_COURANT * laplacian
            )
        new.append(row)
    return new


def _pond_pixel(height: list[list[float]], px: int, py: int) -> float:
    cells = [
        height[py * POND_CELLS + dy][px * POND_CELLS + dx]
        for dy in range(POND_CELLS)
        for dx in range(POND_CELLS)
    ]
    return sum(cells) / len(cells)


def _pond_colour(height: float) -> RGB:
    return WHITE if height > 0.15 else hue(190) if height > -0.15 else hue(235)


# Earth -----------------------------------------------------------------------------

EARTH_TILT = 23.44  # degrees: seen from the Sun at the June solstice, the pole leans this far
EARTH_TURN = 1.5  # degrees of longitude per frame: a day in 30 s at 8 fps
EARTH_SAMPLES = 4  # per side of a pixel, so coastlines move smoothly
EARTH_RADIUS = SIZE / 2  # pixels: the globe fills the picture
EARTH_COLOURS = {".": hue(225), "#": hue(110), "d": hue(40), "i": WHITE}
ATMOSPHERE = hue(195)  # a pixel only partly on the globe
STARS = 6


@cache
def _earth_samples() -> tuple[tuple[tuple[float, float], ...], ...]:
    """For each pixel, row by row, the (latitude, longitude east of the centre) of
    the sample points that fall on the globe. Orthographic projection, as seen from
    far away, with the north pole leaning EARTH_TILT degrees towards the viewer."""
    tilt = math.radians(EARTH_TILT)
    pixels = []
    for py in range(SIZE):
        for px in range(SIZE):
            samples = []
            for sy in range(EARTH_SAMPLES):
                for sx in range(EARTH_SAMPLES):
                    u = (px + (sx + 0.5) / EARTH_SAMPLES - SIZE / 2) / EARTH_RADIUS
                    v = (SIZE / 2 - py - (sy + 0.5) / EARTH_SAMPLES) / EARTH_RADIUS
                    if u * u + v * v >= 1:
                        continue
                    z = math.sqrt(1 - u * u - v * v)  # towards the viewer
                    north = v * math.cos(tilt) + z * math.sin(tilt)
                    front = z * math.cos(tilt) - v * math.sin(tilt)
                    samples.append(
                        (math.degrees(math.asin(north)), math.degrees(math.atan2(u, front)))
                    )
            pixels.append(tuple(samples))
    return tuple(pixels)


def _surface(lat: float, lon: float) -> str:
    row = min(int((90 - lat) / earth_map.STEP), len(earth_map.MAP) - 1)
    column = int((lon + 180) % 360 / earth_map.STEP)
    return earth_map.MAP[row][column]


def earth(rng: random.Random) -> Frames:
    """The Earth turning, as seen from the Sun: oceans, green land, deserts and ice
    from a real map (Natural Earth), turning eastwards with its axis tilted towards
    us, a thin rim of atmosphere and a few twinkling stars."""
    full = EARTH_SAMPLES * EARTH_SAMPLES
    samples = _earth_samples()
    space = [i for i, s in enumerate(samples) if not s]
    stars = rng.sample(space, STARS)
    centre = rng.uniform(-180, 180)  # the longitude facing us
    while True:
        frame = []
        for i, points in enumerate(samples):
            if len(points) * 2 < full:  # mostly space
                twinkle = rng.random() < 0.97
                frame.append(
                    ATMOSPHERE
                    if len(points) * 6 >= full
                    else WHITE
                    if i in stars and twinkle
                    else OFF
                )
                continue
            counts: dict[str, int] = {}
            for lat, lon in points:
                kind = _surface(lat, centre + lon)
                counts[kind] = counts.get(kind, 0) + 1
            frame.append(EARTH_COLOURS[max(counts, key=lambda k: (counts[k], k != "."))])
        yield [frame[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]
        centre -= EARTH_TURN  # the ground turns east, so the Sun's longitude falls


# Scenes ----------------------------------------------------------------------------


@dataclass(frozen=True)
class LiveScene:
    frames: Callable[[random.Random], Frames]
    fps: float
    brightness: int = 100


SCENES: dict[str, LiveScene] = {
    "life": LiveScene(life, 6),
    "lorenz": LiveScene(lorenz, 12),
    "flames": LiveScene(flames, 10),
    "matrix": LiveScene(matrix, 10),
    "pond": LiveScene(pond, 10),
    "earth": LiveScene(earth, 8),
}


def frames(name: str, seed: int | None = None) -> Frames:
    return SCENES[name].frames(random.Random(seed))
