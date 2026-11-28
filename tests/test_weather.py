"""Weather parsing and drawing, with made-up Open-Meteo data."""

import pytest

from fairyctl import render
from fairyctl.scenes import weather
from fairyctl.web import FetchError

SAMPLE = {
    "current": {
        "time": "2026-01-15T08:00",
        "temperature_2m": 7.6,
        "apparent_temperature": 3.2,
        "wind_speed_10m": 9.1,
        "weather_code": 61,
        "is_day": 1,
    },
    "hourly": {
        "time": ["2026-01-15T08:00", "2026-01-15T09:00"],
        "precipitation_probability": [40, 75],
    },
}


def test_parse():
    assert weather.parse(SAMPLE) == weather.Weather(
        temperature=7.6, feels_like=3.2, wind_speed=9.1, rain_chance=75, code=61, is_day=True
    )


def test_parse_ignores_missing_rain_values():
    data = {**SAMPLE, "hourly": {"precipitation_probability": [None, None]}}
    assert weather.parse(data).rain_chance == 0


def test_parse_rejects_unexpected_data():
    with pytest.raises(FetchError):
        weather.parse({"current": {}})


def test_query_asks_for_metres_per_second():
    params = weather.query(52.0, 4.0)
    assert params["wind_speed_unit"] == "ms"
    assert "apparent_temperature" in params["current"]


@pytest.mark.parametrize(
    ("speed", "beaufort"),
    [(0.0, 0), (0.3, 1), (1.5, 1), (3.4, 3), (5.9, 4), (13.8, 6), (13.9, 7), (40.0, 12)],
)
def test_beaufort(speed, beaufort):
    assert weather.Weather(0, 0, speed, 0, 0, True).beaufort == beaufort


def test_temperature_colour_runs_from_blue_to_red():
    assert weather.temperature_colour(-20) == render.hue(240)
    assert weather.temperature_colour(30) == render.hue(0)
    assert weather.temperature_colour(12.5) == render.hue(120)


@pytest.mark.parametrize(
    ("code", "is_day", "expected"),
    [
        (0, True, weather.SUN),
        (0, False, weather.MOON),
        (2, True, weather.PARTLY),
        (3, True, weather.CLOUD),
        (45, True, weather.FOG),
        (53, True, weather.DRIZZLE),
        (63, True, weather.RAIN),
        (81, True, weather.RAIN),
        (73, True, weather.SNOW),
        (95, True, weather.THUNDER),
        (999, True, weather.CLOUD),
    ],
)
def test_icon_for_code(code, is_day, expected):
    assert weather.icon(code, is_day, 0) == expected[0]
    assert weather.icon(code, is_day, 1) == expected[1]


@pytest.mark.parametrize(
    "pictures",
    [weather.SUN, weather.MOON, weather.CLOUD, weather.PARTLY, weather.RAIN]
    + [weather.DRIZZLE, weather.SNOW, weather.THUNDER, weather.FOG],
)
def test_icons_are_9_by_8_and_animate(pictures):
    for frame in pictures:
        assert len(frame) == 8
        assert all(len(row) == 9 for row in frame)
        assert set("".join(frame)) <= {".", *weather.ICON_PALETTE}
    assert pictures[0] != pictures[1]


def test_frames_differ_only_in_the_icon():
    first, second = weather.frames(weather.parse(SAMPLE))
    for y in range(20):
        for x in range(20):
            if x >= 9 or y >= 8:
                assert first[y][x] == second[y][x], (x, y)
    assert first != second


@pytest.mark.parametrize(
    "values",
    [
        (7.6, 3.2, 9.1, 75),
        (-12.4, -19.6, 30.0, 100),  # long numbers on every row
        (35.0, 41.0, 0.0, 0),
    ],
)
def test_frames_fit_on_the_curtain(values):
    temperature, feels, wind, rain = values
    first, second = weather.frames(weather.Weather(temperature, feels, wind, rain, 61, True))
    assert len(first) == 20
    assert all(len(row) == 20 for row in first + second)


def test_long_rows_drop_their_small_icons():
    stormy = weather.Weather(-12, -19.6, 30.0, 100, 3, True)
    row = weather.frames(stormy)[0][9:14]
    lit_columns = {x for line in row for x, rgb in enumerate(line) if rgb != render.OFF}
    assert 0 in lit_columns and 19 in lit_columns  # still fills the width, without overlapping
