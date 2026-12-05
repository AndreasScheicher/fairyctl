"""daynight: a world map lit by the real Sun. Times and places are made up."""

from datetime import UTC, datetime, timedelta, timezone
from itertools import islice

import pytest

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import daynight, live


@pytest.mark.parametrize(
    ("when", "lat", "lon"),
    [
        (datetime(2026, 6, 21, 8, 25, tzinfo=UTC), 23.44, None),  # June solstice
        (datetime(2026, 12, 21, 20, 50, tzinfo=UTC), -23.44, None),  # December solstice
        (datetime(2026, 3, 20, 12, tzinfo=UTC), 0.0, 1.9),  # equinox, noon in Greenwich
    ],
)
def test_sun_position_matches_known_events(when, lat, lon):
    sun_lat, sun_lon = daynight.sun_position(when)
    assert sun_lat == pytest.approx(lat, abs=0.1)
    if lon is not None:
        assert sun_lon == pytest.approx(lon, abs=0.5)  # the equation of time: -7.5 min


def test_sun_altitude():
    assert daynight.sun_altitude((10, 20), (10, 20)) == pytest.approx(90)
    assert daynight.sun_altitude((0, 90), (0, 0)) == pytest.approx(0, abs=1e-9)
    assert daynight.sun_altitude((0, 180), (0, 0)) == pytest.approx(-90)


def test_map_shows_day_twilight_and_night():
    grid = daynight.draw(datetime(2026, 3, 20, 12, tzinfo=UTC))
    colours = {pixel for row in grid[: daynight.MAP_ROWS] for pixel in row}
    assert {daynight.SUN, daynight.NIGHT_LAND, daynight.DAY["."]} <= colours
    twilight = colours - {daynight.SUN, daynight.NIGHT_LAND, OFF, *daynight.DAY.values()}
    assert len(twilight) >= 3  # shades from gold through red to violet
    # At noon in Greenwich the far side of the world, at 180 degrees, is in the dark.
    assert grid[7][0] in (OFF, daynight.NIGHT_LAND)
    assert grid[7][10] in daynight.DAY.values() or grid[7][10] == daynight.SUN


def test_land_shades_from_desert_to_forest():
    assert daynight.commonest(["2", "4", "."]) == "3"  # land wins, its greenness averaged
    assert daynight.commonest([".", ".", "9"]) == "."
    assert daynight.commonest(["t", "t", "5"]) == "t"
    hues = [curtain.pixel_byte(*daynight.DAY[str(g)]) for g in range(10)]
    assert hues == sorted(set(hues))  # ten distinct steps from sand to forest


def test_twilight_shades_from_gold_to_violet():
    low, high = daynight.TWILIGHT
    assert daynight.lit("5", high - 0.01) == render.hue(daynight.DUSK[0])
    assert daynight.lit("5", low + 0.01) == render.ramp(*daynight.DUSK, 1)
    assert daynight.lit(".", low - 1) == OFF


def test_pixel_of():
    assert daynight.pixel_of((daynight.NORTH - 0.1, -180)) == (0, 0)
    assert daynight.pixel_of((daynight.SOUTH + 0.1, 179.9)) == (19, daynight.MAP_ROWS - 1)
    assert daynight.pixel_of((-80, 0)) is None  # off the bottom of the map


def test_clock_shows_local_time_coloured_by_daylight_at_home():
    plus_two = timezone(timedelta(hours=2))
    when = datetime(2026, 3, 20, 14, 5, tzinfo=plus_two)  # 12:05 UTC
    canvas = render.Canvas()
    canvas.text(1, daynight.MAP_ROWS + 1, "14:05", daynight.CLOCK_DAY)
    expected = canvas.grid()[daynight.MAP_ROWS :]
    assert daynight.draw(when, home=(0, 0))[daynight.MAP_ROWS :] == expected
    night = daynight.draw(when, home=(0, 180))[daynight.MAP_ROWS :]
    assert daynight.CLOCK_NIGHT in {pixel for row in night for pixel in row}


def test_home_blinks():
    when = datetime(2026, 3, 20, 12, tzinfo=UTC)
    home = (-30.0, -100.0)  # made up, in the Pacific
    x, y = daynight.pixel_of(home)
    on, off = islice(daynight.frames(lambda: when, home), 2)
    assert on[y][x] == WHITE
    assert off[y][x] != WHITE


def test_timelapse_moves_on_each_read():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    clock = daynight.timelapse(start, timedelta(minutes=6))
    assert [clock(), clock()] == [start, start + timedelta(minutes=6)]


def test_daylapse_moves_the_night():
    frames = list(islice(live.frames("daylapse"), 30))
    assert frames[0][: daynight.MAP_ROWS] != frames[-1][: daynight.MAP_ROWS]
