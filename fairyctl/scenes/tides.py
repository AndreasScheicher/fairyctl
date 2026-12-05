"""The tide at the sea nearest home, live: a harbour wall with the water rising and
falling, and the next day's tide as a curve above.

Sea levels come from Open-Meteo's marine forecast (`sea_level_height_msl`, tides
and surge together), hourly, for the sea cell nearest the place asked for.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue, ramp
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Point = tuple[float, float]

TIDE_URL = "https://marine-api.open-meteo.com/v1/marine"
TIDE_REFRESH = 6 * 3600  # seconds; the forecast covers two days ahead
FPS = 8
CURVE_ROWS = (0, 5)  # the next day's curve, top and bottom row
CURVE_BEFORE = 6  # hours shown before now; each column is 1.2 hours
HIGH_ROW, LOW_ROW = 9, 18  # the water's surface at high and low tide
POST = 2  # the column of the tide gauge on the harbour wall
WALL = hue(30)
BOAT_LEFT = 12
# The boat from its mast's top down to the keel, the hull's row on the water line.
BOAT = (
    "..W...",
    "..Wy..",
    ".oWyy.",
    "ooWyyy",
    "rrrrrr",
    ".kkkk.",  # the keel: shown only where it's lifted out of the water
)
BOAT_COLOURS = {"W": WHITE, "y": hue(50), "o": hue(20), "r": hue(0), "k": hue(0)}


@dataclass(frozen=True)
class Tide:
    """Sea levels (metres) at times (seconds since 1970), oldest first."""

    times: tuple[float, ...]
    levels: tuple[float, ...]

    def at(self, when: float) -> float | None:
        """The level at `when`, between the hourly values, or None outside them."""
        if not self.times or not self.times[0] <= when <= self.times[-1]:
            return None
        k = min(bisect.bisect_right(self.times, when), len(self.times) - 1)
        if k == 0:
            return self.levels[0]
        t0, t1 = self.times[k - 1], self.times[k]
        share = (when - t0) / (t1 - t0) if t1 > t0 else 0.0
        smooth = (1 - math.cos(math.pi * share)) / 2  # tides turn gently
        return self.levels[k - 1] + (self.levels[k] - self.levels[k - 1]) * smooth

    def range(self) -> tuple[float, float]:
        return min(self.levels), max(self.levels)


def tide_query(latitude: float, longitude: float) -> dict[str, Any]:
    return {
        "latitude": f"{latitude:.2f}",
        "longitude": f"{longitude:.2f}",
        "hourly": "sea_level_height_msl",
        "timeformat": "unixtime",
        "past_days": 1,
        "forecast_days": 2,
        "cell_selection": "sea",
    }


def parse_tide(data: Any) -> Tide:
    try:
        hourly = data["hourly"]
        pairs = [
            (float(t), float(level))
            for t, level in zip(hourly["time"], hourly["sea_level_height_msl"], strict=True)
            if level is not None
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected sea level data: {exc!r}") from None
    if len(pairs) < 6:
        raise FetchError("no sea levels near home")
    pairs.sort()
    return Tide(tuple(t for t, _ in pairs), tuple(level for _, level in pairs))


def tides(
    home: Point | None, now: Callable[[], datetime], tide: Callable[[], Tide | None]
) -> Frames:
    """The harbour: a wall with a gauge (white marks), the water rising and falling
    with the tide, waves running along its surface, a boat riding on it. Above,
    the tide from 6 hours ago to 18 hours ahead, now in white. Blue deepens with
    depth; while no data has come, the sea lies still at half tide."""

    frame = 0
    while True:
        when = now().timestamp()
        latest = tide()
        level = latest.at(when) if latest else None
        grid = [[OFF] * SIZE for _ in range(SIZE)]
        if latest is not None and level is not None:
            low, high = latest.range()
            span = max(high - low, 0.01)
            share = (level - low) / span
            for x in range(SIZE):
                hours = (x + 0.5) * 1.2 - CURVE_BEFORE
                ahead = latest.at(when + hours * 3600)
                if ahead is not None:
                    top, bottom = CURVE_ROWS
                    row = round(bottom - (ahead - low) / span * (bottom - top))
                    grid[row][x] = (
                        WHITE
                        if x == int(CURVE_BEFORE / 1.2)
                        else ramp(190, 160, (ahead - low) / span)
                    )
        else:
            share = 0.5
        surface = LOW_ROW - share * (LOW_ROW - HIGH_ROW)
        _harbour(grid, surface, frame)
        yield grid
        frame += 1


def _harbour(grid: curtain.Grid, surface: float, frame: int) -> None:
    for y in range(HIGH_ROW - 1, SIZE):  # the wall and its gauge
        grid[y][POST - 1] = WALL
        grid[y][POST] = WHITE if (y - HIGH_ROW) % 3 == 0 else WALL
    tops = {}
    for x in range(POST + 1, SIZE):
        wave = 0.45 * math.sin(x * 0.9 - frame * 0.35) + 0.25 * math.sin(x * 0.4 + frame * 0.2)
        top = tops[x] = round(surface + wave)
        for y in range(max(top, 0), SIZE):
            depth = (y - top) / (SIZE - top) if top < SIZE else 0
            grid[y][x] = ramp(195, 235, depth)
        if 0 <= top < SIZE and math.sin(x * 0.9 - frame * 0.35) > 0.85:
            grid[top][x] = WHITE  # a crest catching the light
    bob = round(surface + 0.45 * math.sin(BOAT_LEFT * 0.9 + 1.5 - frame * 0.35))
    for i, row in enumerate(BOAT):
        y = bob - len(BOAT) + 1 + i  # the keel's row is the water line
        for dx, c in enumerate(row):
            x = BOAT_LEFT + dx
            if c == "." or not (0 <= y < SIZE and x < SIZE):
                continue
            if c == "k" and y >= tops[x]:
                continue  # under water
            grid[y][x] = BOAT_COLOURS[c]
