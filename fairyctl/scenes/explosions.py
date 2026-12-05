"""Every nuclear explosion, 1945 to 2017, a year a second: 2,057 of them, two in war.

It opens on the summer of 1945 in slow motion, four frames a day, while the globe
turns from New Mexico to Japan: the first test, Trinity, on 16 July, then the two
dropped in war, on Hiroshima on 6 August and Nagasaki three days later, each
flashing with a ring growing round it (red for war), the date below. Then the years
run on: each explosion flashes white where it went off and leaves its test site lit
in its country's colour on green land and a blue sea, and those of a megaton or more
send out a ring. The bar below counts the year's explosions, up to 1962's 178.
After the treaty of 1963 most went underground; the last in the atmosphere was
China's in 1980, and since 1998 only North Korea has tested.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Iterator
from datetime import date, timedelta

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
# The opening: the summer of 1945, Trinity to Nagasaki, slowed down.
DAY_FRAMES = 4  # frames a day
OPENING = (19450714, 19450812)  # from, to (as YYYYMMDD)
OPENING_FLASH = 12  # frames each of the first three shows, its ring growing
START_TURN = -110.0  # the longitude facing us at the start: New Mexico, turning to Japan

# United States, Soviet Union, United Kingdom, France, China, India, Pakistan, North
# Korea: none green or blue, which are the land's and the sea's.
COLOURS: tuple[RGB, ...] = (
    hue(55),
    hue(0),
    hue(270),
    hue(310),
    hue(28),
    hue(175),
    hue(175),
    hue(340),
)
BAR = hue(15)
KNOBS = earthview.VIEW_KNOBS


def _year(day: int) -> float:
    """A date as YYYYMMDD in years, the fraction for how far through the year it is."""
    year, month, day = day // 10000, day // 100 % 100, day % 100
    return year + (max(month, 1) - 1) / 12 + (max(day, 1) - 1) / 365


# (year with its fraction, latitude, longitude, country, kilotons, in war)
EVENTS = tuple((_year(e[0]), *e[1:]) for e in explosions_data.EXPLOSIONS)


def draw(
    year: float,
    view: earthview.View | None = None,
    pace: float = YEAR_FRAMES,
    flash: int = FLASH,
    label: str | None = None,
) -> curtain.Grid:
    """Every explosion up to `year` (with its fraction), new ones flashing for
    `flash` frames at `pace` frames a year; below, the year or `label`."""
    view = view or earthview.flat()
    grid = earthview.plain(view)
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
        age = int((year - when) * pace + 1e-6)  # the opening hits a frame exactly
        if age < flash:
            flashes.append((x, y, age, kilotons, war))
    for x, y, age, kilotons, war in flashes:
        grid[y][x] = WHITE
        if war or kilotons >= MEGATON or flash > FLASH:
            radius = 1 + age * 3 // flash  # 1 to 3, growing while it flashes
            earthview.ring(grid, view, x, y, radius, RED if war else WHITE)
    this_year = sum(1 for e in EVENTS if int(e[0]) == int(year) and e[0] <= year)
    earthview.bar(grid, this_year / PER_PIXEL / curtain.CURTAIN_COLUMNS, BAR)
    earthview.caption(grid, label or str(int(year)))
    return grid


def opening() -> list[tuple[float, str]]:
    """The opening's frames: (year with its fraction, the date as day.month)."""
    start, end = (date(d // 10000, d // 100 % 100, d % 100) for d in OPENING)
    shown = []
    for i in range((end - start).days * DAY_FRAMES):
        day = start + timedelta(days=i // DAY_FRAMES)
        year = _year(int(f"{day:%Y%m%d}")) + i % DAY_FRAMES / DAY_FRAMES / 365
        shown.append((year, f"{day.day}.{day.month}"))
    return shown


def frames(_: random.Random, knobs: Settings) -> Iterator[curtain.Grid]:
    """The summer of 1945 slowed down, then the years round and round, the globe
    spinning on throughout (from New Mexico each time round)."""
    turning = earthview.Turning(START_TURN)
    slow = opening()
    after = slow[-1][0]
    years = LAST_YEAR + 1 - after
    loop = len(slow) + int((years + HOLD_YEARS) * YEAR_FRAMES)
    for step in itertools.count():
        at = step % loop
        if at == 0:
            turning.turn = START_TURN
        view = turning.view(knobs)
        if at < len(slow):
            year, label = slow[at]
            yield draw(year, view, DAY_FRAMES * 365, OPENING_FLASH, label)
        else:
            year = after + min((at - len(slow)) / YEAR_FRAMES, years - 1e-6)
            yield draw(year, view)
