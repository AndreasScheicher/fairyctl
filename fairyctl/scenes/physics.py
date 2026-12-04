"""Physics as eight-frame loops: the Lorenz attractor, a black hole, a vortex street
behind a cylinder, interfering ripples and the double slit experiment.

Each picks something in the physics that really repeats, so the loop is seamless:
the attractor's symmetry, an orbit, the shedding of vortices, a wave's period.
The double slit is a real simulation of the wave equation, run until it settles.
"""

from __future__ import annotations

import math
import random
from functools import cache

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue, ramp

FRAMES = curtain.ANIMATION_SLOTS
SIZE = curtain.CURTAIN_COLUMNS
CENTRE = (SIZE - 1) / 2


def _blank() -> list[list[RGB]]:
    return [[OFF] * SIZE for _ in range(SIZE)]


def _turn(step: int) -> float:
    return step % FRAMES / FRAMES


# Lorenz attractor ------------------------------------------------------------------

SIGMA, RHO, BETA = 10.0, 28.0, 8 / 3


def _lorenz_step(
    p: tuple[float, float, float], dt: float, rho: float = RHO
) -> tuple[float, float, float]:
    """One Runge-Kutta step of the Lorenz equations."""

    def slope(x: float, y: float, z: float) -> tuple[float, float, float]:
        return SIGMA * (y - x), x * (rho - z) - y, x * y - BETA * z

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
        if (math.floor(step) + index * 3) % 4:  # whole steps, for streams too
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


GLOW_RED, GLOW_WHITE = 0.3, 1.05  # glow up to red, and from white on


def _glow_colour(glow: float) -> RGB:
    if glow >= GLOW_WHITE:
        return WHITE
    return ramp(0, 48, (glow - GLOW_RED) / (GLOW_WHITE - GLOW_RED))


# Vortex street ---------------------------------------------------------------------

CYLINDER = (3.5, CENTRE, 1.8)  # x, y, radius
VORTEX_GAP = 4  # columns between vortices; two of them pass per loop, one a frame
STREAM_ROWS = (1, 18)
SPIN_EDGE, SPIN_CORE = 0.3, 0.7  # a whirl's edge, and from where on it's all core


def vortex(step: int) -> curtain.Grid:
    """A von Karman vortex street: water flowing right past a cylinder sheds whirls
    from alternate sides, red ones turning one way, blue the other. They drift
    downstream one column a frame, growing and spreading out as they go."""
    grid = _blank()
    cx, cy, radius = CYLINDER
    for y in range(SIZE):
        for x in range(SIZE):
            spin = _vorticity(x, y, step)
            if abs(spin) > SPIN_EDGE:  # orange to red at the core, cyan to blue
                share = (abs(spin) - SPIN_EDGE) / (SPIN_CORE - SPIN_EDGE)
                grid[y][x] = ramp(30, 0, share) if spin > 0 else ramp(190, 230, share)
            if math.hypot(x - cx, y - cy) <= radius:
                grid[y][x] = WHITE
    for y in STREAM_ROWS:  # the free stream: tracer dots, one column a frame
        for x in range(SIZE):
            if (x - round(step)) % FRAMES == 0:  # whole steps, for streams too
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
            grid[y][x] = water(wave)
    return grid


CREST = 0.6  # above this height a wave is white


def water(wave: float) -> RGB:
    """A wave's height from -1 to 1 as colour: deep blue troughs, shading through
    azure to cyan as the water rises, and white crests."""
    if wave > CREST:
        return WHITE
    return ramp(240, 185, (wave + 1) / (CREST + 1))


# Double slit (a wave simulation) ---------------------------------------------------

BARRIER_X = 5
SLITS = (6, 13)  # rows of the two openings in the barrier
SCREEN_X = SIZE - 1
CELLS = 2  # simulation cells along each side of a pixel
BORDER = 12  # cells of absorbing border round the picture, so no wave comes back
STEPS_PER_FRAME = 2
WAVE_PERIOD = FRAMES * STEPS_PER_FRAME  # time steps per wave: one loop is one wave
WAVE_SPEED = 0.5  # cells per step, so the wavelength is 8 cells: 4 pixels
SETTLE_PERIODS = 30  # waves to send before the pattern stops changing
NODE = 0.3  # amplitude, as a share of the largest, below which a pixel is a dark line
FRINGE_DARK, FRINGE_WHITE = 0.05, 0.72  # screen brightness (share of the most) shown dark, white


def _sponge(i: int, cells: int) -> float:
    """Damping in the absorbing border: none inside, growing towards the edge."""
    depth = max(BORDER - i, i - (cells - 1 - BORDER), 0) / BORDER
    return 0.3 * depth**2


@cache
def slit_waves(count: int = FRAMES) -> tuple[tuple[tuple[float, ...], ...], ...]:
    """Simulate the wave equation through the double slit and return the wave height
    at each pixel's centre for `count` frames, once the pattern has settled.

    A line source on the left sends straight waves towards a wall with two slits.
    The wall holds the wave at zero, and a damping border soaks up whatever reaches
    the edge. The source repeats every eight frames, so once the start is forgotten
    the whole field does too, and the frames loop."""
    cells = SIZE * CELLS + 2 * BORDER
    damping = [
        [max(_sponge(x, cells), _sponge(y, cells)) for x in range(cells)] for y in range(cells)
    ]
    wall_x = range(BORDER + BARRIER_X * CELLS, BORDER + (BARRIER_X + 1) * CELLS)
    open_y = {BORDER + slit * CELLS + i for slit in SLITS for i in range(CELLS)}
    walls = [[x in wall_x and y not in open_y for x in range(cells)] for y in range(cells)]
    courant = WAVE_SPEED**2
    height = [[0.0] * cells for _ in range(cells)]
    before = [[0.0] * cells for _ in range(cells)]
    settle = SETTLE_PERIODS * WAVE_PERIOD
    frames = []
    for t in range(settle + count * STEPS_PER_FRAME):
        after = [[0.0] * cells for _ in range(cells)]
        for y in range(1, cells - 1):
            up, row, down = height[y - 1], height[y], height[y + 1]
            old, new, damp, wall = before[y], after[y], damping[y], walls[y]
            for x in range(1, cells - 1):
                if wall[x]:
                    continue
                pull = row[x - 1] + row[x + 1] + up[x] + down[x] - 4 * row[x]
                new[x] = (2 * row[x] - (1 - damp[x]) * old[x] + courant * pull) / (1 + damp[x])
        ramp = min(t / (3 * WAVE_PERIOD), 1)  # start gently
        drive = 0.1 * ramp * math.sin(2 * math.pi * t / WAVE_PERIOD)
        for y in range(cells):
            after[y][BORDER] += drive
        before, height = height, after
        if t >= settle and (t - settle) % STEPS_PER_FRAME == STEPS_PER_FRAME - 1:
            frames.append(
                tuple(tuple(_pixel(height, px, py) for px in range(SIZE)) for py in range(SIZE))
            )
    return tuple(frames)


def _pixel(height: list[list[float]], px: int, py: int) -> float:
    """The average wave height over a pixel's cells."""
    left, top = BORDER + px * CELLS, BORDER + py * CELLS
    block = [height[top + j][left + i] for j in range(CELLS) for i in range(CELLS)]
    return sum(block) / len(block)


def double_slit(step: int) -> curtain.Grid:
    """Young's double slit, simulated: straight waves from the left hit a wall with
    two slits, and the rings from each slit interfere. Where they cancel the water
    stays still, leaving dark lines. The screen on the right shows how much wave
    arrives at each height over a whole loop: bright and dark fringes, shaded from
    white through yellow and orange to red as the waves arriving weaken."""
    waves = slit_waves()
    peak = [[max(abs(frame[y][x]) for frame in waves) for x in range(SIZE)] for y in range(SIZE)]
    # The rings weaken as they spread, so judge each pixel against a ring's own fall-off.
    spread = [
        [
            peak[y][x] * math.sqrt(1 + min(math.hypot(x - BARRIER_X, y - s) for s in SLITS))
            for x in range(SIZE)
        ]
        for y in range(SIZE)
    ]
    loudest = max(spread[y][x] for y in range(SIZE) for x in range(BARRIER_X + 1, SIZE))
    arrived = [sum(frame[y][SCREEN_X] ** 2 for frame in waves) for y in range(SIZE)]
    brightest = max(arrived)
    grid = _blank()
    for y in range(SIZE):
        for x in range(SIZE):
            if x == BARRIER_X:
                grid[y][x] = OFF if y in SLITS else hue(30)
            elif x == SCREEN_X:
                grid[y][x] = _fringe_colour(arrived[y] / brightest)
            elif x > BARRIER_X and spread[y][x] < NODE * loudest:
                continue  # a dark line, where the two waves cancel
            elif peak[y][x] > 0:
                grid[y][x] = water(waves[step % FRAMES][y][x] / peak[y][x])
    return grid


def _fringe_colour(share: float) -> RGB:
    """The screen's brightness, as the black hole's glow: red, orange, yellow, white."""
    if share >= FRINGE_WHITE:
        return WHITE
    if share < FRINGE_DARK:
        return OFF
    return ramp(0, 50, (share - FRINGE_DARK) / (FRINGE_WHITE - FRINGE_DARK))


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


def _heat_colour(heat: float) -> RGB:
    """Red up to heat 2, through orange to yellow, and white from HEAT_MAX - 1."""
    if heat <= 0:
        return OFF
    if heat >= HEAT_MAX - 1:
        return WHITE
    return ramp(0, 52, (heat - 2) / (HEAT_MAX - 3))
