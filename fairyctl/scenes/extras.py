"""More live scenes: the solar system as it is today, sorting algorithms at work,
and snow falling on a village at Christmas.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, YELLOW, hue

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
