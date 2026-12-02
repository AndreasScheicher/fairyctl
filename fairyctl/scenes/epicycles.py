"""Fourier epicycles for pictures: a chain of circles traces a drawing's outline,
then the drawing fills in.

The outline is the drawing's edge, walked from pixel to nearest pixel round the
shape; its discrete Fourier transform gives the circles, as in `live/fourier`.
"""

from __future__ import annotations

import cmath
import math
import random
from collections.abc import Iterator

from fairyctl import drawing
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE
from fairyctl.scenes import holiday

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Pixel = tuple[int, int]

EPICYCLE_TERMS = 24  # circles in the chain: enough for corners to show
EPICYCLE_POINTS = 120  # samples round the outline, and frames to trace it
EPICYCLE_FILL = 20  # frames to fill the picture in, a row at a time
EPICYCLE_HOLD = 50


def pictures() -> list[dict[Pixel, RGB]]:
    """The pictures to trace, as {(x, y): colour} of their lit pixels: the library
    drawings' first frames, and the app's Christmas tree and snowman."""
    found = []
    for art in drawing.load_folder(drawing.LIBRARY).values():
        grid = art.grids()[0]
        found.append(
            {(x, y): grid[y][x] for y in range(SIZE) for x in range(SIZE) if grid[y][x] != OFF}
        )
    for art in (holiday.TREE, holiday.SNOWMAN):
        found.append({(x, y): holiday.COLOURS[c] for x, y, c in holiday.sprite(art)})
    return found


def outline(lit: set[Pixel]) -> list[Pixel]:
    """The picture's outer edge in order round it: the lit pixels that touch the
    outside (the unlit pixels reachable from beyond the border), walked from the
    top, always on to the nearest one not yet visited."""
    outside: set[Pixel] = set()
    todo = [(-1, -1)]
    while todo:
        x, y = todo.pop()
        if (x, y) in outside or (x, y) in lit or not (-1 <= x <= SIZE and -1 <= y <= SIZE):
            continue
        outside.add((x, y))
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    edge = {
        (x, y)
        for x, y in lit
        if any(n in outside for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    }
    path = [min(edge, key=lambda p: (p[1], p[0]))]
    left = edge - {path[0]}
    while left:
        x, y = path[-1]
        nearest = min(left, key=lambda p: ((p[0] - x) ** 2 + (p[1] - y) ** 2, p[1], p[0]))
        path.append(nearest)
        left.remove(nearest)
    return path


def resample(path: list[Pixel], count: int) -> list[complex]:
    """`count` points evenly spaced along the closed path."""
    points = [complex(x, y) for x, y in path]
    lengths = [abs(points[(k + 1) % len(points)] - points[k]) for k in range(len(points))]
    total = sum(lengths)
    samples = []
    k, walked = 0, 0.0
    for i in range(count):
        target = total * i / count
        while walked + lengths[k] < target:
            walked += lengths[k]
            k += 1
        share = (target - walked) / lengths[k] if lengths[k] else 0.0
        a, b = points[k], points[(k + 1) % len(points)]
        samples.append(a + (b - a) * share)
    return samples


def circles(samples: list[complex]) -> list[tuple[int, complex]]:
    """(speed, coefficient) of the biggest circles, biggest first."""
    n = len(samples)
    terms = [
        (
            speed,
            sum(z * cmath.exp(-2j * math.pi * speed * k / n) for k, z in enumerate(samples)) / n,
        )
        for speed in range(-n // 2, n // 2)
    ]
    terms.sort(key=lambda term: -abs(term[1]))
    return terms[:EPICYCLE_TERMS]


def _nearest_colour(picture: dict[Pixel, RGB], x: int, y: int) -> RGB:
    return picture[min(picture, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)]


def epicycles(rng: random.Random) -> Frames:
    """The pictures in turn (starting with any): circles on circles trace each
    one's outline in its own colours, the joints of the biggest circles in white;
    then the picture fills in from the top, is held, and the next begins."""
    found = pictures()
    first = rng.randrange(len(found))
    while True:
        for picture in found[first:] + found[:first]:
            terms = circles(resample(outline(set(picture)), EPICYCLE_POINTS))
            trail = [[OFF] * SIZE for _ in range(SIZE)]
            for k in range(EPICYCLE_POINTS + 1):
                t = 2 * math.pi * k / EPICYCLE_POINTS
                point, joints = 0j, []
                for speed, coefficient in terms:
                    joints.append(point)
                    point += coefficient * cmath.exp(1j * speed * t)
                x, y = round(point.real), round(point.imag)
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    trail[y][x] = _nearest_colour(picture, x, y)
                shown = [row[:] for row in trail]
                for joint in joints[2:7]:  # the big circles' joints (the first is fixed)
                    jx, jy = round(joint.real), round(joint.imag)
                    if 0 <= jx < SIZE and 0 <= jy < SIZE:
                        shown[jy][jx] = WHITE
                yield shown
            for row in range(SIZE):
                for x in range(SIZE):
                    if (x, row) in picture:
                        trail[row][x] = picture[(x, row)]
                for _ in range(EPICYCLE_FILL // SIZE or 1):
                    yield [r[:] for r in trail]
            for _ in range(EPICYCLE_HOLD):
                yield trail
