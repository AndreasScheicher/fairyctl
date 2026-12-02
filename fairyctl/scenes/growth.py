"""Growth, live: shapes that build themselves from a rule.

- L-systems: Lindenmayer's rewriting rules, read by a turtle, grow a plant, a fir and
  a dragon curve generation by generation, each drawn stroke by stroke.
- Barnsley's fern: four affine maps, each making a smaller copy, draw a fern leaf
  made of leaflets made of leaflets; it sways as one map turns a little.
- The Apollonian gasket: circles packed into the gaps between circles, each found
  from the three it touches by Descartes' circle theorem.
- A snowflake: Reiter's model of ice growing from vapour on a hexagonal grid, which
  grows plates or branching dendrites depending on the air.

Shading is by hue alone, changing smoothly (see fairyctl.render.ramp).
"""

from __future__ import annotations

import cmath
import math
import random
from collections.abc import Iterator
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue, ramp

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


def _blank() -> curtain.Grid:
    return [[OFF] * SIZE for _ in range(SIZE)]


def _put(grid: curtain.Grid, x: float, y: float, colour: RGB) -> None:
    px, py = round(x), round(y)
    if 0 <= px < SIZE and 0 <= py < SIZE:
        grid[py][px] = colour


# L-systems -----------------------------------------------------------------------------


@dataclass(frozen=True)
class LSystem:
    axiom: str
    rules: dict[str, str]
    angle: float  # degrees a + or - turns
    generations: int  # the last one drawn
    start: float = 90  # heading at the start, degrees (90: up)
    colours: tuple[float, float] = (75, 140)  # hues from the trunk out to the tips
    by_depth: bool = True  # shade by how deep in the branches, or along the path
    trunk: float | None = 25  # the trunk's own hue (strokes on no branch), if any


SYSTEMS = {
    "plant": LSystem("X", {"X": "F+[[X]-X]-F[-X]+FX", "F": "FF"}, 25, 4, start=80),
    # Each generation adds a tier at the top and lengthens every branch below by a
    # stroke, so the oldest branches, at the bottom, are the longest: a fir.
    "fir": LSystem("A", {"A": "F[+B][-B]A", "B": "FB"}, 118, 9, colours=(110, 150)),
    "dragon": LSystem(
        "FX",
        {"X": "X+YF+", "Y": "-FX-Y"},
        90,
        10,
        start=0,
        colours=(0, 330),
        by_depth=False,
        trunk=None,
    ),  # fmt: skip
}
LSYSTEM_FRAMES = 60  # to draw a generation at most; small ones take a frame a stroke
LSYSTEM_HOLD = 10  # frames to show it once drawn; the last is held longer
LSYSTEM_LAST_HOLD = 80
TIP = WHITE  # the pen as it draws: snow on the fir, a bud on the plant


def rewrite(system: LSystem, generations: int) -> str:
    text = system.axiom
    for _ in range(generations):
        text = "".join(system.rules.get(letter, letter) for letter in text)
    return text


def strokes(system: LSystem, text: str) -> list[tuple[complex, complex, float]]:
    """The turtle's strokes as (from, to, shade): F draws forward, + and - turn,
    [ and ] save and restore where it is. The shade (0 to 1) is how deep in the
    branches a stroke is, or how far along the path."""
    position, heading, depth = 0j, math.radians(system.start), 0
    stack: list[tuple[complex, float, int]] = []
    lines: list[tuple[complex, complex, int]] = []
    for letter in text:
        if letter == "F":
            end = position + cmath.exp(1j * heading)
            lines.append((position, end, depth))
            position = end
        elif letter == "+":
            heading += math.radians(system.angle)
        elif letter == "-":
            heading -= math.radians(system.angle)
        elif letter == "[":
            stack.append((position, heading, depth))
            depth += 1
        elif letter == "]":
            position, heading, depth = stack.pop()
    deepest = max((d for _, _, d in lines), default=0) or 1
    count = len(lines)
    return [
        (a, b, d / deepest if system.by_depth else k / count) for k, (a, b, d) in enumerate(lines)
    ]


def fit(
    lines: list[tuple[complex, complex, float]], margin: float = 0.5
) -> list[tuple[complex, complex, float]]:
    """Scales the drawing to fill the picture (y down), keeping its shape: a plant
    stands on the bottom row, anything else sits in the middle."""
    points = [p for a, b, _ in lines for p in (a, b)]
    left, right = min(p.real for p in points), max(p.real for p in points)
    low, high = min(p.imag for p in points), max(p.imag for p in points)
    scale = (SIZE - 1 - 2 * margin) / max(right - left, high - low, 1e-9)
    width, height = (right - left) * scale, (high - low) * scale
    x0 = (SIZE - 1 - width) / 2 - left * scale
    y0 = SIZE - 1 - margin - (SIZE - 1 - 2 * margin - height) / 2 + low * scale

    def place(p: complex) -> complex:
        return complex(x0 + p.real * scale, y0 - p.imag * scale)

    return [(place(a), place(b), shade) for a, b, shade in lines]


def _draw_line(grid: curtain.Grid, a: complex, b: complex, colour: RGB) -> None:
    steps = max(1, math.ceil(abs(b - a) * 2))
    for k in range(steps + 1):
        p = a + (b - a) * k / steps
        _put(grid, p.real, p.imag, colour)


def lsystem(rng: random.Random) -> Frames:
    """A plant, a fir tree and a dragon curve in turn (starting with any), each
    grown generation by generation, every generation drawn stroke by stroke with
    a white pen. Colours run from the trunk's brown-orange to green at the tips,
    or round the colour wheel along the dragon's path."""
    names = list(SYSTEMS)
    first = rng.randrange(len(names))
    while True:
        for name in names[first:] + names[:first]:
            system = SYSTEMS[name]
            for generation in range(1, system.generations + 1):
                lines = fit(strokes(system, rewrite(system, generation)))
                grid = _blank()
                drawing = max(1, min(LSYSTEM_FRAMES, len(lines)))
                per_frame = len(lines) / drawing
                done = 0.0
                for _ in range(drawing):
                    done += per_frame
                    upto = min(len(lines), round(done))
                    for a, b, shade in lines[int(done - per_frame) : upto]:
                        colour = (
                            hue(system.trunk)
                            if system.trunk is not None and shade == 0
                            else ramp(*system.colours, shade)
                        )
                        _draw_line(grid, a, b, colour)
                    shown = [row[:] for row in grid]
                    if upto:
                        tip = lines[upto - 1][1]
                        _put(shown, tip.real, tip.imag, TIP)
                    yield shown
                hold = LSYSTEM_LAST_HOLD if generation == system.generations else LSYSTEM_HOLD
                for _ in range(hold):
                    yield grid


# Barnsley's fern -----------------------------------------------------------------------

# (a, b, c, d, e, f, probability): x' = a x + b y + e, y' = c x + d y + f
FERN = (
    (0.0, 0.0, 0.0, 0.16, 0.0, 0.0, 0.01),  # the stem
    (0.85, 0.04, -0.04, 0.85, 0.0, 1.6, 0.85),  # the leaf, a little smaller, higher up
    (0.2, -0.26, 0.23, 0.22, 0.0, 1.6, 0.07),  # the biggest leaflet on the left
    (-0.15, 0.28, 0.26, 0.24, 0.0, 0.44, 0.07),  # and on the right
)
FERN_SWAY = 0.03  # the leaf map's extra turn at most, radians
FERN_SWAY_FRAMES = 120  # for one swing
FERN_GROW = 90  # frames to grow the leaf, leaflet by leaflet from the foot up
FERN_HUES = (150, 75)  # deep green at the foot to yellow-green at the young tip
FERN_SCALE = 1.9  # pixels per unit: the fern is about 5 units wide and 10 tall

Affine = tuple[float, float, float, float, float, float]  # a, b, c, d, e, f


def fern_maps(turn: float = 0.0) -> list[Affine]:
    """The fern's maps without their odds, the main leaf map turned a little:
    every leaflet above turns with it, so the whole fern curls."""
    maps = [m[:6] for m in FERN]
    a, b, c, d, e, f = maps[1]
    cos, sin = math.cos(turn), math.sin(turn)
    maps[1] = (cos * a - sin * c, cos * b - sin * d, sin * a + cos * c, sin * b + cos * d, e, f)
    return maps


def _compose(outer: Affine, inner: Affine) -> Affine:
    a1, b1, c1, d1, e1, f1 = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        a1 * e2 + b1 * f2 + e1,
        c1 * e2 + d1 * f2 + f1,
    )


def _apply(m: Affine, x: float, y: float) -> tuple[float, float]:
    return m[0] * x + m[1] * y + m[4], m[2] * x + m[3] * y + m[5]


IDENTITY: Affine = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def fern_strokes(turn: float = 0.0) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The fern as strokes from its foot up. The fern is its stem plus three
    smaller copies of itself (the maps): so it is drawn as its midrib, the stem
    carried up and up by the leaf map, and on it the leaflets, each drawn the
    same way one level down, while they're big enough to see."""
    maps = fern_maps(turn)
    stem, leaf, left, right = maps
    lines: list[tuple[tuple[float, float], tuple[float, float], float]] = []

    def frond(m: Affine, depth: int, height: float) -> None:
        climb = m
        for k in range(40):
            base, top = _apply(climb, 0, 0), _apply(climb, 0, 1.6)
            size = math.hypot(top[0] - base[0], top[1] - base[1]) * FERN_SCALE
            if size < 0.15:
                break
            lines.append((base, top, height + k))
            if depth:
                for side in (left, right):
                    frond(_compose(climb, side), depth - 1, height + k + 0.5)
            climb = _compose(climb, leaf)

    frond(IDENTITY, 1, 0.0)
    lines.sort(key=lambda line: line[2])
    return [(a, b) for a, b, _ in lines]


def _fern_pixel(x: float, y: float) -> tuple[float, float]:
    """The fern spans x -2.2 to 2.7 and y 0 to 10: stood on the bottom row."""
    return 8.5 + x * FERN_SCALE * 1.6, SIZE - 1 - y * FERN_SCALE


def fern_frame(turn: float, upto: int | None = None) -> curtain.Grid:
    grid = _blank()
    strokes = fern_strokes(turn)
    for (x1, y1), (x2, y2) in strokes[:upto]:
        a, b = complex(*_fern_pixel(x1, y1)), complex(*_fern_pixel(x2, y2))
        colour = ramp(*FERN_HUES, 1 - (a.imag + b.imag) / 2 / (SIZE - 1))
        _draw_line(grid, a, b, colour)
    return grid


def fern(rng: random.Random) -> Frames:
    """Barnsley's fern grows leaflet by leaflet from its foot to its tip, then
    sways in the breeze, deep green at the foot shading to yellow-green at the
    tip. Every leaflet is a small copy of the whole leaf."""
    count = len(fern_strokes())
    for frame in range(FERN_GROW):
        yield fern_frame(0.0, round(count * (frame + 1) / FERN_GROW))
    strength = rng.uniform(0.6, 1.0) * FERN_SWAY  # each breeze its own
    period = rng.uniform(0.8, 1.25) * FERN_SWAY_FRAMES
    t = 0
    while True:
        yield fern_frame(strength * math.sin(2 * math.pi * t / period))
        t += 1


# The Apollonian gasket ------------------------------------------------------------------

Circle = tuple[float, complex]  # (curvature, centre); the outer circle's is negative
GASKET_RADIUS = 9.8
GASKET_SMALLEST = 0.45  # radius in pixels below which circles are left out
GASKET_EVERY = 3  # frames between new circles
GASKET_HOLD = 80


def _tangent(a: Circle, b: Circle, c: Circle, d: Circle) -> Circle:
    """The other circle touching a, b and c, besides d (Vieta's jumping on
    Descartes' theorem: k' = 2(ka + kb + kc) - kd, likewise for k z)."""
    k = 2 * (a[0] + b[0] + c[0]) - d[0]
    kz = 2 * (a[0] * a[1] + b[0] * b[1] + c[0] * c[1]) - d[0] * d[1]
    return k, kz / k


def _fourth(a: Circle, b: Circle, c: Circle) -> Circle:
    """A circle touching a, b and c, the smaller of the two, by Descartes' theorem
    for curvatures and its complex form for centres; the centre's sign is checked."""
    (k1, z1), (k2, z2), (k3, z3) = a, b, c
    k = k1 + k2 + k3 + 2 * math.sqrt(max(k1 * k2 + k2 * k3 + k3 * k1, 0))
    root = 2 * cmath.sqrt(k1 * k2 * z1 * z2 + k2 * k3 * z2 * z3 + k3 * k1 * z3 * z1)
    best: Circle | None = None
    for sign in (1, -1):
        z = (k1 * z1 + k2 * z2 + k3 * z3 + sign * root) / k
        miss = sum(
            abs(abs(z - zi) - abs(1 / k + 1 / ki)) for ki, zi in ((k1, z1), (k2, z2), (k3, z3))
        )
        if best is None or miss < best[1]:
            best = ((k, z), miss)  # type: ignore[assignment]
    return best[0]  # type: ignore[index]


def gasket(inner: tuple[float, ...], turn: float = 0.0) -> list[Circle]:
    """The gasket's circles, biggest first, inside the outer circle. `inner` gives
    the first circles' radii as shares of the outer one's: two that touch each
    other across the middle (adding up to 1), or three equal ones round it."""
    centre = complex(9.5, 9.5)
    outer: Circle = (-1 / GASKET_RADIUS, centre)
    rotate = cmath.exp(1j * turn)
    if len(inner) == 3:
        r = GASKET_RADIUS * inner[0]
        f = [
            (1 / r, centre + (GASKET_RADIUS - r) * rotate * cmath.exp(2j * math.pi * k / 3))
            for k in range(3)
        ]
        middle = _fourth(*f)
        circles = [*f, middle]
        pairs = ((0, 1, 2), (1, 2, 0), (0, 2, 1))
        work = [(f[i], f[j], middle, f[k]) for i, j, k in pairs]
        work += [(outer, f[i], f[j], f[k]) for i, j, k in pairs]
    else:
        r1, r2 = (GASKET_RADIUS * share for share in inner)
        c1 = (1 / r1, centre + (r1 - GASKET_RADIUS) * rotate)
        c2 = (1 / r2, centre + (GASKET_RADIUS - r2) * rotate)
        third = _fourth(outer, c1, c2)
        fourth = _tangent(outer, c1, c2, third)
        circles = [c1, c2, third, fourth]
        work = [(c1, c2, third, outer), (c1, c2, fourth, outer)]
        for gap in (third, fourth):
            work += [(outer, c1, gap, c2), (outer, c2, gap, c1)]
    # Each (a, b, c, d): a, b and c touch each other, and d is the circle that
    # touches all three already; the other one is new.
    while work:
        a, b, c, d = work.pop()
        new = _tangent(a, b, c, d)
        if 1 / new[0] < GASKET_SMALLEST:
            continue
        circles.append(new)
        work += [(a, b, new, c), (b, c, new, a), (a, c, new, b)]
    circles.sort(key=lambda circle: circle[0])
    return circles


GASKETS = ((0.5, 0.5), (2 / 3, 1 / 3), (math.sqrt(3) / (2 + math.sqrt(3)),) * 3, (0.6, 0.4))


def _circle_hue(curvature: float) -> float:
    """Big circles deep blue, smaller ones round through violet and pink to gold."""
    return 220 + 46 * math.log2(curvature * GASKET_RADIUS)


def draw_circle(grid: curtain.Grid, circle: Circle) -> None:
    """A ring for a big circle, a dot or a filled disc for a small one."""
    k, z = circle
    r = 1 / k
    colour = hue(_circle_hue(k))
    for py in range(max(0, int(z.imag - r - 1)), min(SIZE, int(z.imag + r + 2))):
        for px in range(max(0, int(z.real - r - 1)), min(SIZE, int(z.real + r + 2))):
            d = abs(complex(px, py) - z)
            if (d < r + 0.2) if r < 1.6 else abs(d - r) < 0.5:
                grid[py][px] = colour


def apollonian(rng: random.Random) -> Frames:
    """Apollonian gaskets, a circle at a time from biggest to smallest, each one
    found from the three it touches. Then held, and a new gasket begins."""
    order = list(GASKETS)
    rng.shuffle(order)
    while True:
        for inner in order:
            grid = _blank()
            for circle in gasket(inner, rng.uniform(0, 2 * math.pi)):
                draw_circle(grid, circle)
                for _ in range(GASKET_EVERY):
                    yield [row[:] for row in grid]
            for _ in range(GASKET_HOLD):
                yield grid


# A snowflake ---------------------------------------------------------------------------

FLAKE_RADIUS = 26  # hexagonal cells from the middle to the edge of the grid
FLAKE_ALPHA = 1.0  # how fast vapour diffuses
FLAKE_AIRS = ((0.4, 0.001), (0.35, 0.0005), (0.5, 0.002), (0.4, 0.0001))  # (beta, gamma)
FLAKE_STEPS_PER_FRAME = 2
FLAKE_HOLD = 60
FLAKE_HEART = 40  # steps: ice frozen this early is the white heart
NEIGHBOURS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, -1), (-1, 1))
SQRT3 = math.sqrt(3)


def _cells() -> list[tuple[int, int]]:
    return [
        (q, r)
        for q in range(-FLAKE_RADIUS, FLAKE_RADIUS + 1)
        for r in range(-FLAKE_RADIUS, FLAKE_RADIUS + 1)
        if abs(q + r) <= FLAKE_RADIUS
    ]


def _pixel_cells() -> list[list[tuple[int, int]]]:
    """For each pixel, the hexagonal cell under its middle: the grid fills the
    picture, cells about 0.4 pixels across."""
    scale = 0.43
    table = []
    for py in range(SIZE):
        row = []
        for px in range(SIZE):
            x, y = (px - 10) / scale, (py - 10) / scale  # pixel (10, 10) is the heart
            q, r = (SQRT3 / 3 * x - y / 3), 2 / 3 * y
            # round axial coordinates to the nearest hexagon
            s = -q - r
            rq, rr, rs = round(q), round(r), round(s)
            dq, dr, ds = abs(rq - q), abs(rr - r), abs(rs - s)
            if dq > dr and dq > ds:
                rq = -rr - rs
            elif dr > ds:
                rr = -rq - rs
            row.append((rq, rr))
        table.append(row)
    return table


PIXEL_CELLS = _pixel_cells()


def reiter(
    beta: float, gamma: float
) -> Iterator[tuple[dict[tuple[int, int], float], dict[tuple[int, int], int]]]:
    """Reiter's snowflake: each cell holds water, 1 or more is ice. Cells that are
    ice or touch it are receptive: they keep their water and gain gamma a step
    from the air. The rest pass their water round by diffusion; the edge is
    a reservoir of vapour beta. Yields (water, step each cell froze at) each step."""
    cells = _cells()
    neighbours = {cell: [(cell[0] + dq, cell[1] + dr) for dq, dr in NEIGHBOURS] for cell in cells}
    water = {cell: beta for cell in cells}
    water[(0, 0)] = 1.0
    frozen = {(0, 0): 0}
    step = 0
    while True:
        yield water, frozen
        step += 1
        receptive = {
            cell for cell in cells if cell in frozen or any(n in frozen for n in neighbours[cell])
        }
        loose = {cell: (0.0 if cell in receptive else water[cell]) for cell in cells}
        new = {}
        for cell in cells:
            around = [loose.get(n, beta) for n in neighbours[cell]]
            mean = sum(around) / 6
            spread = loose[cell] + FLAKE_ALPHA / 2 * (mean - loose[cell])
            new[cell] = spread + (water[cell] + gamma if cell in receptive else 0.0)
        water = new
        for cell in receptive:
            if cell not in frozen and water[cell] >= 1:
                frozen[cell] = step


def snowflake(rng: random.Random) -> Frames:
    """A snowflake growing by Reiter's model in a different air each time: some
    grow broad plates, some feathery branches. The ice is coloured by when it
    froze: white at the heart, then ice blue, turning to violet at the newest
    tips; when it reaches the edge it is held, and a new one starts."""
    order = list(FLAKE_AIRS)
    rng.shuffle(order)
    while True:
        for beta, gamma in order:
            grid = _blank()
            for count, (_, frozen) in enumerate(reiter(beta, gamma)):
                if count % FLAKE_STEPS_PER_FRAME:
                    continue
                latest = max(frozen.values()) or 1
                grid = _blank()
                for py in range(SIZE):
                    for px in range(SIZE):
                        when = frozen.get(PIXEL_CELLS[py][px])
                        if when is not None:
                            age = when / latest
                            grid[py][px] = WHITE if when <= FLAKE_HEART else ramp(185, 265, age)
                yield grid
                reach = max(max(abs(q), abs(r), abs(q + r)) for q, r in frozen)
                if reach >= FLAKE_RADIUS - 3 or count > 6000:
                    break
            for _ in range(FLAKE_HOLD):
                yield grid
