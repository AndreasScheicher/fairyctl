"""sky: the Moon tonight and the space station."""

import itertools
from datetime import UTC, datetime

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import daynight, earthview, satellites, sky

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


ISS = {"OBJECT_NAME": "ISS (ZARYA)", "EPOCH": "2026-12-03T00:00:00", "MEAN_MOTION": 15.5,
       "ECCENTRICITY": 0.0005, "INCLINATION": 51.6, "RA_OF_ASC_NODE": 0.0,
       "ARG_OF_PERICENTER": 0.0, "MEAN_ANOMALY": 0.0}  # fmt: skip
ORBITS = satellites.parse_orbits([ISS], "stations")
EPOCH = datetime(2026, 12, 3, tzinfo=UTC)


def test_iss_scene_draws_the_station_and_its_path():
    frames = list(itertools.islice(sky.iss(None, lambda: EPOCH, lambda: ORBITS), 2))
    assert sum(row.count(sky.TRACK) for row in frames[0][: daynight.MAP_ROWS]) > 10
    assert any(sky.STATION in row for row in frames[0])
    assert not any(sky.STATION in row for row in frames[1])  # it blinks
    waiting = next(sky.iss(None, lambda: EPOCH, lambda: None))
    assert waiting == daynight.draw(EPOCH, None, True)


def test_iss_near_home_lights_the_clock():
    below = earthview.place_of(satellites.position(ORBITS[0], EPOCH.timestamp()))
    near = next(sky.iss(below, lambda: EPOCH, lambda: ORBITS))
    clock = [p for row in near[daynight.MAP_ROWS + 1 :] for p in row if p != OFF]
    assert clock and set(clock) == {WHITE}


def test_distance():
    assert sky.distance((0, 0), (0, 90)) == pytest.approx(sky.EARTH_RADIUS * 3.14159 / 2, rel=1e-4)
