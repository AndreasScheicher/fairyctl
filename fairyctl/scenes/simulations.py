"""Physics simulations for streaming: real equations, run live and forever.

Each scene is a generator of frames that keeps its own state, with randomness from
the given random.Random:

- pendulum: three double pendulums started a thousandth of a radian apart (chaos)
- ising: the Ising model of a magnet, swept up and down through its critical point
- turing: Gray-Scott reaction-diffusion, the mechanism behind spots and stripes
- brownian: a heavy particle jostled by a gas of small ones into a random walk
"""

from __future__ import annotations

import math
import random
from collections import deque
from collections.abc import Iterator

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


def _line(
    canvas: render.Canvas, a: tuple[float, float], b: tuple[float, float], colour: RGB
) -> None:
    """A straight line between two points, a pixel per step along its longer side."""
    steps = max(1, round(max(abs(b[0] - a[0]), abs(b[1] - a[1]))))
    for s in range(steps + 1):
        canvas.set(
            round(a[0] + (b[0] - a[0]) * s / steps), round(a[1] + (b[1] - a[1]) * s / steps), colour
        )


# Double pendulum (chaos) ------------------------------------------------------------

GRAVITY = 9.81  # m/s^2, with both arms 1 m long and both bobs 1 kg
PENDULUM_DT = 0.005  # seconds per integration step
PENDULUM_STEPS = 10  # steps per frame: real time at 20 fps
NUDGE = 1e-3  # radians between the three pendulums' starting angles
PENDULUM_COLOURS = (hue(0), hue(120), hue(230))
PIVOT = (9.5, 9.5)
ARM = 4.5  # pixels per metre
PENDULUM_TAIL = 12  # frames of trail behind each lower bob
DIVERGED_FRAMES = 300  # once the three are far apart, frames before a fresh start

State = tuple[float, float, float, float]  # angle 1, angle 2, angular velocity 1, 2


def _pendulum_slope(s: State) -> State:
    """The equations of motion of a double pendulum with equal arms and masses."""
    a1, a2, w1, w2 = s
    d = a1 - a2
    den = 3 - math.cos(2 * d)
    acc1 = (
        -3 * GRAVITY * math.sin(a1)
        - GRAVITY * math.sin(a1 - 2 * a2)
        - 2 * math.sin(d) * (w2 * w2 + w1 * w1 * math.cos(d))
    ) / den
    acc2 = (
        2 * math.sin(d) * (2 * w1 * w1 + 2 * GRAVITY * math.cos(a1) + w2 * w2 * math.cos(d))
    ) / den
    return w1, w2, acc1, acc2


def pendulum_step(s: State, dt: float = PENDULUM_DT) -> State:
    """One Runge-Kutta step."""

    def plus(a: State, b: State, h: float) -> State:
        return tuple(x + h * y for x, y in zip(a, b, strict=True))  # type: ignore[return-value]

    k1 = _pendulum_slope(s)
    k2 = _pendulum_slope(plus(s, k1, dt / 2))
    k3 = _pendulum_slope(plus(s, k2, dt / 2))
    k4 = _pendulum_slope(plus(s, k3, dt))
    return tuple(
        x + dt / 6 * (a + 2 * b + 2 * c + d)
        for x, a, b, c, d in zip(s, k1, k2, k3, k4, strict=True)
    )  # type: ignore[return-value]


def pendulum_energy(s: State) -> float:
    """Kinetic plus potential energy, in joules: constant while it swings."""
    a1, a2, w1, w2 = s
    kinetic = w1 * w1 + 0.5 * w2 * w2 + w1 * w2 * math.cos(a1 - a2)
    return kinetic - GRAVITY * (2 * math.cos(a1) + math.cos(a2))


def _bobs(s: State) -> tuple[tuple[float, float], tuple[float, float]]:
    a1, a2 = s[0], s[1]
    first = (PIVOT[0] + ARM * math.sin(a1), PIVOT[1] + ARM * math.cos(a1))
    second = (first[0] + ARM * math.sin(a2), first[1] + ARM * math.cos(a2))
    return first, second


PENDULUM_KNOBS = (
    Knob(
        "swing",
        "Starting swing",
        5,
        180,
        1,
        "°",
        hint="Small swings stay regular and the three stay together. Chaos needs energy: "
        "try 20°, then 120°.",
        auto="a high swing, new each time",
    ),
    Knob(
        "gap",
        "Gap between them",
        -9,
        -1,
        1,
        " rad",
        hint="Make it a million times smaller and they still part, only a few seconds "
        "later: the gap grows exponentially.",
        log=True,
    ),
)


def pendulum(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """Three double pendulums started a thousandth of a radian apart. Where all three
    are, the light is white; within seconds they part into red, green and blue and
    go their own ways. Once they have been far apart for a while, they start again
    from a new, high swing. Turning a knob starts them again from the new swing
    or gap."""
    knobs = knobs or Settings()
    while True:
        a1, a2 = rng.uniform(0.6, 1) * math.pi, rng.uniform(0.6, 1) * math.pi
        auto = math.degrees(a1)
        swing, gap = knobs("swing", auto), knobs("gap", math.log10(NUDGE))
        a1, a2 = math.radians(swing) * rng.choice((-1, 1)), a2 * math.radians(swing) / a1
        states = [(a1 + n * 10**gap, a2, 0.0, 0.0) for n in range(3)]
        tails: list[deque[tuple[int, int]]] = [deque(maxlen=PENDULUM_TAIL) for _ in states]
        apart = 0
        while apart < DIVERGED_FRAMES:
            cover: dict[tuple[int, int], set[int]] = {}
            for n, s in enumerate(states):
                canvas = render.Canvas()
                first, second = _bobs(s)
                tails[n].append((round(second[0]), round(second[1])))
                _line(canvas, PIVOT, first, WHITE)
                _line(canvas, first, second, WHITE)
                for spot in tails[n]:
                    canvas.set(*spot, WHITE)
                for y, row in enumerate(canvas.grid()):
                    for x, p in enumerate(row):
                        if p != OFF:
                            cover.setdefault((x, y), set()).add(n)
            frame = [[OFF] * SIZE for _ in range(SIZE)]
            for (x, y), who in cover.items():
                frame[y][x] = WHITE if len(who) == 3 else PENDULUM_COLOURS[max(who)]
            yield frame
            for _ in range(PENDULUM_STEPS):
                states = [pendulum_step(s) for s in states]
            far = max(abs(_bobs(s)[1][0] - _bobs(states[0])[1][0]) for s in states) > 3
            apart = apart + 1 if far or apart else 0
            if knobs("swing", auto) != swing or knobs("gap", math.log10(NUDGE)) != gap:
                break  # turned, or back to auto: start again from there


# Ising model (a phase transition) ---------------------------------------------------

CRITICAL = 2 / math.log(1 + math.sqrt(2))  # Onsager's exact critical temperature, 2.269
ISING_RANGE = (1.2, 3.6)  # temperatures the sweep runs between
ISING_PERIOD = 900  # frames for a sweep up and back down: 90 s at 10 fps
SPIN_UP, SPIN_DOWN = hue(30), hue(220)


def ising_sweep(spins: list[list[int]], temperature: float, rng: random.Random) -> None:
    """One Metropolis sweep: each spin, on average, is offered a flip once, and takes
    it with the probability set by the Boltzmann factor. The edges wrap round."""
    n = len(spins)
    for _ in range(n * n):
        x, y = rng.randrange(n), rng.randrange(n)
        s = spins[y][x]
        neighbours = (
            spins[y][x - 1] + spins[y][(x + 1) % n] + spins[y - 1][x] + spins[(y + 1) % n][x]
        )
        cost = 2 * s * neighbours  # energy change of the flip, in units of J
        if cost <= 0 or rng.random() < math.exp(-cost / temperature):
            spins[y][x] = -s


def ising_temperature(frame: int) -> float:
    """The sweep: hot to cold and back, spending longest near the critical point."""
    low, high = ISING_RANGE
    phase = math.cos(2 * math.pi * frame / ISING_PERIOD)  # 1 at the start: hot
    # A cube root lingers near the middle of the range, where the transition is.
    shaped = math.copysign(abs(phase) ** 3, phase)
    return CRITICAL + shaped * (high - CRITICAL if shaped > 0 else CRITICAL - low)


ISING_KNOBS = (
    Knob(
        "temperature",
        "Temperature",
        1.0,
        4.0,
        0.01,
        hint="Below 2.27 (Onsager's exact value) the magnet orders into big domains; "
        "above it, heat wins. Hold it right at 2.27 for domains of every size.",
        auto=f"sweeps between {ISING_RANGE[0]} and {ISING_RANGE[1]}",
    ),
)


def ising(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """The Ising model of a magnet: each pixel a spin, orange up or blue down,
    lining up with its neighbours against the jostling of heat. The temperature
    sweeps slowly up and down through the critical point: cold, the spins order into
    big domains; near T = 2.27, domains of every size; hot, noise."""
    knobs = knobs or Settings()
    spins = [[rng.choice((-1, 1)) for _ in range(SIZE)] for _ in range(SIZE)]
    frame = rng.randrange(ISING_PERIOD)
    while True:
        yield [[SPIN_UP if s > 0 else SPIN_DOWN for s in row] for row in spins]
        ising_sweep(spins, knobs("temperature", ising_temperature(frame)), rng)
        frame += 1


# Turing patterns (Gray-Scott reaction-diffusion) ------------------------------------

TURING_N = 40  # grid cells a side, two per pixel; the edges wrap round
TURING_STEPS = 12  # simulation steps per frame
DIFFUSION = (0.2, 0.1)  # how fast U and V spread, per step (V half as fast)
# (feed, kill) rates: each pair grows its own kind of pattern from a small seed.
REGIMES = {
    "spots that divide": (0.0367, 0.0649),
    "worms": (0.046, 0.063),
    "coral": (0.0545, 0.062),
    "maze": (0.029, 0.057),
}
TURING_EDGE, TURING_CORE = 0.12, 0.25  # V where a shape's edge and core begin
TURING_FULL = 0.35  # V where the shading reaches the core's hue
SETTLED = 4  # fewer pixels than this changing, for a while, means the pattern is done
SETTLED_FRAMES = 60
TURING_MAX_FRAMES = 1500  # move on anyway after this long: 2.5 minutes at 10 fps


def turing_step(u: list[float], v: list[float], feed: float, kill: float) -> None:
    """One step of U + 2V -> 3V: U is fed in, V removed, and both diffuse."""
    n = TURING_N
    du, dv = DIFFUSION
    new_u, new_v = u[:], v[:]
    for i in range(n * n):
        x, y = i % n, i // n
        left, right = y * n + (x - 1) % n, y * n + (x + 1) % n
        up, down = ((y - 1) % n) * n + x, ((y + 1) % n) * n + x
        ui, vi = u[i], v[i]
        reaction = ui * vi * vi
        new_u[i] = (
            ui + du * (u[left] + u[right] + u[up] + u[down] - 4 * ui) - reaction + feed * (1 - ui)
        )
        new_v[i] = (
            vi
            + dv * (v[left] + v[right] + v[up] + v[down] - 4 * vi)
            + reaction
            - (feed + kill) * vi
        )
    u[:], v[:] = new_u, new_v


def _seed(u: list[float], v: list[float], rng: random.Random) -> None:
    """A few small squares of V in a sea of U, with a little noise."""
    n = TURING_N
    for _ in range(rng.randint(1, 3)):
        cx, cy = rng.randrange(n), rng.randrange(n)
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                i = ((cy + dy) % n) * n + (cx + dx) % n
                u[i], v[i] = 0.5, 0.25 + rng.uniform(-0.02, 0.02)


TURING_KNOBS = (
    Knob(
        "feed",
        "Feed rate",
        0.01,
        0.08,
        0.0005,
        hint="How fast the first chemical is fed in. Small changes make a different "
        "animal: spots near 0.037, worms near 0.046, a maze near 0.029.",
        auto="each pattern's own, in turn",
    ),
    Knob(
        "kill",
        "Kill rate",
        0.045,
        0.07,
        0.0005,
        hint="How fast the second is removed. Too high and the pattern dies out; too low "
        "and it fills everything.",
        auto="each pattern's own, in turn",
    ),
)


def turing(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """Two chemicals react and spread (Gray-Scott): from a small seed grow spots that
    divide, worms, coral or a maze, depending on how fast one is fed in and the other
    removed. Turing showed in 1952 that this is enough to make animal markings. Once
    a pattern has settled, the rates change and it grows into the next one."""
    knobs = knobs or Settings()
    n = TURING_N
    u, v = [1.0] * (n * n), [0.0] * (n * n)
    names = list(REGIMES)
    rng.shuffle(names)
    for name in _cycle(names):
        feed, kill = REGIMES[name]
        edge, core = rng.choice((250, 0, 60, 170)), rng.choice((300, 200, 30, 140))
        if max(v) < 0.1:  # nothing left: seed afresh
            _seed(u, v, rng)
        previous = None
        quiet = 0
        for _ in range(TURING_MAX_FRAMES):
            levels = _turing_levels(v)
            classes = [_turing_class(level) for level in levels]
            changed = previous is None or sum(map(int.__ne__, classes, previous))
            quiet = quiet + 1 if changed < SETTLED else 0
            if quiet > SETTLED_FRAMES:
                break
            yield _turing_frame(levels, edge, core)
            previous = classes
            rates = knobs("feed", feed), knobs("kill", kill)
            for _ in range(TURING_STEPS):
                turing_step(u, v, *rates)


def _cycle(items: list[str]) -> Iterator[str]:
    while True:
        yield from items


def _turing_levels(v: list[float]) -> list[float]:
    """V averaged over each pixel's four cells, row by row."""
    n = TURING_N
    return [
        (
            v[2 * py * n + 2 * px]
            + v[2 * py * n + 2 * px + 1]
            + v[(2 * py + 1) * n + 2 * px]
            + v[(2 * py + 1) * n + 2 * px + 1]
        )
        / 4
        for py in range(SIZE)
        for px in range(SIZE)
    ]


def _turing_class(level: float) -> int:
    """0 for none, 1 for the edge of a shape, 2 inside: what counts for settling."""
    return (level > TURING_EDGE) + (level > TURING_CORE)


def _turing_frame(levels: list[float], edge: float, core: float) -> curtain.Grid:
    """Off where there's little V, else shading from the edge hue to the core hue
    (the shorter way round) as V rises."""
    core = edge + (core - edge + 180) % 360 - 180
    pixels = [
        OFF if level <= TURING_EDGE else render.ramp(edge, core, _turing_share(level))
        for level in levels
    ]
    return [pixels[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]


def _turing_share(level: float) -> float:
    return (level - TURING_EDGE) / (TURING_FULL - TURING_EDGE)


# Brownian motion -------------------------------------------------------------------

MOLECULES = 45
MOLECULE_RADIUS = 0.25  # in pixels
GRAIN_RADIUS = 1.3
GRAIN_MASS = 25.0  # a molecule's mass is 1
MOLECULE_SPEED = 0.5  # typical speed, pixels per frame
BROWNIAN_SUBSTEPS = 4
BROWNIAN_TRAIL = 80  # frames of the grain's path shown
GRAIN, MOLECULE = hue(35), hue(195)


class _Body:
    __slots__ = ("x", "y", "vx", "vy", "r", "m")

    def __init__(self, x: float, y: float, vx: float, vy: float, r: float, m: float) -> None:
        self.x, self.y, self.vx, self.vy, self.r, self.m = x, y, vx, vy, r, m


def _collide(a: _Body, b: _Body) -> None:
    """An elastic collision, if the two overlap and are moving towards each other."""
    dx, dy = b.x - a.x, b.y - a.y
    dist2 = dx * dx + dy * dy
    reach = a.r + b.r
    if dist2 == 0 or dist2 > reach * reach:
        return
    approach = (b.vx - a.vx) * dx + (b.vy - a.vy) * dy
    if approach >= 0:
        return
    impulse = 2 * approach / ((a.m + b.m) * dist2)  # along the line between centres
    a.vx += impulse * b.m * dx
    a.vy += impulse * b.m * dy
    b.vx -= impulse * a.m * dx
    b.vy -= impulse * a.m * dy


def brownian_step(bodies: list[_Body], dt: float = 1 / BROWNIAN_SUBSTEPS) -> None:
    """Move every body, bounce it off the walls, and collide every pair."""
    for b in bodies:
        b.x += b.vx * dt
        b.y += b.vy * dt
        if b.x < b.r and b.vx < 0 or b.x > SIZE - b.r and b.vx > 0:
            b.vx = -b.vx
        if b.y < b.r and b.vy < 0 or b.y > SIZE - b.r and b.vy > 0:
            b.vy = -b.vy
    for i, a in enumerate(bodies):
        for b in bodies[i + 1 :]:
            _collide(a, b)


BROWNIAN_KNOBS = (
    Knob(
        "temperature",
        "Temperature",
        0.25,
        4,
        0.05,
        "×",
        hint="Heat speeds the molecules up (their energy grows with it), so the grain "
        "is kicked harder and wanders further.",
    ),
    Knob(
        "mass",
        "Grain's mass",
        2,
        200,
        1,
        " molecules",
        hint="A heavier grain barely trembles; one as light as a few molecules darts "
        "about like one of them.",
    ),
)


def brownian(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """Brownian motion: a heavy grain (orange) in a gas of light molecules (blue)
    bouncing elastically off each other and the walls. Each molecule barely nudges
    the grain, but their pushes never quite cancel, so it wanders in a random walk,
    its path traced behind it. Explained by Einstein in 1905; Perrin's measurements
    of it convinced the last doubters that atoms are real. A turn of the temperature
    speeds up or slows down every molecule at once."""
    knobs = knobs or Settings()
    heat = 1.0  # the temperature the molecules' speeds are at now
    grain = _Body(SIZE / 2, SIZE / 2, 0.0, 0.0, GRAIN_RADIUS, GRAIN_MASS)
    bodies = [grain]
    while len(bodies) < MOLECULES + 1:
        x, y = rng.uniform(1, SIZE - 1), rng.uniform(1, SIZE - 1)
        if all((x - b.x) ** 2 + (y - b.y) ** 2 > (b.r + MOLECULE_RADIUS) ** 2 for b in bodies):
            angle = rng.uniform(0, 2 * math.pi)
            speed = rng.gauss(MOLECULE_SPEED, MOLECULE_SPEED / 3)
            bodies.append(
                _Body(x, y, speed * math.cos(angle), speed * math.sin(angle), MOLECULE_RADIUS, 1.0)
            )
    trail: deque[tuple[int, int]] = deque(maxlen=BROWNIAN_TRAIL)
    while True:
        canvas = render.Canvas()
        trail.append((math.floor(grain.x), math.floor(grain.y)))
        for age, spot in enumerate(reversed(trail)):
            canvas.set(*spot, hue(50 + 200 * age / BROWNIAN_TRAIL))  # yellow, cooling to blue
        for b in bodies[1:]:
            canvas.set(math.floor(b.x), math.floor(b.y), MOLECULE)
        gx, gy = round(grain.x - 1), round(grain.y - 1)
        canvas.fill(gx, gy, 2, 2, GRAIN)
        yield canvas.grid()
        grain.m = knobs("mass", GRAIN_MASS)
        wanted = knobs("temperature", 1.0)
        if wanted != heat:  # kinetic energy goes with temperature: speed with its root
            scale = math.sqrt(wanted / heat)
            for b in bodies:
                b.vx, b.vy = b.vx * scale, b.vy * scale
            heat = wanted
        for _ in range(BROWNIAN_SUBSTEPS):
            brownian_step(bodies)
