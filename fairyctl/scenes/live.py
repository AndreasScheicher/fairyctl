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
from datetime import datetime, timedelta
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import (
    advent,
    algorithms,
    ambient,
    automata,
    biology,
    chaos,
    classical,
    computing,
    currents,
    daylight,
    daynight,
    earth_map,
    engines,
    epicycles,
    explosions,
    extras,
    fractals,
    galaxy,
    globe,
    growth,
    maths,
    mechanisms,
    nuclear,
    orbitals,
    physics,
    planets,
    quakes,
    quantum,
    satellites,
    simulations,
    sky,
    tides,
    warming,
    wars,
    wavefunction,
    weather_live,
)
from fairyctl.scenes.knobs import Knob, Settings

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

LORENZ_STEPS = 1  # integration steps per frame: one small packet, so 20 fps is easy
LORENZ_TAIL = 240  # positions remembered for the tail
LORENZ_HUES = (60, -150)  # the tail cools from yellow at the head through red to blue


LORENZ_KNOBS = (
    Knob(
        "rho",
        "ρ, how hard the air is heated",
        10,
        32,
        0.1,
        hint="Lorenz used 28. Below 24.74 the chaos can die away, and below 24.06 it "
        "always does: the point spirals into one of two steady rolls of air. That "
        "takes a minute; turn the speed up.",
    ),
)


def lorenz(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """One point following the Lorenz equations, live: a white head with a tail
    that cools from yellow through red to blue, seen along the y axis so both wings
    of the butterfly show side by side. The path is chaotic, so it never repeats."""
    knobs = knobs or Settings()
    p = (rng.uniform(-1, 1), rng.uniform(-1, 1), 20.0)
    tail: deque[tuple[float, float, float]] = deque(maxlen=LORENZ_TAIL)
    while True:
        rho = knobs("rho", physics.RHO)
        for _ in range(LORENZ_STEPS):
            p = physics._lorenz_step(p, 0.01, rho)
            tail.append(p)
        canvas = render.Canvas()
        drawn = set()
        for age, (x, _, z) in enumerate(reversed(tail)):  # newest first, so it stays on top
            spot = (
                # x stays within about +-20 and z between 4 and 47
                round((x + 21) * (SIZE - 1) / 42),
                round((47 - z) * (SIZE - 1) / 43),
            )
            if spot not in drawn:
                drawn.add(spot)
                share = age / LORENZ_TAIL
                colour = WHITE if age < LORENZ_STEPS else render.ramp(*LORENZ_HUES, share)
                canvas.set(*spot, colour)
        yield canvas.grid()


# Flames ----------------------------------------------------------------------------

WIND_CHANGE = 0.08  # how fast the wind wanders
FLAME_COOLING = 5 / 3  # the most heat a pixel loses rising one row (5/6 on average)


def flames(rng: random.Random) -> Frames:
    """The heat simulation from physics.flames, with fresh randomness every frame
    instead of a pattern that repeats, and a wind that wanders, so the flames lean
    one way and then the other. The fuel underneath flickers too. Heat and cooling
    are smooth here, not whole steps, so the flames shade through every hue."""
    heat = [[0.0] * SIZE for _ in range(SIZE)]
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
                cooling = rng.uniform(0, FLAME_COOLING)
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
POND_BORDER = 10  # cells of absorbing water round the picture, so rings run out of it
POND_STEPS = 2  # simulation steps per frame
POND_COURANT = 0.25  # (wave speed x time step / cell)^2; stable below 0.5 in 2D
POND_DAMPING = 0.004  # share of the motion lost each step in open water
POND_WAIT = (12, 40)  # frames between drops
POND_PAIR = 0.3  # chance that a second drop follows quickly, so two rings cross


def pond(rng: random.Random) -> Frames:
    """Raindrops falling on a still pond, simulated with the wave equation: each
    drop sends out a ring that spreads and runs out past the edge of the picture.
    Now and then two drops fall close together, and where their rings cross they
    add up and cancel. Crests are white, and the water shades from cyan down to
    deep blue in the troughs."""
    n = SIZE * POND_CELLS + 2 * POND_BORDER
    damping = [[_pond_damping(x, n) + _pond_damping(y, n) for x in range(n)] for y in range(n)]
    now = [[0.0] * n for _ in range(n)]
    before = [row[:] for row in now]
    wait = 0
    while True:
        wait -= 1
        if wait <= 0:
            inner = (POND_BORDER + 6, n - POND_BORDER - 6)
            _drop(now, rng.uniform(*inner), rng.uniform(*inner))
            wait = rng.randint(3, 8) if rng.random() < POND_PAIR else rng.randint(*POND_WAIT)
        for _ in range(POND_STEPS):
            now, before = _wave_step(now, before, damping), now
        yield [[_pond_colour(_pond_pixel(now, px, py)) for px in range(SIZE)] for py in range(SIZE)]


def _pond_damping(i: int, n: int) -> float:
    """Open water loses a little; the hidden border more and more towards its edge."""
    depth = max(POND_BORDER - i, i - (n - 1 - POND_BORDER), 0) / POND_BORDER
    return POND_DAMPING / 2 + 0.3 * depth**2


def _drop(height: list[list[float]], cx: float, cy: float) -> None:
    """A drop pushes the water down in a small round dip and up in a rim around it,
    as much up as down, so the pond's level stays the same."""
    for y, row in enumerate(height):
        for x in range(len(row)):
            r2 = ((x - cx) ** 2 + (y - cy) ** 2) / 4
            if r2 < 9:
                row[x] -= 5 * (1 - r2) * math.exp(-r2)  # a "Mexican hat": sums to zero


def _wave_step(
    now: list[list[float]], before: list[list[float]], damping: list[list[float]]
) -> list[list[float]]:
    n = len(now)
    new = []
    for y in range(n):
        up, here, down = now[max(y - 1, 0)], now[y], now[min(y + 1, n - 1)]
        row = []
        for x in range(n):
            centre, d = here[x], damping[y][x]
            laplacian = up[x] + down[x] + here[max(x - 1, 0)] + here[min(x + 1, n - 1)] - 4 * centre
            row.append((2 - d) * centre - (1 - d) * before[y][x] + POND_COURANT * laplacian)
        new.append(row)
    return new


def _pond_pixel(height: list[list[float]], px: int, py: int) -> float:
    left, top = POND_BORDER + px * POND_CELLS, POND_BORDER + py * POND_CELLS
    cells = [height[top + dy][left + dx] for dy in range(POND_CELLS) for dx in range(POND_CELLS)]
    return sum(cells) / len(cells)


POND_SWELL = 0.2  # the height of a ring's crests and troughs once it has spread


def _pond_colour(height: float) -> RGB:
    return physics.water(height / POND_SWELL)


# Earth -----------------------------------------------------------------------------

EARTH_TILT = 0.0  # degrees the north pole leans towards us: 0 is the Sun's view at an equinox
EARTH_TURN = 0.75  # degrees of longitude per frame: a day in 30 s at 16 fps
EARTH_SAMPLES = 4  # per side of a pixel, so coastlines move smoothly
EARTH_RADIUS = SIZE / 2 - 0.5  # pixels: the atmosphere reaches into the outer rows
ATMOSPHERE_SHARE = 0.1  # a pixel this much on the globe shows the atmosphere
ARCTIC_ICE = 78  # degrees north: the Arctic Ocean's sea ice, even in late summer
EARTH_COLOURS = daynight.DAY
ATMOSPHERE = hue(195)  # a pixel only partly on the globe
STAR_CHANCE = 0.3  # per frame, that a star flashes up somewhere
STAR_FRAMES = (2, 5)  # how long one shines: 0.1 to 0.3 s at 16 fps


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
    kind = earth_map.MAP[row][column]
    return "i" if kind == "." and lat > ARCTIC_ICE else kind


def _rim(points: int, full: int) -> RGB | None:
    """The atmosphere for a pixel only partly on the globe, or None if it's barely
    touched. Leaving those dark keeps the outline round: a 20x20 grid has room for a
    rounder disc than one that keeps the outer rows free."""
    return ATMOSPHERE if points >= full * ATMOSPHERE_SHARE else None


def _globe(centre: float) -> list[str | RGB]:
    """For each pixel, row by row, its commonest surface with `centre` the longitude
    facing us, or the colour it shows if it is mostly space (the rim or black)."""
    full = EARTH_SAMPLES * EARTH_SAMPLES
    pixels: list[str | RGB] = []
    for points in _earth_samples():
        if len(points) * 2 < full:  # mostly space
            pixels.append(_rim(len(points), full) or OFF)
            continue
        pixels.append(daynight.commonest([_surface(lat, centre + lon) for lat, lon in points]))
    return pixels


def _twinkle(rng: random.Random, stars: dict[int, int], space: list[int]) -> None:
    """Age the stars shining in `space` (pixel: frames left) and maybe light a new one."""
    for i, left in list(stars.items()):
        if left > 1:
            stars[i] = left - 1
        else:
            del stars[i]
    if rng.random() < STAR_CHANCE:
        stars[rng.choice(space)] = rng.randint(*STAR_FRAMES)


def earth(rng: random.Random) -> Frames:
    """The Earth turning, as seen from the Sun at an equinox: the axis upright and the
    equator across the middle. Oceans, ice, and land shaded from desert sand through
    grass to deep forest by how green it is from space (Natural Earth's coasts and
    NASA's Blue Marble), tundra, the Arctic's sea ice, a thin rim of atmosphere, and stars that
    flash up for a moment here and there in the dark."""
    space = [i for i, s in enumerate(_earth_samples()) if not s]
    stars: dict[int, int] = {}  # pixel: frames left to shine
    centre = rng.uniform(-180, 180)  # the longitude facing us
    while True:
        _twinkle(rng, stars, space)
        frame = [
            EARTH_COLOURS[p] if isinstance(p, str) else WHITE if i in stars else p
            for i, p in enumerate(_globe(centre))
        ]
        yield [frame[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]
        centre -= EARTH_TURN  # the ground turns east, so the Sun's longitude falls


# The Earth at night ----------------------------------------------------------------

CITY_LIGHTS = WHITE  # bright against the night, and unlike any land by day
NIGHT_SEA = hue(245)  # deep indigo, apart from the day's azure
NIGHT_LAND = (270, 310)  # hues of land at night, from forest (violet) to desert (magenta)
NIGHT_TURN = 1.0  # degrees per frame that we fly round the Earth: once in 36 s at 10 fps
# Some of the world's largest metropolitan areas, (latitude, longitude), rounded.
CITIES = (
    (35.7, 139.7), (34.7, 135.5), (37.6, 127.0), (39.9, 116.4), (31.2, 121.5),
    (23.1, 113.3), (29.6, 106.5), (22.3, 114.2), (25.0, 121.5), (14.6, 121.0),
    (13.8, 100.5), (10.8, 106.7), (1.3, 103.8), (-6.2, 106.8), (23.8, 90.4),
    (22.6, 88.4), (28.6, 77.2), (19.1, 72.9), (13.1, 80.3), (24.9, 67.0),
    (31.5, 74.3), (35.7, 51.4), (33.3, 44.4), (24.7, 46.7), (25.2, 55.3),
    (41.0, 29.0), (30.0, 31.2), (6.5, 3.4), (-4.3, 15.3), (-26.2, 28.0),
    (-1.3, 36.8), (9.0, 38.7), (55.8, 37.6), (52.5, 13.4), (48.9, 2.4),
    (51.5, -0.1), (40.4, -3.7), (41.9, 12.5), (40.7, -74.0), (41.9, -87.6), (43.7, -79.4),
    (34.1, -118.2), (37.8, -122.4), (29.8, -95.4), (33.7, -84.4), (25.8, -80.2),
    (19.4, -99.1), (4.7, -74.1), (-12.0, -77.0), (-23.5, -46.6), (-22.9, -43.2),
    (-34.6, -58.4), (-33.4, -70.7), (-33.9, 151.2), (-37.8, 145.0), (-36.8, 174.8),
)  # fmt: skip


@cache
def _earth_centres() -> tuple[daynight.Point | None, ...]:
    """The (latitude, longitude east of the centre) at the middle of each pixel on
    the globe, or None for space. Where the Sun stands decides day or night there."""
    samples = _earth_samples()
    return tuple(
        (sum(lat for lat, _ in s) / len(s), sum(lon for _, lon in s) / len(s)) if s else None
        for s in samples
    )


def city_pixel(place: daynight.Point, centre: float) -> tuple[int, int] | None:
    """The pixel showing `place` on the side of the globe facing us, or None."""
    lat, lon = map(math.radians, place)
    turn = lon - math.radians(centre)
    if math.cos(lat) * math.cos(turn) <= 0:
        return None  # round the back
    u, v = math.cos(lat) * math.sin(turn), math.sin(lat)
    return math.floor(SIZE / 2 + u * EARTH_RADIUS), math.floor(SIZE / 2 - v * EARTH_RADIUS)


def night_colour(kind: str) -> RGB:
    """A surface on the night side: indigo sea, land by how green it is, ice violet."""
    if kind == ".":
        return NIGHT_SEA
    green = int(kind) / 9 if kind.isdigit() else 1.0  # ice and tundra as forest
    return render.ramp(*NIGHT_LAND, 1 - green)


def night_earth(_: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    """The Earth lit by the real Sun right now, as a spacecraft flying round it sees
    it: the day side in its colours, the night side in night ones, the sea indigo
    and the land from violet forest to magenta desert, with the white lights of the
    biggest cities. The line between them is where the Sun is setting or rising at
    this moment."""
    rng = random.Random()
    space = [i for i, s in enumerate(_earth_samples()) if not s]
    stars: dict[int, int] = {}
    centres = _earth_centres()
    centre = daynight.sun_position(now())[1] + 180  # start over the middle of the night
    while True:
        sun = daynight.sun_position(now())
        _twinkle(rng, stars, space)
        frame: list[RGB] = []
        for i, p in enumerate(_globe(centre)):
            spot = centres[i]
            altitude = daynight.sun_altitude((spot[0], centre + spot[1]), sun) if spot else -90
            if not isinstance(p, str):  # space, or the rim, which is lit only by day
                frame.append(WHITE if i in stars else p if altitude > 0 else OFF)
            else:
                frame.append(EARTH_COLOURS[p] if altitude > 0 else night_colour(p))
        grid = [frame[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]
        for city in CITIES:
            spot = city_pixel(city, centre)
            if spot and daynight.sun_altitude(city, sun) < 0:
                x, y = spot
                grid[y][x] = CITY_LIGHTS
        yield grid
        centre -= NIGHT_TURN


# Aurora ----------------------------------------------------------------------------
#
# Real aurorae are mostly a calm green curtain: oxygen glowing 100 to 200 km up, with
# a sharp lower edge that folds slowly over hundreds of kilometres, and rays standing
# straight up along the field lines. The other colours are the restless ones: in a
# substorm, nitrogen flickers pink along the lower edge, and above the green, oxygen
# glows red where the air is thin, with violet and blue nitrogen in sunlit tops.

AURORA_SHADES = (125, 75)  # hues from the hem up to the tips of the tallest rays,
# where red oxygen light, higher up, mixes in with the green
AURORA_REACH = 12  # rows from the hem to the top of the tallest ray in a substorm
AURORA_SHIMMER = 0.4  # how far the shading drifts along the curtain
AURORA_PINK = hue(320)  # nitrogen at the lower edge, in strong displays
AURORA_TOPS = (hue(0), hue(0), hue(285), hue(250))  # red oxygen high up, violet and blue
HEM = 10  # the row the curtain's lower edge folds around
SUBSTORM_CHANCE = 0.002  # per frame: one every minute or so at 10 fps
SUBSTORM_RISE = 0.15  # how fast the green follows a substorm's activity, per frame
SUBSTORM_FADE = 0.985  # activity left after each frame of a substorm: a few seconds


class _Noise:
    """Smooth random values along a line: a random number at each whole step, with
    cosine curves between them."""

    def __init__(self, rng: random.Random, size: int = 64) -> None:
        self._values = [rng.random() for _ in range(size)]

    def __call__(self, x: float) -> float:
        i = math.floor(x)
        a = self._values[i % len(self._values)]
        b = self._values[(i + 1) % len(self._values)]
        share = (1 - math.cos(math.pi * (x - i))) / 2
        return a + (b - a) * share


def aurora(rng: random.Random) -> Frames:
    """Northern lights over a snowy hill. A green curtain whose lower edge folds in
    long, slow waves, with straight rays that slowly grow and shrink. Now and then a
    substorm: the curtain brightens and its rays reach higher, the lower edge
    flickers pink and red and violet dance above, then it calms down again."""
    folds, rays, shimmer = _Noise(rng), _Noise(rng), _Noise(rng)
    stars = [(rng.randrange(SIZE), rng.randrange(0, 8)) for _ in range(9)]
    activity = green = 0.0
    t = 0
    while True:
        t += 1
        if rng.random() < SUBSTORM_CHANCE:
            activity = 1.0
        activity *= SUBSTORM_FADE
        green += (activity - green) * SUBSTORM_RISE  # the green swells, never jumps
        canvas = render.Canvas()
        for x, y in stars:
            canvas.set(x, y, WHITE)
        for x in range(SIZE):
            # Folds 15 to 30 columns long, moving by a column every few seconds.
            bottom = round(
                HEM + 4 * (folds(x / 15 + t / 300) - 0.5) + 2 * (folds(x / 8 + 20 - t / 220) - 0.5)
            )
            # Rays stand where the noise is high; between them only the bright edge.
            ray = max(rays(x / 1.7 + t / 150) - 0.35, 0) / 0.65
            height = round((1 + 7 * ray) * (1 + 0.5 * green))
            top = bottom - height
            glow = AURORA_SHIMMER * (shimmer(x / 5 + t / 60) - 0.5)
            for y in range(top, bottom + 1):
                rise = (bottom - y) / AURORA_REACH
                canvas.set(x, y, render.ramp(*AURORA_SHADES, rise**1.5 + glow))
            if activity > 0.25:
                if rng.random() < activity:
                    canvas.set(x, bottom + 1, AURORA_PINK)
                for y in range(top - 3, top):
                    if rng.random() < activity * 0.6:
                        canvas.set(x, y, rng.choice(AURORA_TOPS))
        land = ambient.LANDSCAPE
        canvas.bitmap(0, SIZE - len(land), land, {"g": hue(120), "W": WHITE})
        yield canvas.grid()


# Star trails -----------------------------------------------------------------------
#
# A long exposure of the northern sky: as the Earth turns, every star circles the
# celestial pole, anticlockwise seen facing north, and draws an arc. Polaris sits
# almost on the pole, so it barely moves. Star colours follow their temperatures.

POLE = (10.0, 3.0)  # where Polaris is, near the top of the picture
STAR_COLOURS = (WHITE, WHITE, hue(205), hue(215), hue(48), hue(30))  # hot blue to cool orange
TRAIL_STARS = 15
TRAIL_TURN = 0.35  # degrees per frame: a turn of the sky in 100 s at 10 fps
TRAIL_LENGTH = 35  # degrees of arc behind each star
HILL = (3, 4, 5, 5, 4, 4, 3, 3, 2, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3, 2)  # rows, column by column
PINE = ("..g..", ".ggg.", "..g..", ".ggg.", "ggggg")  # standing on the hill at column 2
CABIN = (".r.", "rrr", "rYr")  # its window glowing, at column 15
HILL_COLOUR = hue(140)
HILL_PALETTE = {"g": HILL_COLOUR, "r": hue(15), "Y": render.YELLOW}
METEOR_CHANCE = 0.0015  # per frame: one every minute or so


def startrails(rng: random.Random) -> Frames:
    """Star trails over a hill: the sky wheeling slowly round Polaris, each star
    trailing an arc in its own colour, a cabin's window glowing below, and now and
    then a meteor."""
    stars = []
    for _ in range(TRAIL_STARS):
        radius = rng.uniform(2.5, 17)
        stars.append((radius, rng.uniform(0, 360), rng.choice(STAR_COLOURS)))
    turn = 0.0
    meteor: list[float] | None = None
    top = SIZE - max(HILL)
    while True:
        canvas = render.Canvas()
        canvas.set(round(POLE[0]), round(POLE[1]), WHITE)
        for radius, start, colour in stars:
            step = 2 / radius  # radians per pixel along the arc, about half a pixel
            arc = math.radians(TRAIL_LENGTH)
            angle = math.radians(start + turn)
            k = 0.0
            while k <= arc:
                x = POLE[0] + radius * math.cos(angle - k)
                y = POLE[1] - radius * math.sin(angle - k)
                canvas.set(round(x), round(y), colour)
                k += step * 0.5
        if meteor is None and rng.random() < METEOR_CHANCE:
            meteor = [rng.uniform(4, 16), rng.uniform(1, 6), rng.choice((-1, 1))]
        if meteor is not None:
            x, y, side = meteor
            for back in range(3):
                canvas.set(round(x - side * back * 0.8), round(y - back * 0.5), WHITE)
            meteor = [x + side * 0.8, y + 0.5, side]
            if y > top:
                meteor = None
        for x, rows in enumerate(HILL):  # the hill hides the sky behind it
            canvas.fill(x, SIZE - rows, 1, rows, OFF)
            canvas.set(x, SIZE - rows, HILL_COLOUR)
        canvas.bitmap(0, SIZE - HILL[2] - len(PINE), PINE, HILL_PALETTE)
        canvas.bitmap(15, SIZE - HILL[16] - len(CABIN), CABIN, HILL_PALETTE)
        yield canvas.grid()
        turn += TRAIL_TURN


# Aquarium --------------------------------------------------------------------------

WATER = (200, 240)  # hues from the sunlit top of the tank to the deep water by the sand
EYE = OFF  # black against the water
FISH = {  # facing right (tail on the left); mirrored to swim left
    "clownfish": (("o.Wo.", "ooWok", "o.Wo."), {"o": hue(25), "W": WHITE, "k": EYE}),
    "tang": (("y.yy.", "yyyyk", "y.yy."), {"y": hue(55), "k": EYE}),
    "wrasse": (("p.pp", "pppk"), {"p": hue(300), "k": EYE}),
    "neon": (("rggk",), {"r": hue(0), "g": hue(165), "k": EYE}),
}
SAND = ("y..yy....yyy...y.yy", "yyyyyyyyyyyyyyyyyyyy")
WEED_SPOTS = ((2, 8), (6, 5), (13, 9), (17, 6))  # (column, height)


@dataclass
class _Fish:
    rows: tuple[str, ...]
    palette: dict[str, RGB]
    x: float
    y: float
    speed: float  # columns per frame, negative to the left
    target_y: float
    rest: int = 0  # frames left to hover in place


def aquarium(rng: random.Random) -> Frames:
    """A reef tank, its water deepening from azure to blue towards the bottom: four
    fish wander about on their own, each at its own pace, turning round, changing
    depth and sometimes stopping to hover, over swaying weed and sand, with now and
    then a stream of bubbles rising."""
    fish = []
    for rows, palette in FISH.values():
        speed = rng.uniform(0.15, 0.45) * rng.choice((-1, 1))
        y = rng.uniform(1, 12)
        fish.append(_Fish(rows, palette, rng.uniform(0, SIZE - 5), y, speed, y))
    bubbles: list[list[float]] = []
    t = 0
    while True:
        t += 1
        canvas = render.Canvas()
        for y in range(SIZE):
            canvas.fill(0, y, SIZE, 1, water_colour(y))
        for column, height in WEED_SPOTS:
            for up in range(height):
                sway = math.sin(t / 9 + column) * up / height
                canvas.set(column + round(sway), SIZE - 3 - up, hue(130))
        if rng.random() < 0.03:
            bubbles.append([rng.choice((4, 10, 15)), SIZE - 3.0])
        for bubble in bubbles:
            bubble[1] -= 0.5
            canvas.set(bubble[0] + round(math.sin(bubble[1])), round(bubble[1]), WHITE)
        bubbles = [b for b in bubbles if b[1] > -1]
        for f in fish:
            _swim(f, rng)
            rows = f.rows if f.speed > 0 else tuple(row[::-1] for row in f.rows)
            canvas.bitmap(round(f.x), round(f.y), rows, f.palette)
        canvas.bitmap(0, SIZE - len(SAND), SAND, {"y": hue(45)})
        yield canvas.grid()


def water_colour(row: int) -> RGB:
    """The tank's water at `row`: paler near the top, where the light comes in."""
    return render.ramp(*WATER, row / (SIZE - 1))


def _swim(f: _Fish, rng: random.Random) -> None:
    width = max(len(row) for row in f.rows)
    if f.rest:
        f.rest -= 1
        return
    if rng.random() < 0.01:
        f.rest = rng.randint(10, 30)  # hover for a while
    if rng.random() < 0.008:
        f.speed = -f.speed  # change of mind
    if rng.random() < 0.02:
        f.target_y = rng.uniform(0, SIZE - 4 - len(f.rows))
    f.x += f.speed
    if f.x < -1 or f.x > SIZE - width + 1:
        f.speed = -f.speed  # turn at the glass
        f.x = min(max(f.x, -1), SIZE - width + 1)
    f.y += max(-0.15, min(0.15, f.target_y - f.y))


# Scenes ----------------------------------------------------------------------------


@dataclass(frozen=True)
class LiveScene:
    """A scene's frames, its default pace and what it shows. A clock scene follows
    the time of day instead of chance: its frames function takes the home location
    (or None) and a function that returns the time now. A scene with a feed needs
    data from the web as well: see `frames`."""

    frames: Callable[..., Frames]
    fps: float
    group: str
    about: str
    brightness: int = 100
    clock: bool = False
    feed: str = ""  # data from the web it needs, by name (see `frames`)
    knobs: tuple[Knob, ...] = ()  # its frames then take a Settings after the rng


# Timelines: a stream asks for the picture at a moment, not for the next frame, so it
# can draw as many frames as the light takes, and the speed is up to the viewer.
# The moment is counted in steps: the scene's frames at its own pace (its fps).

Timeline = Callable[[float], curtain.Grid]
CATCH_UP = 5  # steps a stepped scene takes at once; further behind, it slows instead


class Continuous:
    """A scene that can be drawn at any moment, fractions of a step too: `make(rng)`
    gives its timeline. Called like any scene's frames, it yields the whole steps."""

    def __init__(self, make: Callable[[random.Random], Timeline]) -> None:
        self.make = make

    def __call__(self, rng: random.Random) -> Frames:
        at = self.make(rng)
        step = 0
        while True:
            yield at(step)
            step += 1


def smooth(draw: Callable[[float], curtain.Grid], per_loop: int) -> Continuous:
    """A loop scene drawn at any moment: `per_loop` steps per loop instead of 8."""
    loop = ambient.FRAMES
    return Continuous(lambda _: lambda step: draw(step * loop / per_loop % loop))


def stepped(frames: Frames) -> Timeline:
    """The timeline of a scene that can only step: its latest frame up to the moment,
    the very same picture until the next step is due. A step that's due runs even if
    it's never shown, so a simulation keeps its pace, but at most CATCH_UP at once:
    a scene too slow to keep up runs slower instead."""
    shown = next(frames)
    done = skew = 0

    def at(step: float) -> curtain.Grid:
        nonlocal shown, done, skew
        due = math.floor(step) - skew
        if due - done > CATCH_UP:
            skew += due - done - CATCH_UP
            due = done + CATCH_UP
        while done < due:
            shown = next(frames)
            done += 1
        return shown

    return at


DAYLAPSE_STEP = timedelta(minutes=6)  # a day in 24 s at 10 fps


def _daynight(home: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    return daynight.frames(now, home)


def _daylapse(home: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    return daynight.frames(daynight.timelapse(now(), DAYLAPSE_STEP), home)


def _wreath(_: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    return advent.wreath_live(lambda: now().date(), random.Random())


SCENES: dict[str, LiveScene] = {
    "earth": LiveScene(
        earth, 16, "Earth", "The Earth turning as seen from the Sun, with deserts and ice"
    ),
    "nightside": LiveScene(
        night_earth,
        10,
        "Earth",
        "Flying round the Earth lit by the Sun now: city lights",
        clock=True,
    ),
    "globe": LiveScene(
        globe.frames,
        globe.FPS,
        "Earth",
        "The whole Earth's weather, yesterday to tomorrow, in layers",
        feed="globe",
        knobs=globe.KNOBS,
    ),
    "clouds": LiveScene(
        globe.clouds,
        globe.FPS,
        "Earth",
        "The clouds over the Earth right now, on a turning globe",
        feed="globe",
        knobs=globe.CLOUD_KNOBS,
    ),
    "quakes": LiveScene(
        quakes.quakes,
        quakes.FPS,
        "Earth",
        "The last month's earthquakes, a day a second",
        feed="quakes",
        knobs=quakes.KNOBS,
    ),
    "warming": LiveScene(
        warming.frames,
        warming.FPS,
        "Earth",
        "The world warming band by band, 1880 to last year",
        knobs=warming.KNOBS,
    ),
    "currents": LiveScene(
        currents.currents,
        currents.FPS,
        "Earth",
        "The ocean's currents: specks drift with the water, the sea cyan where it's fast",
        feed="currents",
        knobs=currents.KNOBS,
    ),
    "satellites": LiveScene(
        satellites.satellites,
        satellites.FPS,
        "Space",
        "Starlink, the space stations and GPS, where they are now, lit by the Sun",
        feed="satellites",
        knobs=satellites.KNOBS,
    ),
    "nukes": LiveScene(
        explosions.frames,
        explosions.FPS,
        "Earth",
        "Every nuclear explosion, 1945 to 2017, a year a second",
        knobs=explosions.KNOBS,
    ),
    "wars": LiveScene(
        wars.frames,
        wars.FPS,
        "Earth",
        "The major wars since 1914, a year a second",
        knobs=wars.KNOBS,
    ),
    "weather": LiveScene(
        weather_live.frames,
        weather_live.FPS,
        "Earth",
        "The weather at home, live: drifting clouds, rain, stars",
        feed="weather",
    ),
    "daynight": LiveScene(
        _daynight,
        1,
        "Earth",
        "Where it is day and night right now, lit by the real Sun",
        clock=True,
    ),
    "daylapse": LiveScene(
        _daylapse,
        10,
        "Earth",
        "A day of sunlight in 24 s; the clock is in local time",
        clock=True,
    ),
    "moon": LiveScene(
        sky.moon, 2, "Earth", "Tonight's Moon in its phase, and where it is in your sky", clock=True
    ),
    "iss": LiveScene(
        sky.iss,
        2,
        "Earth",
        "The space station now, lighting up when it passes home",
        clock=True,
        feed="iss",
    ),
    "orrery": LiveScene(
        extras.orrery,
        10,
        "Earth",
        "The planets where they are today, then a year in 18 s",
        clock=True,
    ),
    "daylight": LiveScene(
        daylight.daylight,
        daylight.FPS,
        "Earth",
        "Today's arc of the Sun and the day lengths through the year",
        clock=True,
    ),
    "tides": LiveScene(
        tides.tides,
        tides.FPS,
        "Earth",
        "The tide at the sea nearest home, rising and falling",
        clock=True,
        feed="tide",
    ),
    "mercury": LiveScene(
        smooth(planets.mercury, 720), 16, "Space", "Mercury turning, its craters' rays bright"
    ),
    "venus": LiveScene(
        smooth(planets.venus, 720), 16, "Space", "Venus's clouds of acid, turning backwards"
    ),
    "mars": LiveScene(
        smooth(planets.mars, 480), 16, "Space", "Mars turning: red dust, dark rock, polar ice"
    ),
    "jupiter": LiveScene(
        smooth(planets.jupiter, 320), 16, "Space", "Jupiter's belts and zones and the Red Spot"
    ),
    "saturn": LiveScene(
        smooth(planets.saturn, 320), 16, "Space", "Saturn and its rings, tilted towards us"
    ),
    "uranus": LiveScene(
        smooth(planets.uranus, 480), 16, "Space", "Uranus on its side, pole to the Sun, ringed"
    ),
    "neptune": LiveScene(
        smooth(planets.neptune, 360), 16, "Space", "Neptune's deep blue and its white clouds"
    ),
    "milkyway": LiveScene(
        Continuous(galaxy.milky_way),
        10,
        "Space",
        "Our galaxy from above: its bar, arms and the Sun going round",
    ),
    "pendulum": LiveScene(
        simulations.pendulum,
        20,
        "Physics",
        "Three double pendulums a hair apart: chaos",
        knobs=simulations.PENDULUM_KNOBS,
    ),
    "lorenz": LiveScene(
        lorenz, 20, "Physics", "A point tracing the Lorenz attractor", knobs=LORENZ_KNOBS
    ),
    "ising": LiveScene(
        simulations.ising,
        10,
        "Physics",
        "A magnet swept through its critical point",
        knobs=simulations.ISING_KNOBS,
    ),
    "turing": LiveScene(
        simulations.turing,
        10,
        "Physics",
        "Reaction-diffusion growing spots, worms and mazes",
        knobs=simulations.TURING_KNOBS,
    ),
    "brownian": LiveScene(
        simulations.brownian,
        15,
        "Physics",
        "A grain jostled by molecules into a random walk",
        knobs=simulations.BROWNIAN_KNOBS,
    ),
    "pond": LiveScene(pond, 10, "Physics", "Raindrops on a pond, by the wave equation"),
    "flames": LiveScene(flames, 10, "Physics", "A heat simulation of flames in the wind"),
    "blackhole": LiveScene(
        smooth(physics.black_hole, 64), 12, "Physics", "A hot spot orbiting a black hole"
    ),
    "vortex": LiveScene(smooth(physics.vortex, 48), 12, "Physics", "Whirls shed behind a cylinder"),
    "ripples": LiveScene(
        smooth(physics.ripples, 48), 12, "Physics", "Two-source interference on water"
    ),
    "pendulumwave": LiveScene(
        smooth(classical.pendulum_wave, 480),
        12,
        "Physics",
        "Twenty pendulums drifting into waves and back in line",
    ),
    "standing": LiveScene(
        smooth(classical.standing, 576),
        12,
        "Physics",
        "A string's standing waves, modes 1 to 4, with nodes",
    ),
    "chladni": LiveScene(
        classical.chladni, 10, "Physics", "Sand on a vibrating plate finding the still lines"
    ),
    "doppler": LiveScene(
        smooth(classical.doppler, 360),
        12,
        "Physics",
        "The Doppler effect, the sound barrier and a Mach cone",
    ),
    "kepler": LiveScene(
        smooth(classical.kepler, 192), 12, "Physics", "A planet sweeping equal areas in equal times"
    ),
    "gas": LiveScene(
        classical.gas, 15, "Physics", "Molecules colliding into the Maxwell-Boltzmann curve"
    ),
    "optics": LiveScene(
        smooth(classical.optics, 120),
        12,
        "Physics",
        "Light bending out of glass, then totally reflected",
    ),
    "decay": LiveScene(
        nuclear.decay, 10, "Physics", "Atoms decaying at random, halving every half-life"
    ),
    "fission": LiveScene(
        nuclear.chain_reaction,
        10,
        "Physics",
        "A fission chain reaction fizzling, then running away",
        knobs=nuclear.CHAIN_KNOBS,
    ),
    "schrodinger": LiveScene(
        wavefunction.frames, 10, "Quantum", "A wavefunction in a random landscape, measured"
    ),
    "tunnelling": LiveScene(
        wavefunction.tunnelling, 10, "Quantum", "A wave packet tunnelling through barriers"
    ),
    "grover": LiveScene(
        algorithms.grover,
        10,
        "Quantum",
        "Grover's search finds one of 16, measured again and again",
    ),
    "shor": LiveScene(algorithms.shor, 10, "Quantum", "Shor's algorithm factoring 15 = 3 x 5"),
    "qwalk": LiveScene(
        algorithms.walk, 10, "Quantum", "A quantum walk outrunning a classical random walk"
    ),
    "secret": LiveScene(
        algorithms.secret, 10, "Quantum", "Bernstein-Vazirani: four hidden bits in one query"
    ),
    "teleport": LiveScene(
        algorithms.teleport,
        10,
        "Quantum",
        "Teleporting a qubit with an entangled pair and two bits",
    ),
    "orbitals": LiveScene(
        orbitals.orbitals, 10, "Quantum", "Hydrogen's orbitals built up one measurement at a time"
    ),
    "cat": LiveScene(
        smooth(quantum.cat, 64), 12, "Quantum", "A Schrodinger cat state turning in phase space"
    ),
    "entangle": LiveScene(
        smooth(quantum.entangle, 64), 12, "Quantum", "Two qubits entangling and back again"
    ),
    "wreath": LiveScene(
        _wreath,
        10,
        "Christmas",
        "Today's Advent wreath, the flames flickering live",
        clock=True,
    ),
    "snowflake": LiveScene(
        growth.snowflake, 10, "Christmas", "A snowflake growing from vapour, plates or branches"
    ),
    "snowfall": LiveScene(
        extras.snowfall, 10, "Christmas", "Snow settling on a village, a sleigh now and then"
    ),
    "countdown": LiveScene(
        extras.countdown, 4, "Christmas", "Days, hours and minutes until Christmas", clock=True
    ),
    "fourier": LiveScene(
        extras.fourier, 15, "Maths", "Circles on circles drawing a heart, a star and a tree"
    ),
    "julia": LiveScene(
        Continuous(fractals.julia), 10, "Maths", "Julia sets gliding between famous values of c"
    ),
    "newton": LiveScene(
        fractals.newton, 10, "Maths", "Newton's method on a cubic: whose root wins where"
    ),
    "chaosgame": LiveScene(
        fractals.chaos_game,
        15,
        "Maths",
        "Random jumps that draw a Sierpinski triangle and more",
        knobs=fractals.CHAOS_KNOBS,
    ),
    "mandelbrot": LiveScene(
        Continuous(extras.mandelbrot), 12, "Maths", "A slow dive into the Mandelbrot set"
    ),
    "burningship": LiveScene(
        chaos.burning_ship, 8, "Maths", "A dive into the Burning Ship's armada of little ships"
    ),
    "lyapunov": LiveScene(
        chaos.lyapunov, 10, "Maths", "Order and chaos when r takes turns: Lyapunov fractals"
    ),
    "bifurcation": LiveScene(
        chaos.bifurcation, 10, "Maths", "The logistic map's road to chaos, column by column"
    ),
    "clifford": LiveScene(
        chaos.clifford, 10, "Maths", "A cloud of points folding through strange attractors"
    ),
    "lsystem": LiveScene(
        growth.lsystem, 12, "Maths", "Rewriting rules growing a plant, a fir and a dragon"
    ),
    "fern": LiveScene(growth.fern, 10, "Maths", "Barnsley's fern, leaflets of leaflets, swaying"),
    "apollonian": LiveScene(
        growth.apollonian, 10, "Maths", "Circles packed in circles by Descartes' theorem"
    ),
    "epicycles": LiveScene(
        epicycles.epicycles, 15, "Maths", "Circles on circles tracing pictures' outlines"
    ),
    "wolfram": LiveScene(
        automata.wolfram, 10, "Maths", "Wolfram's rules 30, 90, 110 and more, row by row"
    ),
    "ant": LiveScene(automata.ant, 10, "Maths", "Langton's ant: chaos, then a highway"),
    "ulam": LiveScene(
        automata.ulam, 10, "Maths", "Primes on Ulam's spiral, lining up on diagonals"
    ),
    "sorting": LiveScene(
        extras.sorting, 20, "Computing", "Bubble, insertion, quick and merge sort at work"
    ),
    "otto": LiveScene(
        smooth(engines.otto, 96),
        12,
        "Machines",
        "A four-stroke petrol engine: suck, squeeze, bang, blow",
    ),
    "diesel": LiveScene(
        smooth(engines.diesel, 96),
        12,
        "Machines",
        "A diesel: air squeezed so hot the fuel lights itself",
    ),
    "twostroke": LiveScene(
        smooth(engines.two_stroke, 48),
        12,
        "Machines",
        "A two-stroke: ports, not valves, and a bang every turn",
    ),
    "wankel": LiveScene(
        smooth(engines.wankel, 48),
        12,
        "Machines",
        "A Wankel rotor carrying three pockets of gas round",
    ),
    "inline4": LiveScene(
        smooth(engines.inline_four, 96),
        12,
        "Machines",
        "Four cylinders firing in the order 1-3-4-2",
    ),
    "radial": LiveScene(
        smooth(engines.radial, 96),
        12,
        "Machines",
        "A seven-cylinder radial firing every other cylinder",
    ),
    "jet": LiveScene(
        smooth(engines.jet, 128),
        12,
        "Machines",
        "A jet engine: squeeze, burn, spin the turbine, thrust",
    ),
    "stirling": LiveScene(
        smooth(engines.stirling, 48),
        12,
        "Machines",
        "A Stirling engine running on a flame from outside",
    ),
    "fourierseries": LiveScene(
        smooth(maths.fourier_series, 288),
        12,
        "Maths",
        "A square wave built from sine waves, one at a time",
    ),
    "galton": LiveScene(
        maths.galton,
        12,
        "Maths",
        "Balls bouncing through pegs into a bell curve",
        knobs=maths.GALTON_KNOBS,
    ),
    "montecarlo": LiveScene(
        maths.monte_carlo, 10, "Maths", "Pi from random darts in a quarter circle"
    ),
    "hilbert": LiveScene(
        smooth(maths.hilbert, 960), 12, "Maths", "Hilbert's curve filling a square, order by order"
    ),
    "tesseract": LiveScene(
        smooth(maths.tesseract, 240), 12, "Maths", "A four-dimensional cube turning inside out"
    ),
    "sieve": LiveScene(maths.sieve, 10, "Maths", "The sieve of Eratosthenes finding primes to 400"),
    "collatz": LiveScene(maths.collatz, 10, "Maths", "Collatz sequences climbing and falling to 1"),
    "pascal": LiveScene(
        maths.pascal, 6, "Maths", "Pascal's triangle by remainders: Sierpinski and more"
    ),
    "maze": LiveScene(
        computing.maze, 15, "Computing", "A maze carved, then solved by BFS and by A*"
    ),
    "adder": LiveScene(
        computing.adder, 4, "Computing", "Binary addition, carries rippling bit by bit"
    ),
    "busybeaver": LiveScene(
        computing.busy_beaver, 8, "Computing", "Busy beaver Turing machines running until they halt"
    ),
    "boids": LiveScene(
        computing.boids,
        15,
        "Computing",
        "A flock from three simple rules, and a hawk",
        knobs=computing.BOIDS_KNOBS,
    ),
    "hanoi": LiveScene(
        smooth(computing.hanoi, 1512), 12, "Computing", "The Towers of Hanoi solved by recursion"
    ),
    "pythagoras": LiveScene(
        smooth(maths.pythagoras, 264),
        12,
        "Maths",
        "Pythagoras' theorem proved by sliding four triangles",
    ),
    "epidemic": LiveScene(
        biology.epidemic,
        8,
        "Life",
        "An epidemic sweeping a town, then herd immunity",
        knobs=biology.EPIDEMIC_KNOBS,
    ),
    "predators": LiveScene(
        smooth(biology.lotka_volterra, 240),
        12,
        "Life",
        "Rabbits and foxes rising and falling in turn",
    ),
    "dna": LiveScene(smooth(biology.dna, 360), 12, "Life", "DNA unzipping and copying itself"),
    "steam": LiveScene(
        smooth(engines.steam, 60),
        12,
        "Machines",
        "A double-acting steam engine and its slide valve",
    ),
    "rocket": LiveScene(
        smooth(engines.rocket, 96), 12, "Machines", "A rocket nozzle: subsonic, sonic, supersonic"
    ),
    "gears": LiveScene(
        smooth(mechanisms.gears, 96),
        12,
        "Machines",
        "Planetary gears: sun, planets, carrier and ring",
    ),
    "escapement": LiveScene(
        smooth(mechanisms.escapement, 36),
        12,
        "Machines",
        "A pendulum clock's escapement ticking a tooth at a time",
    ),
    "geneva": LiveScene(
        smooth(mechanisms.geneva, 192),
        12,
        "Machines",
        "A Geneva drive turning steady motion into steps",
    ),
    "peaucellier": LiveScene(
        smooth(mechanisms.peaucellier, 96),
        12,
        "Machines",
        "Peaucellier's linkage drawing a perfect straight line",
    ),
    "jansen": LiveScene(
        smooth(mechanisms.jansen, 72), 12, "Machines", "A leg of Theo Jansen's Strandbeest walking"
    ),
    "generator": LiveScene(
        smooth(mechanisms.generator, 72),
        12,
        "Machines",
        "A coil turning between magnets makes alternating current",
    ),
    "dcmotor": LiveScene(
        smooth(mechanisms.dc_motor, 72),
        12,
        "Machines",
        "A DC motor: the commutator keeps the coil turning",
    ),
    "differential": LiveScene(
        smooth(mechanisms.differential, 240),
        12,
        "Machines",
        "A car's differential letting the outer wheel turn faster",
    ),
    "boxer": LiveScene(
        smooth(engines.boxer, 64), 12, "Machines", "A boxer twin: flat, balanced, an even beat"
    ),
    "vtwin": LiveScene(
        smooth(engines.v_twin, 64), 12, "Machines", "A 45 degree V-twin and its uneven beat"
    ),
    "rainbow": LiveScene(
        smooth(classical.rainbow, 240 * classical.ORDERS),
        12,
        "Physics",
        "Light in a raindrop: the first three rainbows, and why the first is at 42 degrees",
    ),
    "lens": LiveScene(
        smooth(classical.lens, 120), 12, "Physics", "A lens forming an image, upside down"
    ),
    "peano": LiveScene(
        smooth(maths.peano, 480), 12, "Maths", "Peano's space-filling curve drawing itself"
    ),
    "dijkstra": LiveScene(
        computing.dijkstra,
        12,
        "Computing",
        "Dijkstra's cheapest way across forest and marsh",
    ),
    "bresenham": LiveScene(
        computing.lines_and_circles,
        12,
        "Computing",
        "Bresenham drawing lines and circles a pixel at a time",
    ),
    "hashtable": LiveScene(
        computing.hash_table, 12, "Computing", "Keys hashed into buckets, chains growing"
    ),
    "bloom": LiveScene(
        computing.bloom, 8, "Computing", "A Bloom filter filling up, false positives rising"
    ),
    "life": LiveScene(life, 6, "Ambient", "The Game of Life on a wrapping board"),
    "aurora": LiveScene(aurora, 10, "Ambient", "Northern lights with substorms over a hill"),
    "startrails": LiveScene(
        startrails, 10, "Ambient", "The night sky wheeling round Polaris in star trails"
    ),
    "aquarium": LiveScene(aquarium, 10, "Ambient", "Fish wandering through blue water"),
    "matrix": LiveScene(matrix, 10, "Ambient", "Digital rain that never repeats"),
    "spiral": LiveScene(
        smooth(ambient.spiral, 48), 12, "Ambient", "A rainbow spiral turning smoothly"
    ),
}


def frames(
    name: str,
    seed: int | None = None,
    home: daynight.Point | None = None,
    now: Callable[[], datetime] = daynight.now,
    weather: Callable[[], weather_live.Weather | None] = lambda: None,
    flag: str | None = None,
    iss: Callable[[], sky.Track | None] = lambda: None,
    tide: Callable[[], tides.Tide | None] = lambda: None,
    world_weather: Callable[[], globe.Globe | None] = lambda: None,
    earthquakes: Callable[[], tuple[quakes.Quake, ...] | None] = lambda: None,
    ocean: Callable[[], currents.Currents | None] = lambda: None,
    orbits: Callable[[], tuple[satellites.Orbit, ...] | None] = lambda: None,
    settings: Settings | None = None,
) -> Frames:
    """A scene's frames: random ones from `seed`, clock ones lit for `home` at `now`.
    The feeds return their latest data at each frame, or None while it isn't known:
    `weather` (shown with `flag`), `iss`, the space station's track, `tide`, the
    sea levels nearest home, `world_weather`, the weather all over the Earth,
    `earthquakes`, the last month's, `ocean`, the sea's currents, and `orbits`,
    the satellites'. A scene with knobs reads them from `settings`,
    which may be turned while it runs."""
    scene = SCENES[name]
    if scene.feed == "globe":  # the world's weather: the timelapse or the clouds now
        rng = random.Random(seed)
        return scene.frames(home, now, world_weather, rng, settings or Settings())
    if scene.feed == "quakes":
        return scene.frames(home, now, earthquakes, settings or Settings())
    if scene.feed in ("currents", "satellites"):
        feed = ocean if scene.feed == "currents" else orbits
        return scene.frames(home, now, feed, random.Random(seed), settings or Settings())
    if scene.knobs:
        return scene.frames(random.Random(seed), settings or Settings())
    if scene.feed == "weather":
        return scene.frames(weather, random.Random(seed), flag)
    if scene.feed == "iss":
        return scene.frames(home, now, iss)
    if scene.feed == "tide":
        return scene.frames(home, now, tide)
    return scene.frames(home, now) if scene.clock else scene.frames(random.Random(seed))


def timeline(name: str, seed: int | None = None, **kw: object) -> Timeline:
    """A scene's picture at any moment, in steps of its own pace (see `frames` for
    the arguments): drawn at that very moment if it can be, else stepped."""
    scene = SCENES[name]
    if isinstance(scene.frames, Continuous) and not (scene.clock or scene.feed):
        return scene.frames.make(random.Random(seed))
    return stepped(frames(name, seed, **kw))  # type: ignore[arg-type]
