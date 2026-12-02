"""More live scenes: the solar system as it is today, sorting algorithms at work,
and snow falling on a village at Christmas.
"""

from __future__ import annotations

import cmath
import math
import random
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, YELLOW, hue
from fairyctl.scenes import fractals

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


# Orrery ------------------------------------------------------------------------------
#
# Each planet's mean longitude at J2000 and how far it moves a day (Standish, JPL's
# approximate elements). Treating the orbits as circles is good to a few degrees,
# far finer than a pixel here. The radii are squeezed (by the square root of the
# real ones) so Saturn fits in the picture and Mercury still clears the Sun.

J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
PLANETS = (  # (degrees at J2000, degrees a day, orbit in pixels, colour)
    (252.25, 4.09233445, 2.6, WHITE),  # Mercury
    (181.98, 1.60213034, 3.9, hue(45)),  # Venus
    (100.46, 0.98560910, 5.2, hue(215)),  # Earth
    (355.43, 0.52403840, 6.4, hue(5)),  # Mars
    (34.35, 0.08308676, 8.0, hue(28)),  # Jupiter
    (50.08, 0.03344414, 9.6, hue(55)),  # Saturn
)
CENTRE = (SIZE - 1) / 2
ORRERY_DAYS = 2.0  # per frame once the clock runs: a year in 18 s at 10 fps
ORRERY_TODAY = 30  # frames to show today before the clock runs


def longitudes(when: datetime) -> list[float]:
    """Each planet's heliocentric longitude in degrees at `when` (timezone-aware)."""
    days = (when - J2000).total_seconds() / 86400
    return [(start + rate * days) % 360 for start, rate, _, _ in PLANETS]


def orrery_frame(when: datetime) -> curtain.Grid:
    """The Sun in the middle and the planets round it, seen from the north (they
    go anticlockwise), the vernal equinox's direction to the right."""
    canvas = render.Canvas()
    for dx in (0, 1):
        for dy in (0, 1):
            canvas.set(9 + dx, 9 + dy, YELLOW)
    for longitude, (_, _, radius, colour) in zip(longitudes(when), PLANETS, strict=True):
        angle = math.radians(longitude)
        x = round(CENTRE + radius * math.cos(angle))
        y = round(CENTRE - radius * math.sin(angle))
        canvas.set(x, y, colour)
    return canvas.grid()


def orrery(_: object, now: Callable[[], datetime]) -> Frames:
    """The planets where they are today, then time running at two days a frame."""
    start = now()
    for _ in range(ORRERY_TODAY):
        yield orrery_frame(start)
    frame = 0
    while True:
        frame += 1
        yield orrery_frame(start + timedelta(days=frame * ORRERY_DAYS))


# Sorting -----------------------------------------------------------------------------
#
# Twenty bars, a rainbow when sorted. Each frame is one step of the algorithm: the
# two bars it compares flash white, and swaps show at once. The sorts take very
# different numbers of steps for the same bars: bubble sort about n^2/2, quicksort
# and merge sort about n log n.

Step = tuple[list[int], tuple[int, ...]]  # the bars, and the ones being looked at


def bubble_sort(bars: list[int]) -> Iterator[Step]:
    bars = list(bars)
    for end in range(len(bars) - 1, 0, -1):
        for i in range(end):
            yield bars, (i, i + 1)
            if bars[i] > bars[i + 1]:
                bars[i], bars[i + 1] = bars[i + 1], bars[i]
    yield bars, ()


def insertion_sort(bars: list[int]) -> Iterator[Step]:
    bars = list(bars)
    for i in range(1, len(bars)):
        j = i
        while j > 0:
            yield bars, (j - 1, j)
            if bars[j - 1] <= bars[j]:
                break
            bars[j - 1], bars[j] = bars[j], bars[j - 1]
            j -= 1
    yield bars, ()


def quicksort(bars: list[int]) -> Iterator[Step]:
    """Lomuto's partition: the last bar is the pivot."""
    bars = list(bars)
    pending = [(0, len(bars) - 1)]
    while pending:
        low, high = pending.pop()
        if low >= high:
            continue
        pivot, store = bars[high], low
        for i in range(low, high):
            yield bars, (i, high)
            if bars[i] < pivot:
                bars[i], bars[store] = bars[store], bars[i]
                store += 1
        bars[store], bars[high] = bars[high], bars[store]
        pending += [(low, store - 1), (store + 1, high)]
    yield bars, ()


def merge_sort(bars: list[int]) -> Iterator[Step]:
    """Bottom up: runs of 1, 2, 4, ... merged in place, written back bar by bar."""
    bars = list(bars)
    width = 1
    while width < len(bars):
        for low in range(0, len(bars), 2 * width):
            middle, high = min(low + width, len(bars)), min(low + 2 * width, len(bars))
            left, right = bars[low:middle], bars[middle:high]
            i = j = 0
            for k in range(low, high):
                yield bars, (k,)
                if j >= len(right) or (i < len(left) and left[i] <= right[j]):
                    bars[k] = left[i]
                    i += 1
                else:
                    bars[k] = right[j]
                    j += 1
        width *= 2
    yield bars, ()


SORTS = (bubble_sort, insertion_sort, quicksort, merge_sort)
SORT_PAUSE = 20  # frames to admire the rainbow


def _bar_colour(height: int) -> RGB:
    return hue((height - 1) * 300 / (SIZE - 1))


def _bars(bars: list[int], looking: tuple[int, ...]) -> curtain.Grid:
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for x, height in enumerate(bars):
        colour = WHITE if x in looking else _bar_colour(height)
        for y in range(SIZE - height, SIZE):
            grid[y][x] = colour
    return grid


def sorting(rng: random.Random) -> Frames:
    """Bubble sort, insertion sort, quicksort and merge sort in turn, each on freshly
    shuffled bars, one comparison a frame. When they're sorted, a white sweep checks
    the rainbow from left to right."""
    while True:
        for sort in SORTS:
            bars = list(range(1, SIZE + 1))
            rng.shuffle(bars)
            for state, looking in sort(bars):
                yield _bars(state, looking)
            for x in range(SIZE):
                yield _bars(state, (x,))
            for _ in range(SORT_PAUSE):
                yield _bars(state, ())


# Snowfall ------------------------------------------------------------------------------

VILLAGE = (  # houses with snowy roofs, a church and a fir; "y" windows light up
    "..........W.........",
    ".........WWW........",
    "..........r.....g...",
    "....rr...rrr...ggg..",
    "...rrrr..ryr..ggggg.",
    "..rryrr..rrr...ggg..",
    "..rrrrr..ryr..ggggg.",
    "WWWWWWWWWWWWWWWWWWWW",
)
VILLAGE_PALETTE = {"W": WHITE, "r": hue(0), "g": hue(120), "y": YELLOW}
SNOW_LIMIT = 4  # rows of snow on the ground before a thaw clears it
FLAKES = 14
SLEIGH = ("rr.rr.rr.....", ".rrrrrrrryyy.", "..W.W.W.W..W.")
SLEIGH_CHANCE = 0.002  # per frame: one every couple of minutes at 10 fps


def snowfall(rng: random.Random) -> Frames:
    """Snow falling on a village on a winter night, drifting with the wind. Flakes
    settle where they land, so snow builds up on the ground, until a thaw. Windows
    light up and go dark, and now and then a sleigh crosses the sky."""
    top = SIZE - len(VILLAGE)
    flakes = [[rng.uniform(0, SIZE), rng.uniform(-SIZE, top)] for _ in range(FLAKES)]
    depth = [0] * SIZE  # snow lying on the ground, rows per column
    windows = {
        (x, top + y): rng.random() < 0.6
        for y, row in enumerate(VILLAGE)
        for x, char in enumerate(row)
        if char == "y"
    }
    wind, sleigh = 0.0, None
    while True:
        wind = max(-0.4, min(0.4, wind + rng.uniform(-0.03, 0.03)))
        canvas = render.Canvas()
        canvas.bitmap(0, top, VILLAGE, VILLAGE_PALETTE)
        for spot, lit in windows.items():
            if rng.random() < 0.004:
                windows[spot] = not lit
            if not windows[spot]:
                canvas.set(*spot, OFF)
        if sleigh is None and rng.random() < SLEIGH_CHANCE:
            sleigh = -len(SLEIGH[0]) * 1.0
        if sleigh is not None:
            canvas.bitmap(round(sleigh), 2 + round(math.sin(sleigh / 3)), SLEIGH, VILLAGE_PALETTE)
            sleigh = sleigh + 0.3 if sleigh < SIZE else None
        for x, rows in enumerate(depth):
            for r in range(rows):
                canvas.set(x, SIZE - 2 - r, WHITE)
        for flake in flakes:
            flake[0] = (flake[0] + wind + rng.uniform(-0.2, 0.2)) % SIZE
            flake[1] += 0.25
            x = int(flake[0])
            ground = SIZE - 2 - depth[x]
            if flake[1] >= ground and _open_sky(x, ground, top):
                depth[x] += 1
                flake[:] = [rng.uniform(0, SIZE), rng.uniform(-6, 0)]
            elif flake[1] >= SIZE - 1:
                flake[:] = [rng.uniform(0, SIZE), rng.uniform(-6, 0)]
            else:
                canvas.set(x, round(flake[1]), WHITE)
        if max(depth) > SNOW_LIMIT:
            depth = [max(d - 1, 0) for d in depth]  # a mild spell
        yield canvas.grid()


def _open_sky(x: int, y: int, top: int) -> bool:
    """Whether snow can lie at (x, y): only in front of empty sky, not on a house."""
    row = y - top
    return row < 0 or VILLAGE[row][x] == "."


# Christmas countdown -------------------------------------------------------------------

COUNTDOWN_GOLD, COUNTDOWN_RED = hue(50), hue(0)
STAR = ("..y..", ".yyy.", "yyyyy", ".yyy.", ".y.y.")


def until_christmas(when: datetime) -> timedelta:
    """Time left until Christmas Day begins (25 December, 00:00 where `when` is),
    zero on the day itself."""
    christmas = when.replace(month=12, day=25, hour=0, minute=0, second=0, microsecond=0)
    if when.date() > christmas.date():
        christmas = christmas.replace(year=when.year + 1)
    return max(christmas - when, timedelta(0))


def countdown(_: object, now: Callable[[], datetime]) -> Frames:
    """Days to Christmas in big gold digits under a twinkling star, the hours and
    minutes below, and a row of lights along the bottom that fills up minute by
    minute as the seconds go by. On Christmas Day the star shines over a tree."""
    rng = random.Random()
    while True:
        when = now()
        left = until_christmas(when)
        canvas = render.Canvas()
        if left == timedelta(0):
            _christmas_day(canvas, rng)
        else:
            canvas.bitmap(0, 0, STAR, {"y": WHITE if rng.random() < 0.15 else YELLOW})
            days = str(left.days)
            canvas.text(SIZE - render.BIG.width(days), 1, days, COUNTDOWN_GOLD, render.BIG)
            hours, rest = divmod(left.seconds, 3600)
            text = f"{hours:02}:{rest // 60:02}"
            canvas.text((SIZE - render.SMALL.width(text)) // 2, 11, text, COUNTDOWN_RED)
            lit = round((60 - rest % 60) / 60 * SIZE)  # empties each minute, as it counts down
            for x in range(lit):
                canvas.set(x, SIZE - 1, WHITE)
        yield canvas.grid()


def _christmas_day(canvas: render.Canvas, rng: random.Random) -> None:
    canvas.bitmap(7, 0, STAR, {"y": YELLOW})
    for row in range(5, 17):
        half = (row - 5) // 2 + 1
        for x in range(10 - half, 10 + half):
            lights = rng.random() < 0.12
            canvas.set(
                x, row, rng.choice((COUNTDOWN_RED, COUNTDOWN_GOLD, WHITE)) if lights else hue(120)
            )
    canvas.fill(9, 17, 2, 3, hue(25))


# Fourier epicycles -------------------------------------------------------------------
#
# Any closed curve is a sum of circles turning at whole-number speeds: its discrete
# Fourier transform. Here a chain of them, biggest first, each turning on the end of
# the one before, draws a shape with its tip, the way Ptolemy's epicycles drew the
# planets' paths.

FOURIER_POINTS = 96  # samples of each shape, and frames to draw it once
FOURIER_TERMS = 14  # circles in the chain
FOURIER_HOLD = 30  # frames to admire the finished shape


def _heart(t: float) -> complex:
    x = 16 * math.sin(t) ** 3
    y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
    return complex(x, -y) / 18


def _star(t: float) -> complex:
    """A five-pointed star, its outline walked at an even pace."""
    corners = [
        (0.9 if k % 2 == 0 else 0.38) * cmath.exp(1j * (math.pi * k / 5 - math.pi / 2))
        for k in range(10)
    ]
    position = t / (2 * math.pi) * 10
    k = int(position) % 10
    return corners[k] + (corners[(k + 1) % 10] - corners[k]) * (position - int(position))


def _tree(t: float) -> complex:
    outline = [(0, -0.95), (0.45, -0.3), (0.25, -0.3), (0.7, 0.4), (0.12, 0.4), (0.12, 0.85),
               (-0.12, 0.85), (-0.12, 0.4), (-0.7, 0.4), (-0.25, -0.3), (-0.45, -0.3)]  # fmt: skip
    corners = [complex(x, y) for x, y in outline]
    position = t / (2 * math.pi) * len(corners)
    k = int(position) % len(corners)
    return corners[k] + (corners[(k + 1) % len(corners)] - corners[k]) * (position - int(position))


SHAPES = ((_heart, hue(345)), (_star, hue(50)), (_tree, hue(120)))


def fourier_terms(shape: Callable[[float], complex]) -> list[tuple[int, complex]]:
    """(speed, coefficient) of the biggest FOURIER_TERMS circles, biggest first."""
    n = FOURIER_POINTS
    samples = [shape(2 * math.pi * k / n) for k in range(n)]
    terms = []
    for speed in range(-n // 2, n // 2):
        coefficient = (
            sum(z * cmath.exp(-2j * math.pi * speed * k / n) for k, z in enumerate(samples)) / n
        )
        terms.append((speed, coefficient))
    terms.sort(key=lambda term: -abs(term[1]))
    return terms[:FOURIER_TERMS]


def fourier(rng: random.Random) -> Frames:
    """A heart, a star and a Christmas tree in turn (starting with any), each drawn
    by a chain of rotating circles (white joints) whose tip leaves a coloured trail."""
    scale = 9.0
    centre = complex(9.5, 9.5)
    first = rng.randrange(len(SHAPES))
    while True:
        for shape, colour in SHAPES[first:] + SHAPES[:first]:
            terms = fourier_terms(shape)
            trail: list[tuple[int, int]] = []
            for k in range(FOURIER_POINTS + FOURIER_HOLD):
                t = 2 * math.pi * min(k, FOURIER_POINTS) / FOURIER_POINTS
                grid = [[OFF] * SIZE for _ in range(SIZE)]
                point = centre
                joints = []
                for speed, coefficient in terms:
                    joints.append(point)
                    point += scale * coefficient * cmath.exp(1j * speed * t)
                if k <= FOURIER_POINTS:
                    trail.append((round(point.real), round(point.imag)))
                for x, y in trail:
                    if 0 <= x < SIZE and 0 <= y < SIZE:
                        grid[y][x] = colour
                if k < FOURIER_POINTS:
                    for joint in joints[1:6]:  # the big circles' joints; the rest blur
                        x, y = round(joint.real), round(joint.imag)
                        if 0 <= x < SIZE and 0 <= y < SIZE:
                            grid[y][x] = WHITE
                yield grid


# Mandelbrot zoom -----------------------------------------------------------------------

MANDELBROT_TARGETS = (  # well-known spots that stay interesting all the way down
    complex(-0.743643887037151, 0.131825904205330),  # a spiral in Seahorse Valley
    complex(-0.77568377, 0.13646737),  # a double spiral near the Seahorse
    complex(0.001643721971153, -0.822467633298876),  # a branch point off the bottom bulb
    complex(-1.7499, 0.0),  # a small copy of the whole set on the needle
    complex(0.2549, 0.0005),  # Elephant Valley
)
MANDELBROT_ZOOM = 1.015  # per frame: at 12 frames a second, a fifth deeper each second
MANDELBROT_DEEPEST = 1e-6  # width at which it starts again
MANDELBROT_TURN = 12  # degrees round the colour wheel per escape step


def mandelbrot_frame(width: float, centre: complex = MANDELBROT_TARGETS[0]) -> curtain.Grid:
    """The Mandelbrot set `width` across round `centre`: black inside, and outside
    coloured round the wheel by how many steps z -> z^2 + c takes to escape."""
    steps = int(60 + 40 * math.log10(4 / width))
    grid = []
    for py in range(SIZE):
        row = []
        for px in range(SIZE):
            c = centre + complex(px - 9.5, py - 9.5) * width / SIZE
            n = fractals.escape_time(0j, c, steps)
            if n is None:
                row.append(OFF)
            else:
                row.append(fractals.cycle(0, MANDELBROT_TURN, n))
        grid.append(row)
    return grid


def mandelbrot(rng: random.Random) -> Callable[[float], curtain.Grid]:
    """Slow dives into the Mandelbrot set, each towards one of a few famous spots:
    the picture at any step, fractions too, so a stream can draw as many frames as
    the light can take."""
    per_dive = math.log(3.0 / MANDELBROT_DEEPEST) / math.log(MANDELBROT_ZOOM)
    targets: list[complex] = []

    def at(step: float) -> curtain.Grid:
        dive, into = divmod(step, per_dive)
        while len(targets) <= dive:
            targets.append(rng.choice(MANDELBROT_TARGETS))
        return mandelbrot_frame(3.0 / MANDELBROT_ZOOM**into, targets[int(dive)])

    return at
