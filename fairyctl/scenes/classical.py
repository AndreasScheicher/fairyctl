"""Classical physics, live: waves, orbits, gases and light.

Loops (pendulum wave, standing waves, Doppler, Kepler, optics) are drawn at any
moment of their loop (see live.smooth); the gas and the Chladni plate are
simulations, generators of frames seeded by a random.Random.
"""

from __future__ import annotations

import math
import random
from collections import deque
from collections.abc import Iterator
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue, ramp
from fairyctl.scenes import ambient

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
CENTRE = (SIZE - 1) / 2
Frames = Iterator[curtain.Grid]


def _share(t: float) -> float:
    """How far through its loop moment t is, from 0 to 1."""
    return t % LOOP / LOOP


# Pendulum wave ---------------------------------------------------------------------
#
# Twenty pendulums whose lengths are tuned so that in the time the longest swings
# FIRST_SWINGS times, each next one swings once more. They start together, drift
# apart into travelling waves, snakes and seeming chaos, and all line up again.

FIRST_SWINGS = 15
SWING = 8.5  # pixels either side


def pendulum_wave(t: float) -> curtain.Grid:
    """A pendulum wave, seen from above: each row is a pendulum, the top one the
    longest. In one loop the top one swings 15 times and each one below once more,
    so they slip out of step into waves and patterns and back into line."""
    share = _share(t)
    canvas = render.Canvas()
    for k in range(SIZE):
        swings = FIRST_SWINGS + k
        x = CENTRE + SWING * math.cos(math.tau * swings * share)
        canvas.set(round(x), k, hue(k * 300 / SIZE))
    return canvas.grid()


# Standing waves --------------------------------------------------------------------
#
# A string held at both ends can only vibrate in whole numbers of half waves: its
# modes. Each mode in turn, its frequency in proportion to its number, with the
# envelope it moves within and its nodes, the points that never move.

MODES = 4
STRING_SWINGS = 3  # swings of the first mode while it's shown; mode n swings n times as often
STRING_HEIGHT = 7.0
STRING_COLOURS = (45, 120, 0, 300)  # hues, a mode each; the envelope is blue


def standing(t: float) -> curtain.Grid:
    """Standing waves on a string: modes 1 to 4 in turn, each vibrating within its
    envelope (blue), with its nodes (white) where it never moves. Mode n has n half
    waves and vibrates n times as fast."""
    share = _share(t) * MODES
    mode = math.floor(share) + 1
    phase = math.sin(math.tau * STRING_SWINGS * mode * (share % 1))  # starts flat
    canvas = render.Canvas()
    colour = hue(STRING_COLOURS[mode - 1])
    previous = None
    for x in range(SIZE):
        shape = math.sin(mode * math.pi * (x + 0.5) / SIZE)
        canvas.set(x, round(CENTRE - STRING_HEIGHT * shape), hue(230))
        canvas.set(x, round(CENTRE + STRING_HEIGHT * shape), hue(230))
        y = round(CENTRE - STRING_HEIGHT * shape * phase)
        if previous is not None:
            for between in range(min(previous, y) + 1, max(previous, y)):
                canvas.set(
                    x if abs(between - y) < abs(between - previous) else x - 1, between, colour
                )
        canvas.set(x, y, colour)
        previous = y
    for node in range(1, mode):
        x = round(node * SIZE / mode - 0.5)
        canvas.set(x, math.floor(CENTRE), WHITE)
        canvas.set(x, math.ceil(CENTRE), WHITE)
    return canvas.grid()


# Chladni figures -------------------------------------------------------------------
#
# Sand on a vibrating plate is shaken off the parts that move and settles on the
# nodal lines, which stand still. A square plate's modes are near cos(n pi x)
# cos(m pi y) -/+ cos(m pi x) cos(n pi y). Every grain here jiggles in proportion
# to how much the plate moves under it, so the sand finds the lines by itself.

CHLADNI_MODES = (
    (1, 2, -1),
    (1, 3, 1),
    (2, 3, -1),
    (1, 4, 1),
    (2, 4, -1),
    (1, 5, -1),
    (3, 5, 1),
    (2, 5, 1),
)
GRAINS = 180
SHAKE = 0.9  # the biggest step a grain makes in a frame
MODE_FRAMES = 160  # frames before the plate switches to another mode
SAND = hue(45)


def _plate(n: int, m: int, sign: int, x: float, y: float) -> float:
    """How much a square plate in mode (n, m) moves at (x, y), each from 0 to 1."""
    p, q = math.pi * x, math.pi * y
    return (math.cos(n * p) * math.cos(m * q) + sign * math.cos(m * p) * math.cos(n * q)) / 2


def chladni(rng: random.Random) -> Frames:
    """Chladni figures: sand on a square plate shaken at one of its resonances
    gathers on the lines that stand still. Every so often the plate is played at
    another note, and the sand wanders off to the new lines."""
    grains = [(rng.uniform(0, SIZE), rng.uniform(0, SIZE)) for _ in range(GRAINS)]
    modes = list(CHLADNI_MODES)
    rng.shuffle(modes)
    for frame in range(10**9):
        n, m, sign = modes[frame // MODE_FRAMES % len(modes)]
        moved = []
        for x, y in grains:
            shake = SHAKE * min(abs(_plate(n, m, sign, x / SIZE, y / SIZE)) * 3, 1)
            x = min(max(x + rng.uniform(-shake, shake), 0), SIZE - 0.01)
            y = min(max(y + rng.uniform(-shake, shake), 0), SIZE - 0.01)
            moved.append((x, y))
        grains = moved
        canvas = render.Canvas()
        for x, y in grains:
            canvas.set(math.floor(x), math.floor(y), SAND)
        yield canvas.grid()


# Doppler effect --------------------------------------------------------------------
#
# A source moving through the air sends out a wavefront every WAVE_GAP. Ahead of it
# they bunch up (a higher pitch), behind they spread out (lower). At the speed of
# sound they pile up into a wall; faster still, they trail behind in a cone.

SPEEDS = (0.5, 1.0, 1.6)  # as fractions of the speed of sound
SOUND = 0.6  # pixels per step
WAVE_GAP = 6  # steps between wavefronts
CROSSING = 60  # steps for each run, so the source crosses the picture
# The air is coloured by the phase of the wave there, in three bands a wavelength from
# a calm part of the colour wheel, so the waves are bands of colour that crowd
# together ahead of the source (a higher pitch) and stretch out behind (lower).
# Three bands, not a smooth ramp, so each pixel changes only a few times a wave.
PHASE_HUES = (190, 230, 270)  # cyan, blue, violet


def emitted_at(x: float, y: float, now: float, start: float, speed: float) -> float | None:
    """When the wave now passing (x, y) left the source (the latest such moment, so
    the nearest wave past the speed of sound), or None if no wave has reached it."""

    def gap(when: float) -> float:  # how far the wave sent then has passed the point
        return SOUND * (now - when) - math.hypot(x - start - speed * when, y - CENTRE)

    rate = SOUND + speed  # the gap changes no faster than this, so no wave is skipped
    late, behind = now, gap(now)
    while behind < 0:
        if late <= 0:
            return None
        early = max(min(late + behind / rate, late - 1e-3), 0.0)
        late, behind = early, gap(early)
    low, high = late, min(late + 1.0, now)
    for _ in range(8):  # the moment between, where the wave is exactly at the point
        middle = (low + high) / 2
        low, high = (middle, high) if gap(middle) >= 0 else (low, middle)
    return low


def doppler(t: float) -> curtain.Grid:
    """The Doppler effect and the sound barrier: a source (white) moving at half the
    speed of sound, at it, then faster, the air coloured by the wave's phase. The
    bands crowd together ahead of it and stretch out behind: a higher pitch ahead, a
    lower one behind. At the speed of sound they pile into a wall, and faster than
    sound they trail behind in a Mach cone, the air ahead of it still."""
    share = _share(t) * len(SPEEDS)
    run = math.floor(share)
    now = (share % 1) * CROSSING
    speed = SPEEDS[run] * SOUND
    start = CENTRE - speed * CROSSING / 2
    canvas = render.Canvas()
    for y in range(SIZE):
        for x in range(SIZE):
            when = emitted_at(x, y, now, start, speed)
            if when is not None:
                band = math.floor(when / WAVE_GAP * len(PHASE_HUES)) % len(PHASE_HUES)
                canvas.set(x, y, hue(PHASE_HUES[band]))
    canvas.set(round(start + speed * now), round(CENTRE), WHITE)
    return canvas.grid()


# Kepler's second law ---------------------------------------------------------------
#
# A planet on an ellipse sweeps out equal areas in equal times, so it hurries near
# the Sun and dawdles far from it. Its position comes from Kepler's equation.

ECCENTRICITY = 0.6
SEMI_MAJOR = 8.8
SECTORS = 8  # equal times, so equal areas


def orbit_position(mean_anomaly: float) -> tuple[float, float]:
    """The planet's distance from the Sun and its angle round it (the true anomaly)
    a given mean anomaly (radians, in proportion to time) after perihelion, by
    solving Kepler's equation M = E - e sin E with Newton's method."""
    e = ECCENTRICITY
    big_e = mean_anomaly
    for _ in range(30):
        big_e -= (big_e - e * math.sin(big_e) - mean_anomaly) / (1 - e * math.cos(big_e))
    radius = SEMI_MAJOR * (1 - e * math.cos(big_e))
    angle = 2 * math.atan2(
        math.sqrt(1 + e) * math.sin(big_e / 2), math.sqrt(1 - e) * math.cos(big_e / 2)
    )
    return radius, angle


def kepler(t: float) -> curtain.Grid:
    """Kepler's second law: a planet on an eccentric orbit fills in a sector of a
    new colour every eighth of its year. The sectors are all the same area: long
    and thin far from the Sun, short and wide close to it, where it moves fastest.
    The next year it clears them again."""
    share = _share(t) * 2
    year, through = divmod(share, 1)
    sun = (CENTRE + SEMI_MAJOR * ECCENTRICITY, CENTRE)  # a focus, the ellipse centred
    canvas = render.Canvas()
    _, swept = orbit_position(math.tau * through)
    swept %= math.tau
    edges = [orbit_position(math.tau * k / SECTORS)[1] % math.tau for k in range(SECTORS)]
    for y in range(SIZE):
        for x in range(SIZE):
            dx, dy = x - sun[0], y - sun[1]
            angle = math.atan2(dy, dx) % math.tau
            # The orbit's distance in this direction: r = a(1 - e^2) / (1 + e cos angle).
            reach = SEMI_MAJOR * (1 - ECCENTRICITY**2) / (1 + ECCENTRICITY * math.cos(angle))
            if math.hypot(dx, dy) > reach - 0.4:
                continue
            filled = angle <= swept if year == 0 else angle > swept
            if filled:
                sector = sum(angle >= edge for edge in edges) - 1
                canvas.set(x, y, hue(190) if sector % 2 else hue(270))
    for k in range(120):
        r, a = orbit_position(math.tau * k / 120)
        canvas.set(round(sun[0] + r * math.cos(a)), round(sun[1] + r * math.sin(a)), WHITE)
    r, a = orbit_position(math.tau * through)
    canvas.disc(*sun, 0.8, hue(50))
    canvas.set(round(sun[0] + r * math.cos(a)), round(sun[1] + r * math.sin(a)), hue(120))
    return canvas.grid()


# Ideal gas -------------------------------------------------------------------------
#
# Molecules bouncing off each other and the walls, all starting at the same speed.
# Collisions share the energy out unevenly until the speeds settle into the
# Maxwell-Boltzmann distribution (in two dimensions, Rayleigh's), shown below as a
# histogram against the curve the theory predicts.

MOLECULES = 36
BOX = 14  # rows of the box; the histogram is below
SPEED = 0.35  # every molecule's speed at the start, pixels per step
SUBSTEPS = 2
DIAMETER = 0.9
HISTORY = 60  # frames of speeds the histogram averages over
TOP_SPEED = 2.5  # the histogram's last column, in starting speeds
GAS_FRAMES = 900  # frames before it starts again


def gas(rng: random.Random) -> Frames:
    """An ideal gas: molecules all start at the same speed, and their collisions
    spread the speeds out into the Maxwell-Boltzmann distribution. Molecules are
    coloured by speed (blue slow, red fast); below, a histogram of their speeds
    against the theory's curve (white)."""
    while True:
        yield from _gas_run(rng)


def _gas_run(rng: random.Random) -> Frames:
    spots = [(x + 0.5, y + 0.5) for x in range(0, SIZE, 2) for y in range(0, BOX, 2)]
    rng.shuffle(spots)
    pos = [list(p) for p in spots[:MOLECULES]]
    vel = []
    for _ in range(MOLECULES):
        a = rng.uniform(0, math.tau)
        vel.append([SPEED * math.cos(a), SPEED * math.sin(a)])
    history: deque[list[float]] = deque(maxlen=HISTORY)
    for _ in range(GAS_FRAMES):
        for _ in range(SUBSTEPS):
            _gas_step(pos, vel, 1 / SUBSTEPS)
        speeds = [math.hypot(*v) for v in vel]
        history.append(speeds)
        canvas = render.Canvas()
        canvas.fill(0, BOX, SIZE, 1, hue(230))
        for (x, y), s in zip(pos, speeds, strict=True):
            canvas.set(math.floor(x), math.floor(y), ramp(240, 360, s / SPEED / 2))
        _histogram(canvas, history)
        yield canvas.grid()


def _gas_step(pos: list[list[float]], vel: list[list[float]], dt: float) -> None:
    """Move every molecule, bounce it off the walls, and collide touching pairs
    elastically: equal masses swap their velocities along the line between them."""
    for p, v in zip(pos, vel, strict=True):
        for axis, size in ((0, SIZE), (1, BOX)):
            p[axis] += v[axis] * dt
            if (
                p[axis] < DIAMETER / 2
                and v[axis] < 0
                or p[axis] > size - DIAMETER / 2
                and v[axis] > 0
            ):
                v[axis] = -v[axis]
    for i in range(len(pos)):
        for j in range(i + 1, len(pos)):
            dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
            gap = dx * dx + dy * dy
            if gap >= DIAMETER**2 or gap == 0:
                continue
            closing = (vel[j][0] - vel[i][0]) * dx + (vel[j][1] - vel[i][1]) * dy
            if closing >= 0:
                continue  # already moving apart
            push = closing / gap
            vel[i][0] += push * dx
            vel[i][1] += push * dy
            vel[j][0] -= push * dx
            vel[j][1] -= push * dy


def _histogram(canvas: render.Canvas, history: deque[list[float]]) -> None:
    """The speeds' histogram over the last frames, a bar per column, with the
    Maxwell-Boltzmann curve for the same energy as white dots."""
    rows = SIZE - BOX - 1
    width = TOP_SPEED * SPEED / SIZE
    counts = [0] * SIZE
    total = 0
    for speeds in history:
        for s in speeds:
            counts[min(int(s / width), SIZE - 1)] += 1
            total += 1
    sigma2 = SPEED**2 / 2  # the mean energy stays what it was at the start
    peak = math.exp(-0.5) / math.sqrt(sigma2) * width  # the curve's highest share
    scale = (rows - 0.5) / peak
    for x in range(SIZE):
        v = (x + 0.5) * width
        height = round(counts[x] / total * scale)
        colour = ramp(240, 360, v / SPEED / 2)
        canvas.fill(x, SIZE - min(height, rows), 1, min(height, rows), colour)
        expected = v / sigma2 * math.exp(-(v**2) / (2 * sigma2)) * width
        dot = SIZE - round(expected * scale)
        if dot < SIZE:
            canvas.set(x, max(dot, BOX + 1), WHITE)


# Total internal reflection ---------------------------------------------------------
#
# The classic demonstration: a ray aimed through the round side of a half-disc of
# glass at the middle of its flat side. It enters square on, so it doesn't bend
# there. At the flat side it bends away from the normal on its way out (Snell's law)
# and partly reflects. Past the critical angle it can't get out: all of it reflects.

GLASS = 1.5  # refractive index
GLASS_RADIUS = 9.0
FACE = (CENTRE, 8.5)  # the middle of the flat side, which is along the top of the glass
LARGEST = 65.0  # degrees from the normal the ray swings to
CRITICAL = math.degrees(math.asin(1 / GLASS))


def optics(t: float) -> curtain.Grid:
    """Total internal reflection in a half-disc of glass (blue). The ray (red) aims at
    the middle of the flat side from ever further round. On its way out it bends
    away from the normal and a little of it reflects (dotted); beyond the critical
    angle of 42 degrees, none gets out and it all reflects, as in an optical fibre."""
    swing = LARGEST * (1 - math.cos(math.tau * _share(t))) / 2
    canvas = render.Canvas()
    fx, fy = FACE
    for y in range(SIZE):
        for x in range(SIZE):
            if y > fy and math.hypot(x - fx, y - fy) <= GLASS_RADIUS and (x + y) % 2 == 0:
                canvas.set(x, y, hue(200))
    for x in range(SIZE):
        canvas.set(x, math.ceil(fy), hue(200))
    for y in range(SIZE):
        if y % 2 == 0:
            canvas.set(round(fx), y, OFF if y > fy else hue(230))  # the normal
    beam = hue(0)
    a = math.radians(swing)
    source = (fx - GLASS_RADIUS * math.sin(a), fy + GLASS_RADIUS * math.cos(a))
    canvas.line(source, FACE, beam)
    reflected = (fx + GLASS_RADIUS * math.sin(a), fy + GLASS_RADIUS * math.cos(a))
    total = swing > CRITICAL
    steps = 24
    for i in range(steps + 1):
        if total or i % 3 == 0:
            f = i / steps
            canvas.set(
                round(fx + (reflected[0] - fx) * f), round(fy + (reflected[1] - fy) * f), beam
            )
    if not total:
        out = math.asin(GLASS * math.sin(a))
        canvas.line(FACE, (fx + 12 * math.sin(out), fy - 12 * math.cos(out)), beam)
    canvas.set(round(source[0]), round(source[1]), WHITE)
    return canvas.grid()


# Rainbow ---------------------------------------------------------------------------
#
# Sunlight entering a raindrop bends (Snell's law), reflects off the back of the
# drop and bends again on the way out. Water bends violet a little more than red,
# so the colours leave at slightly different angles. Swept across the drop, the
# rays leave at ever larger angles and then turn back: most leave near the turning
# point, 42 degrees for red and 40 for violet, which is the rainbow. Here water's
# spread of refractive indices is made five times larger, so the colours can be
# told apart on twenty pixels.

DROP = (13.0, 6.5)  # the drop's centre
DROP_RADIUS = 6.0
WATER = hue(200)
# Refractive index across the rainbow, (hue, index) from red to violet (real water:
# 1.331 for red to 1.343 for violet, spread five times); colours between take the
# index between.
SPECTRUM = ((0, 1.31), (30, 1.32), (58, 1.33), (120, 1.34), (220, 1.355), (270, 1.37))
COLOURS = 16  # wavelengths traced
ORDERS = 3  # rainbows shown in turn: light reflected once inside the drop, twice, three times
SWEEP_SAMPLES = 240  # rays an order, the ones so far leaving their marks on the edge
REACH = 0.999  # the share of the radius swept: the outer bows turn near the rim
CROWD = 0.5  # of the most rays of one colour on any pixel, that a pixel needs to show


Vector = tuple[float, float]


def _refract(d: Vector, normal: Vector, ratio: float) -> Vector | None:
    """The direction of a ray going along unit `d` through a surface with unit
    `normal` (facing back against `d`) into a medium `ratio` times as dense (the
    ratio of refractive indices), or None if it reflects totally."""
    cos_in = -(d[0] * normal[0] + d[1] * normal[1])
    eta = 1 / ratio
    k = 1 - eta * eta * (1 - cos_in * cos_in)
    if k < 0:
        return None
    a = eta * cos_in - math.sqrt(k)
    return eta * d[0] + a * normal[0], eta * d[1] + a * normal[1]


def _across(p: Vector, d: Vector) -> Vector:
    """Where a ray inside the drop from `p` on its surface, along `d`, meets the
    surface again."""
    rx, ry = p[0] - DROP[0], p[1] - DROP[1]
    s = -2 * (rx * d[0] + ry * d[1])
    return p[0] + s * d[0], p[1] + s * d[1]


def _normal(p: Vector) -> Vector:
    return (p[0] - DROP[0]) / DROP_RADIUS, (p[1] - DROP[1]) / DROP_RADIUS


def rainbow_path(
    height: float, index: float, reflections: int = 1
) -> tuple[tuple[Vector, ...], Vector]:
    """A ray of sunlight from the left entering the drop `height` (-1 to 1, as a
    share of the radius) above its middle, in water of refractive `index`: the
    points where it goes in, reflects `reflections` times and comes out, and its
    direction leaving (y down)."""
    entry = (DROP[0] - DROP_RADIUS * math.sqrt(1 - height**2), DROP[1] - DROP_RADIUS * height)
    d = _refract((1.0, 0.0), _normal(entry), index)
    assert d is not None
    points = [entry]
    for _ in range(reflections):
        p = _across(points[-1], d)
        n = _normal(p)
        dot = d[0] * n[0] + d[1] * n[1]
        d = (d[0] - 2 * dot * n[0], d[1] - 2 * dot * n[1])
        points.append(p)
    out = _across(points[-1], d)
    nx, ny = _normal(out)
    leaving = _refract(d, (-nx, -ny), 1 / index)
    assert leaving is not None  # light that got in at an angle gets out at it
    return (*points, out), leaving


def rainbow_angle(height: float, index: float, reflections: int = 1) -> float:
    """The angle (degrees) between the light leaving and the sunlight going in the
    other way: 42 degrees at most, for real red light reflected once."""
    _, (dx, dy) = rainbow_path(height, index, reflections)
    return math.degrees(math.atan2(dy, -dx))


def wavelengths() -> list[tuple[float, float]]:
    """(hue, refractive index) for each colour traced, red to violet."""
    out = []
    for i in range(COLOURS):
        colour = SPECTRUM[-1][0] * i / (COLOURS - 1)
        k = max(j for j in range(len(SPECTRUM) - 1) if SPECTRUM[j][0] <= colour)
        (h0, n0), (h1, n1) = SPECTRUM[k], SPECTRUM[k + 1]
        out.append((colour, n0 + (n1 - n0) * (colour - h0) / (h1 - h0)))
    return out


def _edge(start: Vector, d: Vector) -> tuple[int, int]:
    """The pixel where a ray from `start` along `d` leaves the picture."""
    x, y = start
    while 0 <= x < SIZE and 0 <= y < SIZE:
        x, y = x + d[0] * 0.25, y + d[1] * 0.25
    return min(max(math.floor(x), 0), SIZE - 1), min(max(math.floor(y), 0), SIZE - 1)


def _sweep_height(i: int) -> float:
    """The height of the i-th ray of a sweep, from the top of the drop to the bottom."""
    return REACH * (1 - 2 * i / SWEEP_SAMPLES)


@cache
def _crowded(reflections: int) -> int:
    """The rays of one colour a pixel needs by the end of a sweep to show the bow."""
    counts: dict[tuple[tuple[int, int], float], int] = {}
    for marks in _marks(reflections):
        for mark in marks:
            counts[mark] = counts.get(mark, 0) + 1
    return max(2, math.ceil(CROWD * max(counts.values())))


@cache
def _marks(reflections: int) -> tuple[tuple[tuple[tuple[int, int], float], ...], ...]:
    """For each ray of a sweep, where each colour leaves the picture: (pixel, hue)."""
    return tuple(
        tuple(
            (_edge(points[-1], leaving), colour)
            for colour, index in wavelengths()
            for points, leaving in [rainbow_path(_sweep_height(i), index, reflections)]
        )
        for i in range(SWEEP_SAMPLES + 1)
    )


def rainbow(t: float) -> curtain.Grid:
    """Sunlight (white) sweeping down a raindrop, reflected once inside it, then
    twice, then three times: the first three rainbows, the order in the corner.
    Inside, the colours bend by different amounts and leave at different angles.
    Where they leave the picture they leave marks, and where many rays of a colour
    crowd at the angle they turn back at, that colour shows: the bow. Once
    reflected, red is on the outside at 42 degrees; twice, the order turns over at
    51; three times the light comes back round towards the Sun."""
    share = _share(t) * ORDERS
    reflections = math.floor(share) + 1
    sweep = share % 1
    done = math.floor(sweep * SWEEP_SAMPLES) + 1
    canvas = render.Canvas()
    canvas.ring(*DROP, DROP_RADIUS, WATER)
    canvas.text(SIZE - 4, SIZE - 6, str(reflections), WHITE)
    counts: dict[tuple[int, int], dict[float, int]] = {}
    for marks in _marks(reflections)[:done]:
        for pixel, colour in marks:
            seen = counts.setdefault(pixel, {})
            seen[colour] = seen.get(colour, 0) + 1
    for (x, y), seen in counts.items():
        colour = max(seen, key=lambda c: seen[c])
        if seen[colour] >= _crowded(reflections):
            canvas.set(x, y, hue(colour))
    # Inside the drop the colours are too close to tell apart: drawn white.
    height = _sweep_height(min(done - 1, SWEEP_SAMPLES))
    points, _ = rainbow_path(height, SPECTRUM[2][1], reflections)
    canvas.line((0, points[0][1]), points[0], WHITE)
    for a, b in zip(points, points[1:], strict=False):
        canvas.line(a, b, WHITE)
    for colour, index in reversed(wavelengths()):  # red on top
        points, leaving = rainbow_path(height, index, reflections)
        out = points[-1]
        canvas.line(out, (out[0] + 30 * leaving[0], out[1] + 30 * leaving[1]), hue(colour))
    return canvas.grid()


# Lens ------------------------------------------------------------------------------
#
# A converging lens: rays from the tip of an object come together again at the tip
# of its image, upside down. Two rays find it: one parallel to the axis, bent
# through the focus behind the lens, and one through the middle, which goes
# straight on. The lens equation 1/u + 1/v = 1/f says where; the nearer the
# object comes to the focus, the further away and bigger the image.

LENS_X, AXIS_ROW = 9.5, 10.0
FOCAL = 4.0
OBJECT_HEIGHT = 5.0
LENS_HALF = (1.55, 7.5)  # the lens's half-width at the middle, and half-height
NEAREST, FURTHEST = 6.5, 9.5  # the object's distance from the lens
OBJECT, IMAGE, RAYS = hue(120), hue(300), hue(50)


def image_distance(u: float, f: float = FOCAL) -> float:
    """How far behind the lens the image forms of an object `u` in front of it."""
    return u * f / (u - f)


def lens(t: float) -> curtain.Grid:
    """A converging lens (blue) with its two focal points (white). The object (green
    arrow) slides towards the lens and back; two rays from its tip, one parallel to
    the axis and bent through the focus, one straight through the middle, meet at
    the tip of the image (magenta): upside down, and growing as the object nears
    the focus."""
    swing = (1 - math.cos(math.tau * _share(t))) / 2
    u = FURTHEST - (FURTHEST - NEAREST) * swing
    v = image_distance(u)
    tip = (LENS_X - u, AXIS_ROW - OBJECT_HEIGHT)
    image_tip = (LENS_X + v, AXIS_ROW + OBJECT_HEIGHT * v / u)
    canvas = render.Canvas()
    for x in range(0, SIZE, 2):
        canvas.set(x, round(AXIS_ROW), hue(230))
    canvas.line(tip, (LENS_X, tip[1]), RAYS)
    canvas.line((LENS_X, tip[1]), image_tip, RAYS)
    canvas.line(tip, image_tip, RAYS)
    for side in (-1, 1):
        canvas.set(round(LENS_X + side * FOCAL), round(AXIS_ROW), WHITE)
    half_width, half_height = LENS_HALF
    for y in range(SIZE):
        for x in range(SIZE):
            dy = (y + 0.5 - AXIS_ROW) / half_height
            if dy * dy < 1 and abs(x - LENS_X) <= half_width * math.sqrt(1 - dy * dy):
                canvas.set(x, y, hue(200))
    canvas.line((tip[0], AXIS_ROW), tip, OBJECT)
    canvas.line((image_tip[0], AXIS_ROW), image_tip, IMAGE)
    return canvas.grid()
