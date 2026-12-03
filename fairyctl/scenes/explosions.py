"""Every nuclear explosion, 1945 to 2017, a year a second: 2,057 of them, two in war.

Each flashes white where it went off and leaves its test site lit in its country's
colour; those of a megaton or more send out a ring, and the two dropped in war,
on Hiroshima and Nagasaki, ring red. The bar below counts the year's explosions,
up to 1962's 178. After the treaty of 1963 most went underground; the last in the
atmosphere was China's in 1980, and since 1998 only North Korea has tested.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RED, RGB, WHITE, hue
from fairyctl.scenes import earthview, explosions_data
from fairyctl.scenes.knobs import Settings

FPS = 10
YEAR_FRAMES = 10  # a year a second
HOLD_YEARS = 3  # the last year stays up this long before it starts again
FIRST_YEAR = explosions_data.EXPLOSIONS[0][0] // 10000
LAST_YEAR = explosions_data.EXPLOSIONS[-1][0] // 10000
FLASH = 3  # frames a new explosion shows white
MEGATON = 1000  # kilotons from which an explosion rings
PER_PIXEL = 9  # explosions in a year for each pixel of the bar: 1962's fill it

# United States, Soviet Union, United Kingdom, France, China, India, Pakistan, North Korea
COLOURS: tuple[RGB, ...] = (
    hue(200),
    hue(0),
    hue(120),
    hue(300),
    hue(55),
    hue(30),
    hue(30),
    hue(160),
)
BAR = hue(15)
KNOBS = earthview.VIEW_KNOBS


def _year(date: int) -> float:
    """A date as YYYYMMDD in years, the fraction for how far through the year it is."""
    year, month, day = date // 10000, date // 100 % 100, date % 100
    return year + (max(month, 1) - 1) / 12 + (max(day, 1) - 1) / 365


# (year with its fraction, latitude, longitude, country, kilotons, in war)
EVENTS = tuple((_year(e[0]), *e[1:]) for e in explosions_data.EXPLOSIONS)


def draw(year: float, view: earthview.View | None = None) -> curtain.Grid:
    """Every explosion up to `year` (with its fraction), new ones flashing."""
    view = view or earthview.flat()
    grid = earthview.dark(view)
    frame = 1 / YEAR_FRAMES
    flashes = []
    pixels: dict[tuple[float, float], tuple[int, int] | None] = {}  # sites test again and again
    for when, lat, lon, country, kilotons, war in EVENTS:
        if when > year:
            break
        if (lat, lon) not in pixels:
            pixels[lat, lon] = view.pixel(lat, lon)
        spot = pixels[lat, lon]
        if spot is None:
            continue
        x, y = spot
        grid[y][x] = COLOURS[country]
        age = int((year - when) / frame)
        if age < FLASH:
            flashes.append((x, y, age, kilotons, war))
    for x, y, age, kilotons, war in flashes:
        grid[y][x] = WHITE
        if war or kilotons >= MEGATON:
            earthview.ring(grid, view, x, y, age + 1, RED if war else WHITE)
    this_year = sum(1 for e in EVENTS if int(e[0]) == int(year) and e[0] <= year)
    earthview.bar(grid, this_year / PER_PIXEL / curtain.CURTAIN_COLUMNS, BAR)
    earthview.caption(grid, str(int(year)))
    return grid


def frames(_: random.Random, knobs: Settings) -> Iterator[curtain.Grid]:
    """The years round and round, the globe spinning on throughout."""
    turning = earthview.Turning(-120.0)  # Nevada first
    years = LAST_YEAR - FIRST_YEAR + 1
    loop = (years + HOLD_YEARS) * YEAR_FRAMES
    for step in itertools.count():
        year = FIRST_YEAR + min(step % loop / YEAR_FRAMES, years - 1e-6)
        yield draw(year, turning.view(knobs))
