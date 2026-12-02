"""daylight: the Sun's arc today and the day lengths through the year."""

import itertools
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from fairyctl.render import WHITE
from fairyctl.scenes import daylight

HOME = (52.0, 5.0)  # made up
ZONE = timezone(timedelta(hours=1))


def test_equator_has_twelve_hours_all_year():
    for day in (date(2026, 3, 20), date(2026, 6, 21), date(2026, 12, 21)):
        assert daylight.day_length((0.0, 0.0), day, UTC) == pytest.approx(12.1, abs=0.1)


def test_days_are_longest_at_midsummer_and_shortest_at_midwinter():
    summer = daylight.day_length(HOME, date(2026, 6, 21), ZONE)
    winter = daylight.day_length(HOME, date(2026, 12, 21), ZONE)
    assert summer == pytest.approx(16.7, abs=0.2) and winter == pytest.approx(7.7, abs=0.2)


def test_polar_night_and_midnight_sun():
    assert daylight.day_length((78.0, 15.0), date(2026, 12, 21), UTC) == 0
    assert daylight.day_length((78.0, 15.0), date(2026, 6, 21), UTC) == pytest.approx(24)


def test_days_grow_again_after_the_winter_solstice():
    before = daylight.day_length(HOME, date(2026, 12, 10), ZONE)
    solstice = daylight.day_length(HOME, date(2026, 12, 21), ZONE)
    after = daylight.day_length(HOME, date(2027, 1, 1), ZONE)
    assert before > solstice < after


def test_scene_shows_the_sun_at_noon_and_switches_to_the_hours():
    noon = datetime(2026, 12, 2, 12, 30, tzinfo=ZONE)
    frames = list(itertools.islice(daylight.daylight(HOME, lambda: noon), daylight.SWITCH + 1))
    assert any(WHITE in row for row in frames[0][: daylight.ARC_HORIZON + 1])  # the Sun
    assert frames[0] != frames[-1]
    night = next(daylight.daylight(HOME, lambda: noon.replace(hour=1)))
    assert not any(WHITE in row for row in night[: daylight.ARC_HORIZON])


def test_scene_without_home_uses_greenwich():
    noon = datetime(2026, 12, 2, 12, tzinfo=UTC)
    assert next(daylight.daylight(None, lambda: noon)) == next(
        daylight.daylight(daylight.GREENWICH, lambda: noon)
    )
