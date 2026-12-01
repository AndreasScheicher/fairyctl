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
    ambient,
    daynight,
    earth_map,
    physics,
    quantum,
    simulations,
    wavefunction,
)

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
LORENZ_BANDS = 8  # tail colours; a band at a time changes, which keeps the stream small


def lorenz(rng: random.Random) -> Frames:
    """One point following the Lorenz equations, live: a white head with a tail
    that cools from yellow through red to blue, seen along the y axis so both wings
    of the butterfly show side by side. The path is chaotic, so it never repeats."""
    p = (rng.uniform(-1, 1), rng.uniform(-1, 1), 20.0)
    tail: deque[tuple[float, float, float]] = deque(maxlen=LORENZ_TAIL)
    while True:
        for _ in range(LORENZ_STEPS):
            p = physics._lorenz_step(p, 0.01)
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
    add up and cancel. Crests are white, the water cyan, and troughs deep blue."""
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


def _pond_colour(height: float) -> RGB:
    return WHITE if height > 0.12 else hue(190) if height > -0.12 else hue(235)


# Earth -----------------------------------------------------------------------------

EARTH_TILT = 0.0  # degrees the north pole leans towards us: 0 is the Sun's view at an equinox
EARTH_TURN = 0.75  # degrees of longitude per frame: a day in 30 s at 16 fps
EARTH_SAMPLES = 4  # per side of a pixel, so coastlines move smoothly
EARTH_RADIUS = SIZE / 2 - 1  # pixels: a margin all round for the atmosphere
ARCTIC_ICE = 78  # degrees north: the Arctic Ocean's sea ice, even in late summer
EARTH_COLOURS = {".": hue(225), "#": hue(110), "d": hue(40), "i": WHITE}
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


def earth(rng: random.Random) -> Frames:
    """The Earth turning, as seen from the Sun at an equinox: the axis upright and the
    equator across the middle. Oceans, green land, deserts and ice from a real map
    (Natural Earth), the Arctic's sea ice, a thin rim of atmosphere, and stars that
    flash up for a moment here and there in the dark."""
    full = EARTH_SAMPLES * EARTH_SAMPLES
    samples = _earth_samples()
    space = [i for i, s in enumerate(samples) if not s]
    stars: dict[int, int] = {}  # pixel: frames left to shine
    centre = rng.uniform(-180, 180)  # the longitude facing us
    while True:
        if rng.random() < STAR_CHANCE:
            stars[rng.choice(space)] = rng.randint(*STAR_FRAMES)
        frame = []
        for i, points in enumerate(samples):
            if len(points) * 2 < full:  # mostly space
                frame.append(ATMOSPHERE if points else WHITE if i in stars else OFF)
                continue
            counts: dict[str, int] = {}
            for lat, lon in points:
                kind = _surface(lat, centre + lon)
                counts[kind] = counts.get(kind, 0) + 1
            frame.append(EARTH_COLOURS[max(counts, key=lambda k: (counts[k], k != "."))])
        yield [frame[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]
        stars = {i: left - 1 for i, left in stars.items() if left > 1}
        centre -= EARTH_TURN  # the ground turns east, so the Sun's longitude falls


# Aurora ----------------------------------------------------------------------------

AURORA_GREEN = hue(120)  # oxygen, 100 to 200 km up: the everyday colour
AURORA_PINK = hue(320)  # nitrogen at the lower edge, in strong displays
AURORA_TOPS = (hue(0), hue(285), hue(250))  # red oxygen high up, violet and blue nitrogen
SUBSTORM_CHANCE = 0.006  # per frame: one every 15 s or so at 10 fps
SUBSTORM_FADE = 0.97  # activity left after each frame of a substorm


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
    """Northern lights over a snowy hill. Most of the time a green curtain drifts
    slowly, its folds moving and its rays sliding along it. Now and then a substorm
    breaks out: the rays race and grow, the lower edge turns pink and the tops dance
    in red, violet and blue, then it calms down again over a few seconds."""
    folds, rays, heights = _Noise(rng), _Noise(rng), _Noise(rng)
    stars = [(rng.randrange(SIZE), rng.randrange(0, 12)) for _ in range(9)]
    activity, drift, t = 0.0, 0.0, 0.0
    while True:
        if rng.random() < SUBSTORM_CHANCE:
            activity = 1.0
        activity *= SUBSTORM_FADE
        storm = max(activity, 0.12 * heights(t / 40))  # a calm curtain keeps moving a little
        drift += 0.04 + 0.5 * activity  # the rays slide along the curtain, fast in a storm
        t += 1
        canvas = render.Canvas()
        for x, y in stars:
            if rng.random() < 0.97:
                canvas.set(x, y, WHITE)
        tops = AURORA_TOPS[int(t / 3) % len(AURORA_TOPS)]  # the dancing colour changes
        for x in range(SIZE):
            # The curtain's hem folds deeply and slowly, between rows 6 and 13.
            bottom = round(
                9.5 + 6 * (folds(x / 6 + t / 70) - 0.5) + 3 * (folds(x / 3 - t / 45) - 0.5)
            )
            ray = rays(x * 0.6 - drift)
            height = round((2 + 7 * ray) * (0.7 + 1.2 * storm))
            for k in range(height + 1):
                y = bottom - k
                # Strong rays are dense, weak ones leave gaps, and all thin out upwards.
                density = (0.25 + 0.75 * ray) * (1 - k / (height + 1)) ** 0.5
                if k and rng.random() > density:
                    continue
                if activity > 0.35 and k <= 1:
                    colour = AURORA_PINK
                elif activity > 0.35 and k >= height - 1 and height > 5:
                    colour = tops
                else:
                    colour = AURORA_GREEN
                canvas.set(x, y, colour)
        land = ambient.LANDSCAPE
        canvas.bitmap(0, SIZE - len(land), land, {"g": hue(120), "W": WHITE})
        yield canvas.grid()


# Aquarium --------------------------------------------------------------------------

WATER = hue(230)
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
    """A reef tank: four fish wander about on their own, each at its own pace,
    turning round, changing depth and sometimes stopping to hover, over swaying
    weed and sand, with now and then a stream of bubbles rising."""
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
        canvas.fill(0, 0, SIZE, SIZE, WATER)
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
    (or None) and a function that returns the time now."""

    frames: Callable[..., Frames]
    fps: float
    group: str
    about: str
    brightness: int = 100
    clock: bool = False


# Loops drawn finely: some loop scenes move continuously, so a stream can draw them
# at many more steps than the light's 8 frames, and they glide instead of jumping.


def smooth(draw: Callable[[float], curtain.Grid], per_loop: int) -> Callable[..., Frames]:
    """A loop scene's frames, drawn `per_loop` times per loop instead of 8."""

    def frames(_: random.Random) -> Frames:
        step = 0
        while True:
            yield draw(step * ambient.FRAMES / per_loop)
            step = (step + 1) % per_loop

    return frames


DAYLAPSE_STEP = timedelta(minutes=6)  # a day in 24 s at 10 fps


def _daynight(home: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    return daynight.frames(now, home)


def _daylapse(home: daynight.Point | None, now: Callable[[], datetime]) -> Frames:
    return daynight.frames(daynight.timelapse(now(), DAYLAPSE_STEP), home)


SCENES: dict[str, LiveScene] = {
    "earth": LiveScene(
        earth, 16, "Earth", "The Earth turning as seen from the Sun, with deserts and ice"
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
        "A whole day of sunlight sweeping the map in 24 seconds",
        clock=True,
    ),
    "pendulum": LiveScene(
        simulations.pendulum, 20, "Physics", "Three double pendulums a hair apart: chaos"
    ),
    "lorenz": LiveScene(lorenz, 20, "Physics", "A point tracing the Lorenz attractor"),
    "ising": LiveScene(
        simulations.ising, 10, "Physics", "A magnet swept through its critical point"
    ),
    "turing": LiveScene(
        simulations.turing, 10, "Physics", "Reaction-diffusion growing spots, worms and mazes"
    ),
    "brownian": LiveScene(
        simulations.brownian, 15, "Physics", "A grain jostled by molecules into a random walk"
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
    "schrodinger": LiveScene(
        wavefunction.frames, 10, "Quantum", "A wavefunction in a random landscape, measured"
    ),
    "tunnelling": LiveScene(
        wavefunction.tunnelling, 10, "Quantum", "A wave packet tunnelling through barriers"
    ),
    "cat": LiveScene(
        smooth(quantum.cat, 64), 12, "Quantum", "A Schrodinger cat state turning in phase space"
    ),
    "entangle": LiveScene(
        smooth(quantum.entangle, 64), 12, "Quantum", "Two qubits entangling and back again"
    ),
    "life": LiveScene(life, 6, "Ambient", "The Game of Life on a wrapping board"),
    "aurora": LiveScene(aurora, 10, "Ambient", "Northern lights with substorms over a hill"),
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
) -> Frames:
    """A scene's frames: random ones from `seed`, clock ones lit for `home` at `now`."""
    scene = SCENES[name]
    return scene.frames(home, now) if scene.clock else scene.frames(random.Random(seed))
