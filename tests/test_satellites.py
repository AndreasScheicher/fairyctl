"""satellites: orbits from their elements, round the globe."""

import itertools
import math
import random
from datetime import UTC, datetime

import pytest

from fairyctl.scenes import satellites
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError

EPOCH = "2026-12-03T00:00:00.000000"


def element(name, motion=15.5, inclination=51.6, anomaly=0.0, node=0.0):
    return {"OBJECT_NAME": name, "EPOCH": EPOCH, "MEAN_MOTION": motion, "ECCENTRICITY": 0.0005,
            "INCLINATION": inclination, "RA_OF_ASC_NODE": node, "ARG_OF_PERICENTER": 0.0,
            "MEAN_ANOMALY": anomaly}  # fmt: skip


def test_a_low_orbit_is_about_400_km_up_and_comes_round_in_93_minutes():
    (iss,) = satellites.parse_orbits([element("ISS (ZARYA)")], "stations")
    start = datetime.fromisoformat(EPOCH).replace(tzinfo=UTC).timestamp()
    height = (math.dist((0, 0, 0), satellites.position(iss, start)) - 1) * satellites.EARTH_RADIUS
    assert 350 < height < 450
    period = 86400 / 15.5
    a, b = satellites.position(iss, start), satellites.position(iss, start + period)
    turn = 2 * math.pi * period / 86164  # the Earth turned under it meanwhile
    assert math.atan2(b[1], b[0]) - math.atan2(a[1], a[0]) == pytest.approx(-turn, abs=0.02)


def test_the_orbit_never_goes_further_north_than_its_inclination():
    (o,) = satellites.parse_orbits([element("x", inclination=53.0)], "starlink")
    start = o.epoch
    lats = []
    for minute in range(0, 200, 5):
        x, y, z = satellites.position(o, start + minute * 60)
        lats.append(math.degrees(math.asin(z / math.dist((0, 0, 0), (x, y, z)))))
    assert 50 < max(lats) <= 53.2 and min(lats) < -50


def test_bad_elements_are_a_fetch_error():
    with pytest.raises(FetchError):
        satellites.parse_orbits([{"OBJECT_NAME": "x"}], "gps-ops")


def test_the_scene_shows_the_stations_and_far_shows_gps():
    orbits = satellites.parse_orbits(
        [element("ISS (ZARYA)")], "stations"
    ) + satellites.parse_orbits(
        [element(f"GPS {i}", motion=2.0057, inclination=55, anomaly=i * 60) for i in range(6)],
        "gps-ops",
    )
    clock = lambda: datetime(2026, 12, 3, tzinfo=UTC)  # noqa: E731
    near = next(satellites.satellites(None, clock, lambda: orbits, random.Random(1), Settings()))
    far = next(
        satellites.satellites(None, clock, lambda: orbits, random.Random(1), Settings(far=1))
    )
    gps = satellites.GPS
    assert not any(gps in row for row in near) and any(gps in row for row in far)
    frames = list(
        itertools.islice(
            satellites.satellites(None, clock, lambda: None, random.Random(1), Settings()), 2
        )
    )
    assert len(frames) == 2  # runs without orbits too


def test_only_satellites_behind_the_earth_from_the_sun_are_in_shadow():
    sun = (1.0, 0.0, 0.0)
    assert satellites.in_shadow((-1.1, 0.0, 0.0), sun)
    assert not satellites.in_shadow((1.1, 0.0, 0.0), sun)  # the day side
    assert not satellites.in_shadow((-1.1, 1.05, 0.0), sun)  # beside the shadow
    assert not satellites.in_shadow((0.0, 1.1, 0.0), sun)  # over the terminator
