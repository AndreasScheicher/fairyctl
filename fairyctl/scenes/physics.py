"""Physics as eight-frame loops: the Lorenz attractor, a black hole, a vortex street
behind a cylinder, interfering ripples and the double slit experiment.

Each picks something in the physics that really repeats, so the loop is seamless:
the attractor's symmetry, an orbit, the shedding of vortices, a wave's period.
"""

from __future__ import annotations

import math
import random
from functools import cache

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue

FRAMES = curtain.ANIMATION_SLOTS
SIZE = curtain.CURTAIN_COLUMNS
CENTRE = (SIZE - 1) / 2


def _blank() -> list[list[RGB]]:
    return [[OFF] * SIZE for _ in range(SIZE)]


def _turn(step: int) -> float:
    return step % FRAMES / FRAMES


# Lorenz attractor ------------------------------------------------------------------

SIGMA, RHO, BETA = 10.0, 28.0, 8 / 3


def _lorenz_step(p: tuple[float, float, float], dt: float) -> tuple[float, float, float]:
    """One Runge-Kutta step of the Lorenz equations."""

    def slope(x: float, y: float, z: float) -> tuple[float, float, float]:
        return SIGMA * (y - x), x * (RHO - z) - y, x * y - BETA * z

    def plus(a, b, h):
        return tuple(ai + h * bi for ai, bi in zip(a, b, strict=True))

    k1 = slope(*p)
    k2 = slope(*plus(p, k1, dt / 2))
    k3 = slope(*plus(p, k2, dt / 2))
    k4 = slope(*plus(p, k3, dt))
    return tuple(
        pi + dt / 6 * (a + 2 * b + 2 * c + d)
        for pi, a, b, c, d in zip(p, k1, k2, k3, k4, strict=True)
    )  # type: ignore[return-value]


@cache
def lorenz_points(count: int = 600, dt: float = 0.01) -> tuple[tuple[float, float, float], ...]:
    """Points along the attractor, made exactly symmetric: the equations don't change
    when x and y both flip sign, so each point gets its mirror image too."""
    p = (1.0, 1.0, 1.0)
    for _ in range(3000):  # settle onto the attractor
        p = _lorenz_step(p, dt)
    points = []
    for _ in range(count):
        p = _lorenz_step(p, dt)
        points.append(p)
        points.append((-p[0], -p[1], p[2]))
    return tuple(points)


def lorenz(step: int) -> curtain.Grid:
    """The butterfly turning round its upright axis, coloured by depth: red in front,
    blue at the back. Turned half a circle it looks the same, thanks to its symmetry,
    so eight frames of half a turn loop seamlessly."""
    angle = math.pi * _turn(step)
    cos, sin = math.cos(angle), math.sin(angle)
    nearest: dict[tuple[int, int], float] = {}
    for x, y, z in lorenz_points():
        across = x * cos - y * sin
        depth = x * sin + y * cos  # larger is nearer
        column = round((across + 21) * (SIZE - 1) / 42)
        row = round((44 - z) * (SIZE - 1) / 36)
        spot = (column, row)
        if 0 <= column < SIZE and 0 <= row < SIZE and depth > nearest.get(spot, -math.inf):
            nearest[spot] = depth
    grid = _blank()
    for (column, row), depth in nearest.items():
        share = min(max((depth + 12) / 24, 0), 1)  # 0 far, 1 near
        grid[row][column] = hue(240 - 240 * share)
    return grid


# Black hole ------------------------------------------------------------------------

RING_RADIUS = 5.5
RING_WIDTH = 1.6
HOLE_STARS = ((1, 2), (17, 1), (3, 16), (18, 14), (15, 18), (2, 9))


def black_hole(step: int) -> curtain.Grid:
    """The glowing ring round a black hole's shadow, as in the first photos of one:
    brighter at the bottom, where the gas comes towards us, with a hot spot orbiting.
    Brightness can only be shown as colour, so it runs red, orange, yellow, white."""
    grid = _blank()
    orbit = 2 * math.pi * _turn(step)
    for index, (x, y) in enumerate(HOLE_STARS):
        if (step + index * 3) % 4:
            grid[y][x] = WHITE
    for y in range(SIZE):
        for x in range(SIZE):
            dx, dy = x - CENTRE, y - CENTRE
            off_ring = abs(math.hypot(dx, dy) - RING_RADIUS)
            if off_ring > RING_WIDTH:
                continue
            angle = math.atan2(dy, dx)  # y grows downwards, so pi/2 is the bottom
            glow = 0.45 + 0.4 * math.cos(angle - math.pi / 2)
            apart = math.remainder(angle - orbit, 2 * math.pi)
            glow += 0.6 * math.exp(-(apart**2) / 0.25)
            glow *= 1 - 0.35 * off_ring / RING_WIDTH
            grid[y][x] = _glow_colour(glow)
    return grid


def _glow_colour(glow: float) -> RGB:
    for limit, colour in ((0.3, hue(0)), (0.55, hue(15)), (0.8, hue(30)), (1.05, hue(48))):
        if glow < limit:
            return colour
    return WHITE


# Vortex street ---------------------------------------------------------------------

CYLINDER = (3.5, CENTRE, 1.8)  # x, y, radius
VORTEX_GAP = 4  # columns between vortices; two of them pass per loop, one a frame
STREAM_ROWS = (1, 18)


def vortex(step: int) -> curtain.Grid:
    """A von Karman vortex street: water flowing right past a cylinder sheds whirls
    from alternate sides, red ones turning one way, blue the other. They drift
    downstream one column a frame, growing and spreading out as they go."""
    grid = _blank()
    cx, cy, radius = CYLINDER
    for y in range(SIZE):
        for x in range(SIZE):
            spin = _vorticity(x, y, step)
            if spin > 0.55:
                grid[y][x] = hue(0)
            elif spin > 0.3:
                grid[y][x] = hue(30)
            elif spin < -0.55:
                grid[y][x] = hue(230)
            elif spin < -0.3:
                grid[y][x] = hue(190)
            if math.hypot(x - cx, y - cy) <= radius:
                grid[y][x] = WHITE
    for y in STREAM_ROWS:  # the free stream: tracer dots, one column a frame
        for x in range(SIZE):
            if (x - step) % FRAMES == 0:
                grid[y][x] = WHITE
    return grid


def _vorticity(x: float, y: float, step: int) -> float:
    cx, cy, radius = CYLINDER
    total = 0.0
    for k in range(-2, SIZE // VORTEX_GAP + 3):  # every whirl that can reach the picture
        vx = k * VORTEX_GAP + step % FRAMES
        downstream = vx - (cx + radius)
        if downstream < 0:
            continue
        side = 1 if k % 2 else -1  # above the middle and red, or below and blue
        vy = cy - side * (1.6 + 0.12 * downstream)
        size = 1.35 + 0.08 * downstream
        grow = min(downstream / 3, 1)  # a new whirl winds up behind the cylinder
        total += side * grow * math.exp(-((x - vx) ** 2 + (y - vy) ** 2) / size**2)
    return total


# Ripples ---------------------------------------------------------------------------

SOURCES = ((6.5, CENTRE), (12.5, CENTRE))
WAVELENGTH = 4.0
QUIET = 0.7  # below this amplitude the two waves cancel: a dark line


def ripples(step: int) -> curtain.Grid:
    """Two stones dropped in a pond: rings spread from each, and where crest meets
    trough they cancel, leaving dark lines that stay put while the waves run out
    between them."""
    grid = _blank()
    phase = 2 * math.pi * _turn(step)
    for y in range(SIZE):
        for x in range(SIZE):
            near, far = (math.hypot(x - sx, y - sy) for sx, sy in SOURCES)
            # The sum of the two waves is an amplitude that stays put times a wave
            # that runs outwards at the average distance.
            amplitude = abs(2 * math.cos(math.pi * (near - far) / WAVELENGTH))
            if amplitude < QUIET:
                continue
            wave = math.sin(math.pi * (near + far) / WAVELENGTH - phase)
            grid[y][x] = _water(wave)
    return grid


def _water(wave: float) -> RGB:
    """A wave's height from -1 to 1 as colour: white crests, cyan, blue troughs."""
    return WHITE if wave > 0.6 else hue(190) if wave > -0.2 else hue(235)


# Double slit -----------------------------------------------------------------------

BARRIER_X = 5
SLITS = (6, 13)  # rows of the two openings in the barrier
SCREEN_X = SIZE - 1
SLIT_WAVELENGTH = 4.0  # half a pixel a frame


def double_slit(step: int) -> curtain.Grid:
    """Young's double slit: straight waves come from the left and hit a wall with
    two slits. Each slit sends out rings that interfere, leaving dark lines where
    they cancel. The screen on the right shows the bright and dark fringes."""
    grid = _blank()
    phase = 2 * math.pi * _turn(step)
    k = 2 * math.pi / SLIT_WAVELENGTH
    for y in range(SIZE):
        for x in range(BARRIER_X):
            grid[y][x] = _water(math.sin(k * x - phase))
        grid[y][BARRIER_X] = OFF if y in SLITS else hue(30)
        for x in range(BARRIER_X + 1, SIZE):
            near, far = (math.hypot(x - BARRIER_X, y - slit) for slit in SLITS)
            # Both slits are lit by the same wave, so they send out rings in step.
            # Their sum is a standing factor times a wave running at the average distance.
            standing = math.cos(k * (near - far) / 2)
            if x == SCREEN_X:
                brightness = standing**2  # what the screen collects over time
                grid[y][x] = WHITE if brightness > 0.7 else hue(50) if brightness > 0.3 else OFF
            elif abs(2 * standing) >= QUIET:
                running = math.sin(k * (BARRIER_X + (near + far) / 2) - phase)
                grid[y][x] = _water(running if standing > 0 else -running)
    return grid


# Flames (a heat simulation) --------------------------------------------------------

HEAT_MAX = 10
WARM_UP = 3 * FRAMES  # more than SIZE frames, so the start is forgotten


def _flame_rule(x: int, y: int, step: int) -> tuple[int, int]:
    """(sideways drift, cooling) for a pixel in a frame. The same for step and step+8,
    which is what makes the simulation loop."""
    rng = random.Random(hash((x, y, step % FRAMES)))
    return rng.choice((-1, 0, 0, 1)), rng.choice((0, 0, 1, 1, 1, 2))


@cache
def flame_heat() -> tuple[tuple[tuple[int, ...], ...], ...]:
    """Heat per pixel for eight frames. A hidden row below the picture is always at
    HEAT_MAX. Each frame, every pixel takes the heat from just below it, shifted a
    little to the side, and cools by a random amount.

    Every pixel's heat comes from the bottom row within SIZE frames, so once the
    simulation has run that long it only depends on the random choices of the last
    frames. Those repeat every eight frames, so the flames do too."""
    heat = [[0] * SIZE for _ in range(SIZE)] + [[HEAT_MAX] * SIZE]
    frames = []
    for step in range(WARM_UP + FRAMES):
        new = [[0] * SIZE for _ in range(SIZE)] + [[HEAT_MAX] * SIZE]
        for y in range(SIZE):
            for x in range(SIZE):
                side, cooling = _flame_rule(x, y, step)
                new[y][x] = max(heat[y + 1][(x - side) % SIZE] - cooling, 0)
        heat = new
        if step >= WARM_UP:
            frames.append(tuple(tuple(row) for row in heat[:SIZE]))
    return tuple(frames)


def flames(step: int) -> curtain.Grid:
    """Flames from a heat simulation: white-hot at the base, then yellow, orange, red."""
    heat = flame_heat()[step % FRAMES]
    return [[_heat_colour(h) for h in row] for row in heat]


def _heat_colour(heat: int) -> RGB:
    if heat <= 0:
        return OFF
    if heat >= HEAT_MAX - 1:
        return WHITE
    return hue((0, 0, 8, 15, 22, 30, 38, 45, 52)[heat - 1])
