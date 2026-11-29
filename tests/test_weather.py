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
        "cloud_cover": 64,
        "weather_code": 61,
        "is_day": 1,
    },
    "hourly": {
        "time": ["2026-01-15T08:00", "2026-01-15T09:00"],
        "precipitation_probability": [40, 75],
    },
}

SKY = (0, weather.SKY_TOP, 19, weather.SKY_BOTTOM)
NUMBERS = (0, weather.SKY_BOTTOM + 1, 19, 19)


def make(**changes):
    values = {
        "temperature": 7.6,
        "feels_like": 3.2,
        "wind_speed": 9.1,
        "cloud_cover": 64,
        "rain_chance": 75,
        "code": 61,
        "is_day": True,
    }
    return weather.Weather(**{**values, **changes})


def bft(force):
    """A wind speed in m/s with exactly this Beaufort force."""
    return 0.0 if force == 0 else weather.BEAUFORT_LIMITS[force - 1]


def lit(grid, box):
    left, top, right, bottom = box
    return {
        (x, y)
        for y in range(top, bottom + 1)
        for x in range(left, right + 1)
        if grid[y][x] != render.OFF
    }


def pixels_of(grid, colour, box=SKY):
    left, top, right, bottom = box
    return {
        (x, y)
        for y in range(top, bottom + 1)
        for x in range(left, right + 1)
        if grid[y][x] == colour
    }


def colours(grid, box):
    left, top, right, bottom = box
    return {grid[y][x] for y in range(top, bottom + 1) for x in range(left, right + 1)}


# Data ---------------------------------------------------------------------------------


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
    for name in ("apparent_temperature", "wind_speed_10m", "cloud_cover"):
        assert name in params["current"]


@pytest.mark.parametrize(
    ("speed", "beaufort"),
    [(0.0, 0), (0.3, 1), (1.5, 1), (3.4, 3), (5.9, 4), (13.8, 6), (13.9, 7), (40.0, 12)],
)
def test_beaufort(speed, beaufort):
    assert make(wind_speed=speed).beaufort == beaufort


# Colours ------------------------------------------------------------------------------


def test_every_degree_has_its_own_tone():
    shown = [as_shown(weather.temperature_colour(t)) for t in range(-10, 36)]
    assert len(set(shown)) == len(shown)


def test_temperature_colour_is_clamped_and_rounded():
    assert weather.temperature_colour(-30) == weather.temperature_colour(-10)
    assert weather.temperature_colour(45) == weather.temperature_colour(35)
    assert weather.temperature_colour(7.4) == weather.temperature_colour(7)


# Wind -------------------------------------------------------------------------------


@pytest.mark.parametrize("table", [weather.DRIFT, weather.SLANT, weather.GUSTS])
def test_wind_effects_never_shrink_with_more_wind(table):
    assert len(table) == 13
    assert table == sorted(table)


def test_calm_means_nothing_drifts():
    w = make(wind_speed=bft(0), cloud_cover=90)
    first, second = weather.frames(w)
    assert pixels_of(first, render.WHITE) == pixels_of(second, render.WHITE)


@pytest.mark.parametrize("force", [1, 4, 8])
def test_the_cloud_drifts_further_in_more_wind(force):
    w = make(wind_speed=bft(force), cloud_cover=60, rain_chance=0, code=3)
    first, second = weather.frames(w)
    shift = weather.DRIFT[force]
    moved = {((x + shift) % 20, y) for x, y in pixels_of(first, render.WHITE)}
    assert moved == pixels_of(second, render.WHITE)


def test_calm_rain_falls_straight_down():
    w = make(wind_speed=bft(0), cloud_cover=90, rain_chance=100)
    first, second = (pixels_of(grid, render.BLUE) for grid in weather.frames(w))
    assert {x for x, _ in first} == {x for x, _ in second}  # nothing moves sideways
    for drops in (first, second):
        assert not any((x + 1, y + 1) in drops for x, y in drops)  # no slanted streaks


def test_windy_rain_slants():
    w = make(wind_speed=bft(8), cloud_cover=90, rain_chance=100)
    grid = weather.frames(w)[0]
    drops = pixels_of(grid, render.BLUE)
    assert any((x + 1, y + 1) in drops for x, y in drops)  # diagonal streaks
    assert not any((x, y + 1) in drops for x, y in drops)  # no vertical ones


@pytest.mark.parametrize("force", [0, 3, 8])
@pytest.mark.parametrize("cover", [20, 60, 90])
def test_rain_only_falls_under_the_cloud(force, cover):
    w = make(rain_chance=100, cloud_cover=cover, wind_speed=bft(force))
    cloud = weather.cloud_for(w)
    under = cloud.underside(cloud.x) & cloud.underside(cloud.x + weather.DRIFT[force])
    for grid in weather.frames(w):
        heads = {
            (x, y)
            for x, y in pixels_of(grid, render.BLUE)
            if (x, y + 1) not in pixels_of(grid, render.BLUE)
            and ((x + 1) % 20, y + 1) not in pixels_of(grid, render.BLUE)
        }
        assert all(x in under for x, _ in heads)
        assert all(y > cloud.bottom for _, y in pixels_of(grid, render.BLUE))


def test_same_drops_show_in_both_frames():
    """Under a small, drifting cloud the drops stay in their columns: no sideways jumps."""
    w = make(rain_chance=40, cloud_cover=20, wind_speed=bft(3))
    first, second = (pixels_of(grid, render.BLUE) for grid in weather.frames(w))
    assert first
    assert {x for x, _ in first} == {x for x, _ in second}


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        return len(
            pixels_of(weather.frames(make(rain_chance=chance, cloud_cover=60))[0], render.BLUE)
        )

    assert drops(0) == 0
    assert drops(0) < drops(30) < drops(70) < drops(100)


@pytest.mark.parametrize("force", [0, 2, 5, 9])
def test_gusts_show_wind_in_a_clear_sky(force):
    w = make(wind_speed=bft(force), cloud_cover=0, rain_chance=0, code=0)
    first, second = weather.frames(w)
    gusts = pixels_of(first, render.CYAN)
    assert len(gusts) == weather.GUSTS[force] * weather.GUST_LENGTH[force]
    assert all(x > weather.SUN_RIGHT for x, _ in gusts)  # beside the sun, not over it
    if force:
        assert gusts != pixels_of(second, render.CYAN)


def test_gusts_under_a_dry_cloud_but_not_in_the_rain():
    dry = weather.frames(make(wind_speed=bft(5), cloud_cover=60, rain_chance=0, code=3))[0]
    wet = weather.frames(make(wind_speed=bft(5), cloud_cover=60, rain_chance=80))[0]
    assert pixels_of(dry, render.CYAN)
    assert not pixels_of(wet, render.CYAN)
    assert all(y > weather.BIG_CLOUD.bottom for _, y in pixels_of(dry, render.CYAN))


# Sky ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cover", "expected"),
    [(0, None), (20, weather.SMALL_CLOUD), (60, weather.BIG_CLOUD), (90, weather.OVERCAST)],
)
def test_cloud_size_follows_the_cloud_cover(cover, expected):
    assert weather.cloud_for(make(cloud_cover=cover, rain_chance=0, code=0)) is expected


def test_rain_always_has_a_cloud():
    assert weather.cloud_for(make(cloud_cover=0, rain_chance=10, code=0)) is weather.SMALL_CLOUD


@pytest.mark.parametrize("cloud", [weather.SMALL_CLOUD, weather.BIG_CLOUD, weather.OVERCAST])
def test_clouds_have_a_flat_bottom_and_fit_the_sky(cloud):
    bottom = cloud.rows[-1].strip(".")
    assert bottom == "w" * len(bottom)
    assert cloud.bottom < weather.SKY_BOTTOM
    assert cloud.x + len(cloud.rows[0]) <= 20


def test_snow_is_white_and_rain_is_blue():
    below = (0, weather.OVERCAST.bottom + 1, 19, weather.SKY_BOTTOM)
    rain = weather.frames(make(code=63, cloud_cover=90))[0]
    snow = weather.frames(make(code=73, cloud_cover=90))[0]
    assert colours(rain, below) == {render.OFF, render.BLUE}
    assert colours(snow, below) == {render.OFF, render.WHITE}


def test_lightning_flashes_in_one_frame():
    first, second = weather.frames(make(code=95, cloud_cover=90))
    assert pixels_of(first, render.YELLOW)
    assert not pixels_of(second, render.YELLOW)


def test_sun_or_moon_shows_unless_a_big_cloud_hides_it():
    def sun(**changes):
        return pixels_of(weather.frames(make(rain_chance=0, code=0, **changes))[0], render.YELLOW)

    assert sun(cloud_cover=0, is_day=True)
    assert sun(cloud_cover=20, is_day=True)
    assert sun(cloud_cover=0, is_day=False)
    assert not sun(cloud_cover=60, is_day=True)
    assert not sun(cloud_cover=95, is_day=True)


def test_fog_drifts():
    first, second = weather.frames(make(code=45, wind_speed=bft(0)))
    assert lit(first, SKY) != lit(second, SKY)


# Numbers ------------------------------------------------------------------------------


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
