"""The ocean's surface currents, from the last week's flow at every sea pixel of the
map: particles drifting with them, the sea coloured by how fast it moves, and the
land left dark.

Open-Meteo's marine forecast gives the current each hour (Mercator Ocean's global
model, tides included). Averaging a week of hours cancels out the tides and most
eddies, which leaves the great currents: westwards along the equator, eastwards
round Antarctica, the drifts across the northern oceans. Each pixel is a single
place, so narrow currents such as the Gulf Stream only show where one lands on
them. The particles move about two weeks of real drift a frame.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import daynight, earthview
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Point = daynight.Point

CURRENTS_URL = "https://marine-api.open-meteo.com/v1/marine"
CURRENTS_REFRESH = 6 * 3600  # seconds; a week's average barely changes
FPS = 10
PARTICLES = 40
DRIFT_TIME = 1_200_000.0  # seconds of real flow a frame: two weeks
# The sea in three colours by its mean speed, (from m/s, colour): few enough to tell
# apart, and the turning globe changes fewer pixels than a smooth shading would.
SPEEDS = ((0.0, hue(240)), (0.1, hue(205)), (0.25, hue(175)))
KNOBS = earthview.VIEW_KNOBS

# The sea pixels of the map, row by row: the places fetched.
SEA: tuple[int, ...] = tuple(
    y * SIZE + x
    for y, row in enumerate(daynight.PIXELS)
    for x, (kind, _) in enumerate(row)
    if kind == "."
)


@dataclass(frozen=True)
class Currents:
    """The mean flow (east, north in m/s) at every map pixel, row by row: none on land."""

    flow: earthview.Flow

    def speed(self) -> tuple[float, ...]:
        return tuple(math.hypot(e, n) for e, n in self.flow)


def currents_query() -> dict[str, Any]:
    centres = [daynight.PIXELS[i // SIZE][i % SIZE][1] for i in SEA]
    return {
        "latitude": ",".join(f"{lat:.1f}" for lat, _ in centres),
        "longitude": ",".join(f"{lon:.1f}" for _, lon in centres),
        "hourly": "ocean_current_velocity,ocean_current_direction",
        "past_days": 7,
        "forecast_days": 1,
        "timeformat": "unixtime",
        "cell_selection": "sea",
    }


def parse_currents(data: Any) -> Currents:
    """Open-Meteo's reply for the sea pixels: each one's mean over all its hours.
    The direction is where the water flows to; speeds come in km/h."""
    flow = [(0.0, 0.0)] * (daynight.MAP_ROWS * SIZE)
    try:
        if not isinstance(data, list) or len(data) != len(SEA):
            raise ValueError(f"expected {len(SEA)} places")
        for i, place in zip(SEA, data, strict=True):
            hourly = place["hourly"]
            east = north = 0.0
            count = 0
            pairs = zip(
                hourly["ocean_current_velocity"], hourly["ocean_current_direction"], strict=True
            )
            for speed, direction in pairs:
                if speed is None or direction is None:
                    continue
                angle = math.radians(direction)
                east += speed / 3.6 * math.sin(angle)
                north += speed / 3.6 * math.cos(angle)
                count += 1
            if count:
                flow[i] = (east / count, north / count)
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected ocean current data: {exc!r}") from None
    return Currents(tuple(flow))


def _at_sea(lat: float, lon: float) -> bool:
    return earthview.surface(lat, lon) == "."


def draw(data: Currents | None, view: earthview.View) -> curtain.Grid:
    """The sea coloured by speed (all one blue while none is known), the land dark."""
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    speed = data.speed() if data else None
    for spot in view.spots:
        if spot.kind == ".":
            fast = earthview.sample(speed, spot.lat, spot.lon) if speed else 0.0
            grid[spot.y][spot.x] = speed_colour(fast)
    return grid


def speed_colour(speed: float) -> RGB:
    """Deep blue for slow water, then blue, then turquoise for the fastest."""
    return [colour for low, colour in SPEEDS if speed >= low][-1]


def currents(
    home: Point | None,
    now: Callable[[], datetime],
    feed: Callable[[], Currents | None],
    rng: random.Random,
    knobs: Settings,
) -> Frames:
    """The oceans on a big turning globe (or the flat map), white particles riding
    the currents."""
    turning = earthview.Turning(-30.0, earthview.LARGE)  # the Atlantic first
    drift = earthview.Drift(PARTICLES, DRIFT_TIME, rng, _at_sea)
    while True:
        data = feed()
        view = turning.view(knobs)
        grid = draw(data, view)
        if data is not None:
            drift.step(data.flow)
            drift.draw(grid, view, WHITE)
        yield grid
