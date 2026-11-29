"""Weather parsing and drawing, with made-up Open-Meteo data."""

import pytest

from fairyctl import render
from fairyctl.render import as_shown
from fairyctl.scenes import weather
from fairyctl.web import FetchError

SAMPLE = {
    "current": {
        "time": "2026-01-15T08:00",
        "temperature_2m": 7.6,
        "apparent_temperature": 3.2,
        "wind_speed_10m": 9.1,
        "wind_direction_10m": 250,
        "cloud_cover": 64,
        "weather_code": 61,
        "is_day": 1,
    },
    "hourly": {
        "time": ["2026-01-15T08:00", "2026-01-15T09:00"],
        "precipitation_probability": [40, 75],
    },
}


def make(**changes):
    values = {
        "temperature": 7.6,
        "feels_like": 3.2,
        "wind_speed": 9.1,
        "wind_direction": 250.0,
        "cloud_cover": 64,
        "rain_chance": 75,
        "code": 61,
        "is_day": True,
    }
    return weather.Weather(**{**values, **changes})


def lit(grid, box=(0, 0, 19, 19)):
    left, top, right, bottom = box
    return {
        (x, y)
        for y in range(top, bottom + 1)
        for x in range(left, right + 1)
        if grid[y][x] != render.OFF
    }


def test_parse():
    assert weather.parse(SAMPLE) == make()


def test_parse_ignores_missing_rain_values():
    data = {**SAMPLE, "hourly": {"precipitation_probability": [None, None]}}
    assert weather.parse(data).rain_chance == 0


def test_parse_rejects_unexpected_data():
    with pytest.raises(FetchError):
        weather.parse({"current": {}})


def test_query_asks_for_everything_drawn():
    params = weather.query(52.0, 4.0)
    assert params["wind_speed_unit"] == "ms"
    for name in ("apparent_temperature", "wind_direction_10m", "cloud_cover"):
        assert name in params["current"]


@pytest.mark.parametrize(
    ("speed", "beaufort"),
    [(0.0, 0), (0.3, 1), (1.5, 1), (3.4, 3), (5.9, 4), (13.8, 6), (13.9, 7), (40.0, 12)],
)
def test_beaufort(speed, beaufort):
    assert make(wind_speed=speed).beaufort == beaufort


def test_every_degree_has_its_own_tone():
    shown = [as_shown(weather.temperature_colour(t)) for t in range(-10, 36)]
    assert len(set(shown)) == len(shown)


def test_temperature_colour_is_clamped_and_rounded():
    assert weather.temperature_colour(-30) == weather.temperature_colour(-10)
    assert weather.temperature_colour(45) == weather.temperature_colour(35)
    assert weather.temperature_colour(7.4) == weather.temperature_colour(7)


def test_every_beaufort_force_has_its_own_colour():
    assert len({weather.wind_colour(b) for b in range(13)}) == 13


@pytest.mark.parametrize(
    ("direction_from", "points"),
    [
        (0, (0, 1)),  # from the north: blows south, down the curtain
        (90, (-1, 0)),  # from the east: blows west
        (225, (1, -1)),  # from the south-west: blows north-east
        (350, (0, 1)),
    ],
)
def test_arrow_points_where_the_wind_blows(direction_from, points):
    pixels = weather.arrow(direction_from, 6)
    length = weather.ARROW_LENGTHS[6]
    tail, tip = pixels[0], pixels[length - 1]
    dx, dy = points
    assert (tip[0] - tail[0], tip[1] - tail[1]) == (dx * (length - 1), dy * (length - 1))


def test_arrow_gets_longer_with_more_wind():
    lengths = [len(weather.arrow(270, b)) for b in range(13)]
    assert lengths[0] == 1  # calm: a dot
    assert lengths == sorted(lengths)
    assert lengths[12] > lengths[1]


@pytest.mark.parametrize("direction", range(0, 360, 45))
@pytest.mark.parametrize("beaufort", [1, 4, 9, 12])
def test_whole_arrow_head_stays_in_its_corner(direction, beaufort):
    """Neither frame may push the arrow's head out of the 9x7 corner."""
    left, top, right, bottom = weather.ARROW_BOX
    pixels = weather.arrow(direction, beaufort)
    assert all(left <= x <= right and top <= y <= bottom for x, y in pixels)
    w = make(wind_direction=direction, wind_speed=weather.BEAUFORT_LIMITS[beaufort - 1])
    head = pixels[-4:]
    for grid in weather.frames(w):
        drawn = lit(grid, weather.ARROW_BOX)
        assert len(drawn) >= len(pixels) - 1
        dx, dy = weather.DIRECTIONS[weather.blows_to(direction)]
        nudged_head = {(x + dx, y + dy) for x, y in head}
        assert set(head) <= drawn or nudged_head <= drawn


def test_clouds_follow_the_cloud_cover():
    counts = [len(weather.clouds_for(cover)) for cover in (0, 20, 50, 80, 100)]
    assert counts == sorted(counts)
    assert counts[0] == 0
    assert counts[-1] >= 3


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        grid = weather.frames(make(rain_chance=chance))[0]
        return len(lit(grid, (0, weather.PRECIPITATION_TOP, 19, 19)))

    assert drops(0) == 0
    assert drops(0) < drops(30) < drops(70) < drops(100)


def test_snow_is_white_and_rain_is_blue():
    rain = weather.frames(make(code=63))[0][weather.PRECIPITATION_TOP :]
    snow = weather.frames(make(code=73))[0][weather.PRECIPITATION_TOP :]
    assert {c for row in rain for c in row} == {render.OFF, render.BLUE}
    assert {c for row in snow for c in row} == {render.OFF, render.WHITE}


def test_lightning_flashes_in_one_frame():
    first, second = weather.frames(make(code=95))
    assert render.YELLOW in {c for row in first[weather.PRECIPITATION_TOP :] for c in row}
    assert render.YELLOW not in {c for row in second[weather.PRECIPITATION_TOP :] for c in row}


def test_sun_by_day_moon_by_night_hidden_when_overcast():
    def sky_colours(**changes):
        grid = weather.frames(make(**changes))[0]
        return {grid[y][x] for y in range(8, 14) for x in range(0, 12)}

    assert render.YELLOW in sky_colours(cloud_cover=20, is_day=True)
    assert render.YELLOW in sky_colours(cloud_cover=20, is_day=False)
    assert render.YELLOW not in sky_colours(cloud_cover=95)


def test_everything_moves_between_frames():
    first, second = weather.frames(make())
    for box in ((0, 0, 8, 6), (0, 8, 11, 13), (0, 14, 19, 19)):  # wind, sky, rain
        assert lit(first, box) != lit(second, box), box


def test_numbers_stay_put_between_frames():
    first, second = weather.frames(make())
    for y in range(0, 13):
        for x in range(13, 20):
            assert first[y][x] == second[y][x], (x, y)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"temperature": -12.4, "feels_like": -19.6, "wind_speed": 40.0, "rain_chance": 100},
        {"temperature": 35.0, "feels_like": 41.0, "wind_speed": 0.0, "cloud_cover": 0},
        {"code": 45},
        {"code": 0, "is_day": False, "cloud_cover": 0},
    ],
)
def test_frames_are_20_by_20(changes):
    for grid in weather.frames(make(**changes)):
        assert len(grid) == 20
        assert all(len(row) == 20 for row in grid)
