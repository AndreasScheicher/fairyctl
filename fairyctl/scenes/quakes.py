"""The last month's earthquakes, replayed: every one of magnitude 4.5 or more that
the USGS recorded worldwide, a day a second, with the date below the map.

Each flashes white where it struck and stays, coloured by how deep it was:
shallow red, intermediate yellow, deep magenta, on green land and a blue sea. The
strongest send a ring out. By the
end of the month the plates' edges have drawn themselves: the Pacific's Ring of
Fire, the Alpine-Himalayan belt, the mid-ocean ridges, and deep quakes only where
one plate dives under another.

The list comes from the USGS GeoJSON feed (public domain, updated every minute).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RGB, WHITE, hue
from fairyctl.scenes import daynight, earthview
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
MAP_ROWS = daynight.MAP_ROWS
BAR_ROW = MAP_ROWS
Frames = Iterator[curtain.Grid]
Point = daynight.Point

QUAKES_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_month.geojson"
QUAKES_REFRESH = 30 * 60  # seconds
FPS = 10
DAYS = 30  # the month replayed
LAPSE = timedelta(days=0.1)  # per frame: a day a second
HOLD = 40  # frames the whole month stays up before it starts again
FLASH = 4  # frames a new quake shows white

SHALLOW, MIDDLE, DEEP = hue(0), hue(55), hue(300)
PASSED = hue(30)
# Rings by magnitude: (from magnitude, the frames each ring radius shows)
RINGS = ((7.0, (1, 2, 3)), (6.0, (1, 2)))


@dataclass(frozen=True)
class Quake:
    time: float  # seconds since 1970
    lat: float
    lon: float
    magnitude: float
    depth: float  # km


def parse_quakes(data: Any) -> tuple[Quake, ...]:
    """The USGS GeoJSON feed's quakes, oldest first."""
    quakes = []
    try:
        for feature in data["features"]:
            magnitude = feature["properties"]["mag"]
            if magnitude is None:
                continue
            lon, lat, depth = feature["geometry"]["coordinates"][:3]
            when = float(feature["properties"]["time"]) / 1000
            quakes.append(Quake(when, float(lat), float(lon), float(magnitude), float(depth)))
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected earthquake data: {exc!r}") from None
    return tuple(sorted(quakes, key=lambda q: q.time))


def depth_colour(depth: float) -> RGB:
    """Shallow (under 70 km) red, intermediate yellow, deep (over 300 km) magenta."""
    return SHALLOW if depth < 70 else MIDDLE if depth < 300 else DEEP


KNOBS = earthview.VIEW_KNOBS


def draw(
    quakes: tuple[Quake, ...],
    start: float,
    when: float,
    end: float,
    view: earthview.View | None = None,
) -> curtain.Grid:
    """The quakes from `start` up to `when`, new ones flashing, on the plain Earth,
    with a bar for the month below."""
    view = view or earthview.flat()
    grid = earthview.plain(view)
    strongest: dict[tuple[int, int], Quake] = {}
    flashes: list[tuple[tuple[int, int], Quake, int]] = []
    frame_seconds = LAPSE.total_seconds()
    for quake in quakes:
        if not start <= quake.time <= when:
            continue
        spot = view.pixel(quake.lat, quake.lon)
        if spot is None:
            continue
        if spot not in strongest or quake.magnitude >= strongest[spot].magnitude:
            strongest[spot] = quake
        age = math.floor((when - quake.time) / frame_seconds)
        flashes.append((spot, quake, age))
    for (x, y), quake in strongest.items():
        grid[y][x] = depth_colour(quake.depth)
    for (x, y), quake, age in flashes:
        if age < FLASH:
            grid[y][x] = WHITE
        for magnitude, frames in RINGS:
            if quake.magnitude >= magnitude:
                for radius, shown in enumerate(frames, 1):
                    if age == shown:
                        earthview.ring(grid, view, x, y, radius, WHITE)
                break
    earthview.bar(grid, (when - start) / (end - start), PASSED)
    return grid


def quakes(
    _: Point | None,
    now: Callable[[], datetime],
    feed: Callable[[], tuple[Quake, ...] | None],
    knobs: Settings,
) -> Frames:
    """The month replayed, a day a second, then held a moment and played again with
    whatever has come in since; the globe spins on throughout. The plain Earth alone
    until the list has come."""
    turning = earthview.Turning(140.0)  # the western Pacific, its busiest side
    when: datetime | None = None
    held = 0
    while True:
        latest = feed()
        clock = now()
        view = turning.view(knobs)
        if latest is None:
            grid = earthview.plain(view)
            earthview.caption(grid, f"{clock.day}.{clock.month}")
            yield grid
            continue
        end = clock
        start = end - timedelta(days=DAYS)
        if when is None:
            when = start
        grid = draw(latest, start.timestamp(), when.timestamp(), end.timestamp(), view)
        earthview.caption(grid, f"{when.day}.{when.month}")
        yield grid
        if when >= end:
            held += 1
            if held > HOLD:
                when, held = None, 0
        else:
            when = min(when + LAPSE, end)
