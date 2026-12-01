"""sky: the Moon tonight and the space station."""

import itertools
from datetime import UTC, datetime

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import daynight, sky
from fairyctl.web import FetchError

HOME = (52.0, 5.0)  # made up


def test_moon_position_at_a_known_full_moon():
    # Full moon on 24 November 2026: opposite the Sun in the sky.
    when = datetime(2026, 11, 24, 15, tzinfo=UTC)
    moon_dec, moon_lon = sky.moon_position(when)
    sun_dec, sun_lon = daynight.sun_position(when)
    assert abs(((moon_lon - sun_lon) % 360) - 180) < 8
    assert moon_dec * sun_dec < 0  # one north of the equator, the other south


def test_altitude_azimuth_overhead_and_on_the_horizon():
    assert sky.altitude_azimuth(HOME, HOME)[0] == pytest.approx(90)
    altitude, azimuth = sky.altitude_azimuth((0, 0), (0, 90))  # 90 degrees east
    assert altitude == pytest.approx(0, abs=1e-6) and azimuth == pytest.approx(90)


@pytest.mark.parametrize(("phase", "lit"), [(0.0, 0), (0.5, 1), (0.25, 0.5)])
def test_moon_disc_phases(phase, lit):
    disc = sky.moon_disc(phase)
    assert sum(disc.values()) / len(disc) == pytest.approx(lit, abs=0.12)


def test_moon_scene_shows_the_moon_and_the_horizon():
    frames = list(
        itertools.islice(sky.moon(HOME, lambda: datetime(2026, 11, 24, 23, tzinfo=UTC)), 3)
    )
    grid = frames[0]
    assert all(p == sky.GROUND or p == sky.SHADOW for p in grid[sky.HORIZON_ROW])
    assert sum(row.count(sky.LIT) for row in grid) > 50  # full and high
    assert any(sky.LIT in grid[y] for y in range(*sky.SKY_ROWS))


TRACK_DATA = [
    {
        "timestamp": 1000 + 600 * i,
        "latitude": 50 * ((i % 4) - 1.5) / 1.5,
        "longitude": -150 + 40 * i,
    }
    for i in range(10)
]


def test_track_follows_great_circles_between_positions():
    track = sky.parse_track(TRACK_DATA)
    assert track.at(1000) == pytest.approx(track.points[0])
    middle = track.at(1300)
    assert track.points[0][1] < middle[1] < track.points[1][1]
    assert track.at(999) is None and track.at(1000 + 600 * 9 + 1) is None


def test_track_rejects_unexpected_data():
    with pytest.raises(FetchError):
        sky.parse_track([{"latitude": 1}])


def test_iss_query_asks_for_an_orbit_of_times():
    times = sky.iss_query(1000.5)["timestamps"].split(",")
    assert len(times) == sky.ISS_POINTS and times[0] == "1000"


def test_iss_scene_draws_the_station_and_its_path():
    track = sky.parse_track(TRACK_DATA)
    when = datetime.fromtimestamp(1100, UTC)
    frames = list(itertools.islice(sky.iss(None, lambda: when, lambda: track), 2))
    assert any(sky.TRACK in row for row in frames[0])
    assert frames[0] != frames[1]  # it blinks
    waiting = next(sky.iss(None, lambda: when, lambda: None))
    assert not any(sky.TRACK in row for row in waiting)


def test_iss_near_home_lights_the_clock():
    track = sky.parse_track(TRACK_DATA)
    when = datetime.fromtimestamp(1000, UTC)
    near = next(sky.iss(track.points[0], lambda: when, lambda: track))
    clock = [p for row in near[daynight.MAP_ROWS + 1 :] for p in row if p != OFF]
    assert clock and set(clock) == {WHITE}


def test_distance():
    assert sky.distance((0, 0), (0, 90)) == pytest.approx(sky.EARTH_RADIUS * 3.14159 / 2, rel=1e-4)
