"""quakes: the last month's earthquakes, replayed."""

import itertools
from datetime import UTC, datetime, timedelta

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import daynight, earthview, quakes
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError

NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
DAY = 86400


def feature(days_ago, lat, lon, magnitude, depth):
    when = (NOW - timedelta(days=days_ago)).timestamp() * 1000
    return {
        "properties": {"mag": magnitude, "time": when},
        "geometry": {"coordinates": [lon, lat, depth]},
    }


# Made-up quakes: an old shallow one, a deep one, a great one, and one with no magnitude.
FEED = {
    "features": [
        feature(2, -20.0, -175.0, 6.5, 550.0),
        feature(20, 38.0, 142.0, 5.0, 30.0),
        feature(10, -33.0, -72.0, 7.4, 120.0),
        feature(5, 0.0, 0.0, None, 10.0),
    ]
}


def test_parse_sorts_oldest_first_and_skips_those_without_magnitude():
    parsed = quakes.parse_quakes(FEED)
    assert [q.magnitude for q in parsed] == [5.0, 7.4, 6.5]
    assert parsed[0].lat == 38.0 and parsed[0].lon == 142.0 and parsed[0].depth == 30.0
    with pytest.raises(FetchError):
        quakes.parse_quakes({"features": [{"properties": {}}]})


@pytest.mark.parametrize(
    ("depth", "colour"), [(10, quakes.SHALLOW), (150, quakes.MIDDLE), (600, quakes.DEEP)]
)
def test_depth_colours(depth, colour):
    assert quakes.depth_colour(depth) == colour


def test_a_quake_flashes_white_then_keeps_its_depth_colour():
    quake = quakes.Quake(NOW.timestamp(), 38.0, 142.0, 5.0, 30.0)
    x, y = daynight.pixel_of((quake.lat, quake.lon))
    start, end = quake.time - 10 * DAY, quake.time + DAY
    assert quakes.draw((quake,), start, quake.time, end)[y][x] == WHITE
    assert quakes.draw((quake,), start, quake.time + DAY / 2, end)[y][x] == quakes.SHALLOW
    assert quakes.draw((quake,), start, quake.time - 1, end)[y][x] != quakes.SHALLOW  # not yet


def test_a_great_quake_sends_out_rings():
    quake = quakes.Quake(NOW.timestamp(), 0.0, 9.0, 7.5, 10.0)
    x, y = daynight.pixel_of((quake.lat, quake.lon))
    frame = quakes.LAPSE.total_seconds()
    rings = [quakes.draw((quake,), 0, quake.time + age * frame, quake.time + DAY) for age in (1, 3)]
    assert rings[0][y - 1][x] == WHITE and rings[0][y - 2][x] != WHITE
    assert rings[1][y - 3][x] == WHITE


def test_the_month_is_replayed_with_the_date_and_a_bar():
    parsed = quakes.parse_quakes(FEED)
    flat = Settings(flat=1)
    grids = list(itertools.islice(quakes.quakes(None, lambda: NOW, lambda: parsed, flat), 310))
    assert grids[0][quakes.BAR_ROW] == [OFF] * 20
    assert grids[300][quakes.BAR_ROW] == [quakes.PASSED] * 20
    assert grids[0][-3] != grids[200][-3]  # the date moved on
    deep = daynight.pixel_of((-20.0, -175.0))
    assert grids[300][deep[1]][deep[0]] == quakes.DEEP


def test_waits_on_the_dark_map():
    grid = next(quakes.quakes(None, lambda: NOW, lambda: None, Settings(flat=1)))
    dark = earthview.dark(earthview.flat(), quakes.LAND)
    assert grid[: quakes.MAP_ROWS] == dark[: quakes.MAP_ROWS]
