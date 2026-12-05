"""The world warming, 1880 to last year: each band of latitude coloured by how much
warmer or colder than 1951-1980 it was that year, from NASA's measurements
(warming_data.py). Land shows the colour, green as it was then, and the sea stays
blue, so the map stays readable; the bands are measured over land and sea together.

Below the map, the whole globe's warming as a bar growing from green to red, and
the year. The Arctic goes red first and furthest: it warms several times as fast
as the world as a whole.
"""

from __future__ import annotations

import bisect
import itertools
import random
from collections.abc import Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RGB, hue, ramp
from fairyctl.scenes import daynight, earthview, warming_data
from fairyctl.scenes.knobs import Settings

SIZE = curtain.CURTAIN_COLUMNS
MAP_ROWS = daynight.MAP_ROWS
BAR_ROW = MAP_ROWS
FPS = 8
STEPS_PER_YEAR = 2  # a year in a quarter of a second at the scene's own pace
HOLD_YEARS = 12  # the last year stays up this long before it starts again
YEARS = len(warming_data.ZONES)
LAST_YEAR = warming_data.FIRST_YEAR + YEARS - 1
NORMAL = 0.1  # °C either side of 1951-1980 shown green, the land as it was
BAR_LOW, BAR_STEP = -0.5, 0.1  # °C at the bar's first column, and per column
# (°C, hue): colder towards teal (blue is the sea's); warmer through yellow, orange
# and red to magenta, in small steps, so a tenth of a degree shows.
COLD = ((-NORMAL, 135), (-0.6, 175))
WARM = ((NORMAL, 105), (0.4, 60), (0.8, 30), (1.4, 0), (2.4, -30))


def anomaly_colour(celsius: float) -> RGB:
    """Green about as warm as 1951-1980, through yellow, orange and red to magenta
    warmer, and towards teal colder."""
    if abs(celsius) < NORMAL:
        return earthview.PLAIN_LAND
    anchors = COLD if celsius < 0 else WARM
    size = abs(celsius)
    for (low, low_hue), (high, high_hue) in zip(anchors, anchors[1:], strict=False):
        if size <= abs(high):
            return ramp(low_hue, high_hue, (size - abs(low)) / (abs(high) - abs(low)))
    return hue(anchors[-1][1])


def band_of(latitude: float) -> int:
    """Which of warming_data.BANDS (north to south) a latitude falls in."""
    souths = sorted(south for south, _ in warming_data.BANDS)
    return len(souths) - bisect.bisect_right(souths, latitude)


def values(year: float) -> tuple[tuple[float, ...], float]:
    """Each band's warming and the globe's at a year, between the yearly values."""
    k = min(max(int(year - warming_data.FIRST_YEAR), 0), YEARS - 1)
    share = min(max(year - warming_data.FIRST_YEAR - k, 0.0), 1.0)
    after = min(k + 1, YEARS - 1)
    zones = tuple(
        a + (b - a) * share
        for a, b in zip(warming_data.ZONES[k], warming_data.ZONES[after], strict=True)
    )
    world = warming_data.GLOBAL[k] + (warming_data.GLOBAL[after] - warming_data.GLOBAL[k]) * share
    return zones, world


def draw(year: float, view: earthview.View | None = None) -> curtain.Grid:
    """The Earth, the globe's bar and the year at `year` (fractions between years)."""
    view = view or earthview.flat()
    zones, world = values(year)
    grid = earthview.plain(view)
    for spot in view.spots:
        if spot.kind != ".":
            grid[spot.y][spot.x] = anomaly_colour(zones[band_of(spot.lat)])
    for x in range(SIZE):
        level = BAR_LOW + x * BAR_STEP
        if level <= world:
            grid[BAR_ROW][x] = anomaly_colour(level)
    earthview.caption(grid, str(min(int(year), LAST_YEAR)))
    return grid


KNOBS = earthview.VIEW_KNOBS


def frames(_: random.Random, knobs: Settings) -> Iterator[curtain.Grid]:
    """The years round and round, 1880 to the last, held a moment, while the globe
    spins on (Europe and Asia first, where most of the land is)."""
    turning = earthview.Turning(40.0)
    loop = (YEARS + HOLD_YEARS) * STEPS_PER_YEAR
    for step in itertools.count():
        year = warming_data.FIRST_YEAR + step % loop // STEPS_PER_YEAR  # whole years:
        yield draw(min(year, LAST_YEAR), turning.view(knobs))  # the land changes less often
