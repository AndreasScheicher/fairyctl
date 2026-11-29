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


def colours(grid, box):
    left, top, right, bottom = box
    return {grid[y][x] for y in range(top, bottom + 1) for x in range(left, right + 1)}


@pytest.mark.parametrize(
    ("cover", "expected"),
    [
        (0, None),
        (20, weather.SMALL_CLOUD),
        (60, weather.BIG_CLOUD),
        (90, weather.OVERCAST),
    ],
)
def test_cloud_size_follows_the_cloud_cover(cover, expected):
    assert weather.cloud_for(make(cloud_cover=cover, rain_chance=0, code=0)) is expected


def test_rain_always_has_a_cloud():
    assert weather.cloud_for(make(cloud_cover=0, rain_chance=10, code=0)) is weather.SMALL_CLOUD


@pytest.mark.parametrize("cloud", [weather.SMALL_CLOUD, weather.BIG_CLOUD, weather.OVERCAST])
def test_clouds_have_a_flat_bottom_and_fit_the_sky(cloud):
    assert cloud.rows[-1].strip(".") == "w" * len(cloud.rows[-1].strip("."))
    assert cloud.bottom < 19
    assert cloud.x + len(cloud.rows[0]) <= 20


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        w = make(rain_chance=chance, cloud_cover=60)
        grid = weather.frames(w)[0]
        return len(lit(grid, rain_area(weather.BIG_CLOUD)))

    assert drops(0) == 0
    assert drops(0) < drops(30) < drops(70) < drops(100)


def rain_area(cloud):
    return (0, cloud.bottom + 1, weather.RAIN_RIGHT, weather.SKY_BOTTOM)


@pytest.mark.parametrize("step", [0, 1])
@pytest.mark.parametrize("cover", [20, 60, 90])
def test_rain_falls_only_under_the_cloud_and_left_of_the_arrow(step, cover):
    w = make(rain_chance=100, cloud_cover=cover, wind_speed=0)
    cloud = weather.cloud_for(w)
    under = cloud.underside(cloud.x + step)
    grid = weather.frames(w)[step]
    for y in range(cloud.bottom + 1, weather.SKY_BOTTOM + 1):
        for x in range(20):
            if grid[y][x] == render.BLUE:
                assert x in under and x <= weather.RAIN_RIGHT, (x, y)


def test_snow_is_white_and_rain_is_blue():
    below = rain_area(weather.OVERCAST)
    rain = weather.frames(make(code=63, cloud_cover=90))[0]
    snow = weather.frames(make(code=73, cloud_cover=90))[0]
    assert colours(rain, below) == {render.OFF, render.BLUE}
    assert colours(snow, below) == {render.OFF, render.WHITE}


def test_lightning_flashes_in_one_frame():
    below = rain_area(weather.OVERCAST)
    first, second = weather.frames(make(code=95, cloud_cover=90))
    assert render.YELLOW in colours(first, below)
    assert render.YELLOW not in colours(second, below)


def test_sun_or_moon_shows_unless_a_big_cloud_hides_it():
    def sky(**changes):
        grid = weather.frames(make(rain_chance=0, code=0, **changes))[0]
        return colours(grid, (0, weather.SKY_TOP, 19, weather.ARROW_BOX[1] - 1))

    assert render.YELLOW in sky(cloud_cover=0, is_day=True)
    assert render.YELLOW in sky(cloud_cover=20, is_day=True)
    assert render.YELLOW in sky(cloud_cover=0, is_day=False)
    assert render.YELLOW not in sky(cloud_cover=60, is_day=True)
    assert render.YELLOW not in sky(cloud_cover=95, is_day=True)


@pytest.mark.parametrize(
    "changes",
    [
        {"cloud_cover": 90, "rain_chance": 100},
        {"cloud_cover": 0, "rain_chance": 0, "code": 0},  # big sun
        {"cloud_cover": 0, "rain_chance": 0, "code": 0, "is_day": False},  # moon and stars
        {"code": 45},  # fog
    ],
)
def test_wind_arrow_has_its_box_to_itself(changes):
    w = make(wind_speed=12.0, **changes)
    for grid in weather.frames(w):
        assert colours(grid, weather.ARROW_BOX) == {render.OFF, weather.wind_colour(w.beaufort)}


def test_everything_in_the_sky_moves_between_frames():
    first, second = weather.frames(make())
    for box in (weather.ARROW_BOX, (0, weather.SKY_TOP, 19, weather.SKY_BOTTOM)):
        assert lit(first, box) != lit(second, box), box


NUMBERS = (0, weather.SKY_BOTTOM + 1, 19, 19)


def test_numbers_are_at_the_bottom_and_stay_put():
    first, second = weather.frames(make(temperature=7.6, feels_like=3.2))
    assert first[weather.SKY_BOTTOM + 1 :] == second[weather.SKY_BOTTOM + 1 :]
    assert lit(first, (0, weather.SKY_BOTTOM + 1, 19, weather.SKY_BOTTOM + 1)) == set()
    assert weather.temperature_colour(7.6) in colours(first, (0, 13, 9, 19))
    assert weather.temperature_colour(3.2) in colours(first, (11, 13, 19, 19))


def feels_rows(grid, colour):
    return {y for y in range(13, 20) for x in range(11, 20) if grid[y][x] == colour}


def test_feels_like_is_as_big_as_the_temperature_when_it_fits():
    grid = weather.frames(make(temperature=12.0, feels_like=9.0))[0]
    assert feels_rows(grid, weather.temperature_colour(9.0)) == set(range(13, 20))


def test_feels_like_shrinks_before_it_is_left_out():
    grid = weather.frames(make(temperature=-12.4, feels_like=-6.0))[0]
    assert feels_rows(grid, weather.temperature_colour(-6.0)) == set(range(15, 20))


def test_feels_like_is_left_out_when_both_numbers_do_not_fit():
    grid = weather.frames(make(temperature=-12.4, feels_like=-19.6))[0]
    temperature_width = render.BIG.width("-12")
    assert lit(grid, (temperature_width, 13, 19, 19)) == set()  # nothing right of "-12"
    assert weather.temperature_colour(-12.4) in colours(grid, NUMBERS)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"temperature": -12.4, "feels_like": -19.6, "wind_speed": 40.0, "rain_chance": 100},
        {"temperature": 35.0, "feels_like": 41.0, "wind_speed": 0.0, "cloud_cover": 0},
        {"code": 45},
        {"code": 0, "is_day": False, "cloud_cover": 0, "rain_chance": 0},
        {"code": 95, "cloud_cover": 100},
    ],
)
def test_frames_are_20_by_20(changes):
    for grid in weather.frames(make(**changes)):
        assert len(grid) == 20
        assert all(len(row) == 20 for row in grid)
