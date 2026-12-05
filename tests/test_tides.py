"""tides: sea levels nearest home, as a harbour."""

import itertools
import math
from datetime import UTC, datetime

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import tides
from fairyctl.web import FetchError

START = 1_800_000_000
# Made-up data: a tide of 2 m every 12 hours, and a missing value.
DATA = {
    "hourly": {
        "time": [START + 3600 * h for h in range(48)],
        "sea_level_height_msl": [
            None if h == 5 else round(math.cos(2 * math.pi * h / 12), 3) for h in range(48)
        ],
    }
}


def test_parse_skips_missing_levels():
    tide = tides.parse_tide(DATA)
    assert len(tide.times) == 47 and tide.range() == (-1.0, 1.0)


@pytest.mark.parametrize("data", [{}, {"hourly": {"time": [1], "sea_level_height_msl": []}}])
def test_parse_rejects_unexpected_data(data):
    with pytest.raises(FetchError):
        tides.parse_tide(data)


def test_parse_rejects_land():
    land = {"hourly": {"time": list(range(48)), "sea_level_height_msl": [None] * 48}}
    with pytest.raises(FetchError, match="no sea"):
        tides.parse_tide(land)


def test_level_between_hours_turns_smoothly():
    tide = tides.parse_tide(DATA)
    assert tide.at(START) == pytest.approx(1)
    assert tide.at(START + 1800) == pytest.approx((1 + math.cos(math.pi / 6)) / 2, abs=1e-3)
    assert tide.at(START - 1) is None


def test_query_asks_for_the_nearest_sea():
    query = tides.tide_query(1.234, 5.678)
    assert query["cell_selection"] == "sea" and query["latitude"] == "1.23"


def _surface(grid):
    column = tides.SIZE - 2
    return next(y for y in range(tides.HIGH_ROW - 2, tides.SIZE) if grid[y][column] != OFF)


def test_water_is_high_at_high_tide_and_low_at_low_tide():
    tide = tides.parse_tide(DATA)

    def frame(hours):
        when = datetime.fromtimestamp(START + 3600 * hours, UTC)
        return next(tides.tides(None, lambda: when, lambda: tide))

    assert _surface(frame(12)) < _surface(frame(18)) - 5


def test_waits_at_half_tide_without_data():
    when = datetime.fromtimestamp(START, UTC)
    frames = list(itertools.islice(tides.tides(None, lambda: when, lambda: None), 2))
    assert all(p == OFF for row in frames[0][: tides.CURVE_ROWS[1] + 1] for p in row)
    assert frames[0] != frames[1]  # the waves still run


def test_now_is_marked_white_on_the_curve():
    tide = tides.parse_tide(DATA)
    when = datetime.fromtimestamp(START + 3600 * 12, UTC)
    grid = next(tides.tides(None, lambda: when, lambda: tide))
    assert any(WHITE in row for row in grid[: tides.CURVE_ROWS[1] + 1])


def test_the_boat_shows_its_keel_only_when_lifted_out_of_the_water():
    keels = []
    for frame in range(40):
        grid = [[tides.OFF] * tides.SIZE for _ in range(tides.SIZE)]
        tides._harbour(grid, 14.0, frame)
        keels.append(sum(grid[y][x] == tides.BOAT_COLOURS["k"] for y in range(13, 17)
                         for x in range(tides.BOAT_LEFT, tides.SIZE)))  # fmt: skip
    hull = tides.BOAT[-2].count("r")
    assert min(keels) == hull  # just the hull, the keel under water
    assert max(keels) > hull  # lifted on a trough, the keel shows
