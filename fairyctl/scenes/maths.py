"""Maths, live: series, chance, curves, a fourth dimension and number theory.

The Fourier series, the Hilbert curve and the tesseract are drawn at any moment of
their loop (see live.smooth). The rest are generators of frames: the Galton board
and Monte Carlo's pi by chance (seeded by a random.Random), the sieve, Collatz and
Pascal's triangle by working through the numbers.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Iterator
from math import comb

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue
from fairyctl.scenes import ambient
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
CENTRE = (SIZE - 1) / 2
Frames = Iterator[curtain.Grid]


def _share(t: float) -> float:
    """How far through its loop moment t is, from 0 to 1."""
    return t % LOOP / LOOP


def _plot(canvas: render.Canvas, rows: list[float], colour: render.RGB) -> None:
    """A curve through one height per column, joined up where it jumps."""
    previous = None
    for x, value in enumerate(rows):
        y = round(value)
        if previous is not None:
            for between in range(min(previous, y) + 1, max(previous, y)):
                canvas.set(
                    x if abs(between - y) <= abs(between - previous) else x - 1, between, colour
                )
        canvas.set(x, y, colour)
        previous = y


# Fourier series --------------------------------------------------------------------
#
# A square wave is the sum of sine waves at its frequency and odd multiples of it:
# (4/pi)(sin x + sin 3x / 3 + sin 5x / 5 + ...). Adding them one by one, the sum
# hugs the square ever closer, but always overshoots by about 9% at the jumps: the
# Gibbs phenomenon.

COUNTS = (1, 2, 3, 4, 3, 2)  # how many sines, in turn: more would alias on 20 columns
GROW = 0.4  # the share of each step spent bringing the new sine in
WAVE_MIDDLE, WAVE_HEIGHT = 6.0, 4.6  # rows of the sum and the square
TERM_MIDDLE, TERM_HEIGHT = 16.0, 2.6  # rows of the newest sine


def fourier_series(t: float) -> curtain.Grid:
    """A square wave (blue dots) built from sine waves: the newest one (green, below)
    grows in and is added to the sum (yellow), which hugs the square closer with each
    one but keeps overshooting at the jumps. Then they're taken away again."""
    share = _share(t) * len(COUNTS)
    step = math.floor(share)
    now, before = COUNTS[step], COUNTS[step - 1]
    grown = min((share % 1) / GROW, 1)
    changing = max(now, before)  # the sine coming in or going out
    weight = grown if now > before else 1 - grown
    canvas = render.Canvas()
    angles = [math.tau * (x + 0.5) / SIZE for x in range(SIZE)]
    for x, a in enumerate(angles):
        if x % 2 == 0:
            square = 1 if math.sin(a) > 0 else -1
            canvas.set(x, round(WAVE_MIDDLE - WAVE_HEIGHT * square), hue(230))
    total = []
    newest = []
    for a in angles:
        terms = [
            4 / math.pi * math.sin((2 * k - 1) * a) / (2 * k - 1) for k in range(1, changing + 1)
        ]
        total.append(WAVE_MIDDLE - WAVE_HEIGHT * (sum(terms[:-1]) + weight * terms[-1]))
        newest.append(TERM_MIDDLE - TERM_HEIGHT * weight * terms[-1] * (2 * changing - 1))
    _plot(canvas, newest, hue(120))
    _plot(canvas, total, hue(50))
    return canvas.grid()


# Galton board ----------------------------------------------------------------------
#
# Balls fall through rows of pegs, bouncing left or right at each with even odds.
# Where one ends up is the sum of nine coin tosses, so the bins fill in the shape
# of the binomial distribution, which is close to the bell curve.

PEG_ROWS = 9
START = 10  # the column balls are dropped in
BIN_TOP = PEG_ROWS + 2  # the bins' top row
PER_PIXEL = 8  # balls a pixel of a bin stands for
BIN = 45  # the hue of a bin's full pixels
FILLING = (-30, 35)  # hues of a bin's top pixel from its first ball to its last: every ball shows
BALLS = 300  # balls before it starts again
DROP_EVERY = 2  # frames between balls


GALTON_KNOBS = (
    Knob(
        "right",
        "Chance of bouncing right",
        10,
        90,
        5,
        "%",
        hint="Lopsided pegs shift the pile and squeeze it, but it keeps its bell shape: "
        "the sum of many small chances is always nearly a bell curve.",
    ),
)


def galton(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """A Galton board: balls (white) bounce left or right at random off each row of
    pegs (blue) and pile up in bins (yellow) in the shape of a bell curve. A pixel
    of a bin is eight balls: while one fills, it shades from crimson through red and
    orange, a step with every ball. The white dots are where the binomial
    distribution says the piles should reach, until a pile gets there. A turn of
    the odds empties the board and starts again."""
    knobs = knobs or Settings()
    pegs = [(START - (row - 1) + 2 * i, row) for row in range(1, PEG_ROWS + 1) for i in range(row)]
    while True:
        right = knobs("right", 50.0)
        p = right / 100
        bins = [0] * SIZE
        balls: list[list[int]] = []  # x, y and the bounces still to come as a bit mask
        dropped = 0
        full = False  # a bin is up to the pegs (lopsided odds): no more balls
        for frame in itertools.count():
            if knobs("right", 50.0) != right:  # turned, or back to auto
                break
            full = full or max(bins) // PER_PIXEL >= SIZE - BIN_TOP
            if frame % DROP_EVERY == 0 and dropped < BALLS and not full:
                bounces = sum(1 << row for row in range(PEG_ROWS) if rng.random() < p)
                balls.append([START, 0, bounces])
                dropped += 1
            falling = []
            for x, y, bounces in balls:
                y += 1
                if y <= PEG_ROWS:
                    x += 1 if bounces >> (y - 1) & 1 else -1
                if y >= SIZE - 1 - bins[x] // PER_PIXEL:
                    bins[x] += 1
                else:
                    falling.append([x, y, bounces])
            balls = falling
            canvas = render.Canvas()
            for x, y in pegs:
                canvas.set(x, y, hue(230))
            for x in range(1, SIZE, 2):
                height, filling = divmod(bins[x], PER_PIXEL)
                canvas.fill(x - 1, SIZE - height, 2, height, hue(BIN))
                if filling:
                    shade = render.ramp(*FILLING, (filling - 1) / (PER_PIXEL - 1))
                    canvas.fill(x - 1, SIZE - height - 1, 2, 1, shade)
                lands = (x - START + PEG_ROWS) // 2
                chance = comb(PEG_ROWS, lands) * p**lands * (1 - p) ** (PEG_ROWS - lands)
                expected = dropped * chance / PER_PIXEL
                mark = max(SIZE - round(expected), BIN_TOP)
                top = SIZE - height - (1 if filling else 0)  # the pile's top row
                if expected >= 0.5 and mark < top:  # once the pile is there, it shows
                    canvas.set(x, mark, WHITE)
            for x, y, _ in balls:
                canvas.set(x, y, WHITE)
            yield canvas.grid()
            if (dropped == BALLS or full) and not balls:
                for _ in range(40):
                    yield canvas.grid()
                break


# Monte Carlo pi --------------------------------------------------------------------
#
# Throw darts at random into a square with a quarter circle in it: the share that
# lands inside is pi / 4. Pi from pure chance, slowly: the error shrinks only as one
# over the square root of the darts thrown.

DARTS = 6  # a frame
THROWS = 300  # frames before it starts again
# Hues for a pixel hit once, shading to the second as more darts land there.
INSIDE, OUTSIDE = (150, 75), (250, 190)  # deep green to yellow-green, deep blue to cyan
CROWDED = 8  # darts on a pixel from which it takes the last hue: 4.5 on average by the end


def dart_colour(inside: bool, darts: int) -> render.RGB:
    """A pixel's colour for the darts that have landed on it."""
    return render.ramp(*(INSIDE if inside else OUTSIDE), (darts - 1) / (CROWDED - 1))


def monte_carlo(rng: random.Random) -> Frames:
    """Pi by chance: darts land at random in the square, green inside the quarter
    circle and blue outside, each pixel shading lighter the more darts it has had.
    Four times the share inside is an estimate of pi, shown in the bottom-left
    corner (well inside the circle) as it settles towards 3.14."""
    while True:
        landed: dict[tuple[int, int], tuple[bool, int]] = {}  # inside, darts
        inside = thrown = 0
        for _ in range(THROWS):
            new = []
            for _ in range(DARTS):
                x, y = rng.random(), rng.random()
                hit = x * x + y * y <= 1
                inside += hit
                thrown += 1
                spot = (math.floor(x * SIZE), SIZE - 1 - math.floor(y * SIZE))
                landed[spot] = (hit, landed.get(spot, (hit, 0))[1] + 1)
                new.append(spot)
            shown = render.Canvas()
            for spot, (hit, darts) in landed.items():
                shown.set(*spot, dart_colour(hit, darts))
            for spot in new:
                shown.set(*spot, WHITE)
            estimate = f"{4 * inside / thrown:.2f}"
            width = render.SMALL.width(estimate)
            shown.fill(0, SIZE - 7, width + 2, 7, OFF)
            shown.text(1, SIZE - 6, estimate, WHITE)
            yield shown.grid()
        for _ in range(40):
            yield shown.grid()


# Hilbert curve ---------------------------------------------------------------------
#
# A line that visits every cell of a square grid, never crossing itself, and keeps
# cells that are close along the line close in the square too. Each order is four
# copies of the one before, turned and joined; in the limit it fills the square.

ORDERS = (1, 2, 3, 4)
DRAWING = 0.7  # the share of each order's time spent drawing it


def hilbert_point(order: int, d: int) -> tuple[int, int]:
    """The cell (x, y) that the Hilbert curve of `order` reaches after `d` steps."""
    x = y = 0
    s = 1
    while s < 2**order:
        rx = 1 & (d // 2)
        ry = 1 & (d ^ rx)
        if ry == 0:
            if rx == 1:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        x += s * rx
        y += s * ry
        d //= 4
        s *= 2
    return x, y


def hilbert(t: float) -> curtain.Grid:
    """Hilbert's space-filling curve drawing itself, order 1 to 4: each order is four
    copies of the last joined into one line through every cell, coloured along its
    length so you can see that what's close on the line stays close in the square."""
    share = _share(t) * len(ORDERS)
    order = ORDERS[math.floor(share)]
    cells = 4**order
    drawn = min((share % 1) / DRAWING, 1) * (cells - 1)
    side = 2**order
    gap = 15 / (side - 1)

    def place(d: float) -> tuple[float, float]:
        x, y = hilbert_point(order, int(d))
        return 2 + x * gap, 17 - y * gap

    canvas = render.Canvas()
    for d in range(math.floor(drawn)):
        canvas.line(place(d), place(d + 1), hue(300 * d / cells))
    head = math.floor(drawn)
    if head < cells - 1:
        (x0, y0), (x1, y1) = place(head), place(head + 1)
        f = drawn - head
        tip = (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
        canvas.line((x0, y0), tip, hue(300 * head / cells))
        canvas.set(round(tip[0]), round(tip[1]), WHITE)
    return canvas.grid()


# Tesseract -------------------------------------------------------------------------
#
# A four-dimensional cube: 16 corners, 32 edges, each edge along one of four axes.
# Turned in the plane of x and w (the fourth axis), tilted in that of y and z, then
# seen in perspective twice: from 4D into 3D, and from 3D onto the picture. The
# inner cube is the far end along w, and as it turns it swaps with the outer one.

EDGE_HUES = (0, 60, 190, 280)  # by axis: x, y, z, w
VIEW_4D, VIEW_3D = 3.0, 4.0  # the eye's distance, in half edges
TESSERACT_SCALE = 40.0  # so the largest it gets just fits
TILT = 0.2  # radians the y-z plane is turned, to see the cubes from a little above


def _project(corner: tuple[float, float, float, float], a: float, b: float) -> tuple[float, float]:
    x, y, z, w = corner
    x, w = x * math.cos(a) - w * math.sin(a), x * math.sin(a) + w * math.cos(a)
    y, z = y * math.cos(b) - z * math.sin(b), y * math.sin(b) + z * math.cos(b)
    k = 1 / (VIEW_4D - w)
    x, y, z = x * k, y * k, z * k
    # A slight turn about the vertical, so the 3D cube isn't seen dead on.
    x, z = x * math.cos(0.5) - z * math.sin(0.5), x * math.sin(0.5) + z * math.cos(0.5)
    k = TESSERACT_SCALE / (VIEW_3D - z)
    return CENTRE + x * k, CENTRE + y * k


def tesseract(t: float) -> curtain.Grid:
    """A tesseract, a four-dimensional cube, turning through the fourth dimension and
    seen in perspective: the small cube inside is its far end along the fourth axis,
    and as it turns it grows and swaps places with the outer one. Edges are coloured
    by their axis, purple for the fourth."""
    a = math.tau * _share(t)
    corners = list(itertools.product((-1, 1), repeat=4))
    points = {c: _project(c, a, TILT) for c in corners}
    canvas = render.Canvas()
    for c in corners:
        for axis in range(4):
            if c[axis] < 0:
                other = tuple(1 if i == axis else v for i, v in enumerate(c))
                canvas.line(points[c], points[other], hue(EDGE_HUES[axis]))
    return canvas.grid()


# Sieve of Eratosthenes ---------------------------------------------------------------
#
# The numbers 1 to 400, twenty a row. Each prime in turn crosses out its multiples
# (from its square: the smaller ones are already gone). Whatever is left once the
# primes up to 20 have had their turn is prime.

SIEVE_FRAMES = 18  # frames each prime takes to cross out its multiples
WAITING = hue(220)


def _spot(n: int) -> tuple[int, int]:
    return (n - 1) % SIZE, (n - 1) // SIZE


def sieve(rng: random.Random) -> Frames:  # noqa: ARG001 (no chance in it)
    """The sieve of Eratosthenes on 1 to 400, twenty to a row: each prime lights up
    white and crosses out its multiples in its own colour (2 in columns, 3 and 7 on
    diagonals, 5 in columns). What's left, in white at the end, are the primes."""
    top = SIZE * SIZE
    while True:
        canvas = render.Canvas()
        for n in range(2, top + 1):
            canvas.set(*_spot(n), WAITING)
        crossed: set[int] = set()
        for p in range(2, math.isqrt(top) + 1):
            if p in crossed:
                continue
            colour = hue(p * 37 % 360)
            canvas.set(*_spot(p), WHITE)
            multiples = list(range(p * p, top + 1, p))
            per_frame = max(1, math.ceil(len(multiples) / SIEVE_FRAMES))
            for start in range(0, len(multiples), per_frame):
                for n in multiples[start : start + per_frame]:
                    if n not in crossed:
                        crossed.add(n)
                        canvas.set(*_spot(n), colour)
                yield canvas.grid()
            canvas.set(*_spot(p), colour)
        for n in range(2, top + 1):
            if n not in crossed:
                canvas.set(*_spot(n), WHITE)
        for _ in range(60):
            yield canvas.grid()


# Collatz ---------------------------------------------------------------------------
#
# Halve an even number, triple an odd one and add one; repeat. Every start ever
# tried ends at 1, but nobody has proved that all do. 27 takes 111 steps and
# climbs to 9232 on the way.

COLLATZ_STARTS = (27, 97, 871, 703, 6171, 77031)  # famous ones, each the longest so far
SHOW_START = 12  # frames to show the starting number first
HALVED, TRIPLED = hue(210), hue(25)


def collatz_steps(n: int) -> list[int]:
    """The numbers from n down to 1."""
    steps = [n]
    while n != 1:
        n = n // 2 if n % 2 == 0 else 3 * n + 1
        steps.append(n)
    return steps


def collatz(rng: random.Random) -> Frames:
    """Collatz's sequences: halve an even number, otherwise triple it and add one.
    Each start is drawn step by step as a climbing and falling line (height on a
    log scale, orange after tripling, blue after halving) until it reaches 1,
    as every number ever tried has. Famous starts take turns with random ones."""
    while True:
        starts = [*COLLATZ_STARTS, *(rng.randrange(100, 100_000) for _ in COLLATZ_STARTS)]
        rng.shuffle(starts)
        for start in starts:
            canvas = render.Canvas()
            canvas.text(0, 0, str(start), WHITE)
            for _ in range(SHOW_START):
                yield canvas.grid()
            steps = collatz_steps(start)
            top = math.log2(max(steps))
            rows = [SIZE - 1 - math.log2(v) / top * (SIZE - 2) for v in steps]
            for i in range(1, len(steps) + 20):
                shown = min(i, len(steps))
                first = max(0, shown - SIZE)
                canvas = render.Canvas()
                for x, k in enumerate(range(first, shown)):
                    colour = TRIPLED if k and steps[k] > steps[k - 1] else HALVED
                    canvas.set(
                        x, round(rows[k]), WHITE if k == shown - 1 and i < len(steps) else colour
                    )
                yield canvas.grid()


# Pascal's triangle ---------------------------------------------------------------------
#
# Each number the sum of the two above it. Coloured by what's left after dividing by
# a small number, patterns appear: mod 2 it is Sierpinski's triangle.

MODULI = (2, 3, 4, 5, 6, 7)


def pascal(rng: random.Random) -> Frames:
    """Pascal's triangle a row at a time, each number coloured by its remainder
    when divided by 2, then 3 to 7 in a random order (multiples left dark). Mod 2
    it's Sierpinski's triangle; mod a prime, triangles in triangles again."""
    while True:
        others = list(MODULI[1:])
        rng.shuffle(others)
        for modulus in (MODULI[0], *others):
            canvas = render.Canvas()
            for row in range(SIZE):
                for j in range(row + 1):
                    left = comb(row, j) % modulus
                    if left:
                        canvas.set(j, row, hue(360 * (left - 1) / (modulus - 1 or 1)))
                yield canvas.grid()
            for _ in range(40):
                yield canvas.grid()


# Pythagoras --------------------------------------------------------------------------
#
# The proof by rearrangement: four copies of a right triangle (legs a and b) in a
# square of side a + b. Arranged one way, the space they leave is a square on the
# hypotenuse, c^2. Slid into another arrangement, without turning, the space left
# is a square of side a and one of side b. Same square, same triangles, so the
# spaces have the same area: a^2 + b^2 = c^2.

LEG_A, LEG_B = 7, 11
SIDE = LEG_A + LEG_B  # the big square, in pixels, from pixel 1 to 18
Point = tuple[float, float]
# The four triangles in the first arrangement (y up, the square from 0 to SIDE), and
# how far each slides to the second.
TRIANGLES: tuple[tuple[tuple[Point, Point, Point], Point], ...] = (
    (((0, 0), (LEG_A, 0), (0, LEG_B)), (0, 0)),
    (((LEG_A, 0), (SIDE, 0), (SIDE, LEG_A)), (0, LEG_B)),
    (((SIDE, LEG_A), (SIDE, SIDE), (LEG_B, SIDE)), (-LEG_B, -LEG_A)),
    (((LEG_B, SIDE), (0, SIDE), (0, LEG_B)), (LEG_A, 0)),
)
TRIANGLE_HUES = (40, 25, 40, 25)
# The story in steps: hold, slide three triangles in turn, hold, slide them back, hold.
PYTHAGORAS_STEPS = 11
HYPOTENUSE, SQUARE_A, SQUARE_B = hue(285), hue(0), hue(210)


def _slid(step: float, k: int) -> float:
    """How far triangle k has slid (0 to 1) at `step` of the story."""
    if k == 0:
        return 0.0
    forth = min(max(step - 1 - k, 0), 1)  # triangles 1-3 slide in steps 2-4
    back = min(max(step - 7 - (3 - k), 0), 1)  # and back in steps 7-9, last first
    return _ease(forth) - _ease(back)


def _ease(f: float) -> float:
    return f * f * (3 - 2 * f)


def _inside(p: Point, corners: tuple[Point, Point, Point]) -> bool:
    (x0, y0), (x1, y1), (x2, y2) = corners
    signs = [
        (x1 - x0) * (p[1] - y0) - (y1 - y0) * (p[0] - x0),
        (x2 - x1) * (p[1] - y1) - (y2 - y1) * (p[0] - x1),
        (x0 - x2) * (p[1] - y2) - (y0 - y2) * (p[0] - x2),
    ]
    return all(s >= 0 for s in signs) or all(s <= 0 for s in signs)


def pythagoras(t: float) -> curtain.Grid:
    """Pythagoras' theorem by rearrangement: four right triangles in a square leave
    a square on the hypotenuse (purple), c squared. Slid around without turning, the
    same triangles leave a square on each of the other sides (red and blue), a
    squared and b squared. Same square, same triangles: a^2 + b^2 = c^2."""
    step = t % LOOP / LOOP * PYTHAGORAS_STEPS
    second = 5 <= step <= 7  # the second arrangement, at rest
    canvas = render.Canvas()
    for py in range(1, SIDE + 1):
        for px in range(1, SIDE + 1):
            p = (px - 0.5, SIDE + 0.5 - py)
            colour = None
            for k, (corners, (dx, dy)) in enumerate(TRIANGLES):
                f = _slid(step, k)
                moved = tuple((x + dx * f, y + dy * f) for x, y in corners)
                if _inside(p, moved):  # type: ignore[arg-type]
                    colour = hue(TRIANGLE_HUES[k])
                    break
            if colour is None and second:
                colour = SQUARE_A if p[0] < LEG_A else SQUARE_B  # a^2 at the left, b^2 right
            canvas.set(px, py, colour or HYPOTENUSE)
    for i in range(SIDE + 2):
        for x, y in ((i, 0), (i, SIDE + 1), (0, i), (SIDE + 1, i)):
            canvas.set(x, y, WHITE)
    return canvas.grid()


# Peano curve -----------------------------------------------------------------------
#
# The first space-filling curve (Peano, 1890), older than Hilbert's: it splits the
# square into nine, not four, and runs through them in a zigzag, each ninth a copy
# of the whole, flipped so that the ends meet. Grown by rewriting rules (an
# L-system): F draws a step, + and - turn a right angle.

PEANO_RULES = {"X": "XFYFX+F+YFXFY-F-XFYFX", "Y": "YFXFY-F-XFYFX+F+YFXFY"}
PEANO_ORDERS = (1, 2)


def peano_points(order: int) -> list[tuple[int, int]]:
    """The cells (x, y) the Peano curve of `order` visits, in order: 9**order of
    them, every cell of a square 3**order on a side, each next to the one before."""
    text = "X"
    for _ in range(order):
        text = "".join(PEANO_RULES.get(c, c) for c in text)
    x = y = 0
    dx, dy = 0, 1  # up the first column
    points = [(0, 0)]
    for c in text:
        if c == "F":
            x, y = x + dx, y + dy
            points.append((x, y))
        elif c == "+":
            dx, dy = dy, -dx
        elif c == "-":
            dx, dy = -dy, dx
    left, bottom = min(p[0] for p in points), min(p[1] for p in points)
    return [(px - left, py - bottom) for px, py in points]


def peano(t: float) -> curtain.Grid:
    """Peano's space-filling curve drawing itself, order 1 then 2: a zigzag through
    the nine parts of the square, each part a copy of the whole curve. Coloured
    along its length; carried on forever, it would pass through every point."""
    share = _share(t) * len(PEANO_ORDERS)
    order = PEANO_ORDERS[math.floor(share)]
    points = peano_points(order)
    drawn = min((share % 1) / DRAWING, 1) * (len(points) - 1)
    gap = 16 / (3**order - 1)

    def place(d: int) -> tuple[float, float]:
        x, y = points[d]
        return 2 + x * gap, 17 - y * gap

    canvas = render.Canvas()
    for d in range(math.floor(drawn)):
        canvas.line(place(d), place(d + 1), hue(300 * d / len(points)))
    head = math.floor(drawn)
    if head < len(points) - 1:
        (x0, y0), (x1, y1) = place(head), place(head + 1)
        f = drawn - head
        tip = (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
        canvas.line((x0, y0), tip, hue(300 * head / len(points)))
        canvas.set(round(tip[0]), round(tip[1]), WHITE)
    return canvas.grid()
