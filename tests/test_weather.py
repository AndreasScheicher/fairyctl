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


# Movement ---------------------------------------------------------------------------


def shifted(pixels, dx=0, dy=0):
    return {((x + dx) % 20, y + dy) for x, y in pixels}


def test_five_frames():
    assert len(weather.frames(make())) == weather.FRAMES == 5


@pytest.mark.parametrize("table", [weather.SLANT, weather.GUSTS, weather.GUST_LENGTH])
def test_wind_effects_never_shrink_with_more_wind(table):
    assert len(table) == 13
    assert table == sorted(table)


def test_cloud_paths_go_from_still_through_sway_to_scrolling():
    amplitudes = [max(path) for path in weather.CLOUD_PATHS]
    assert amplitudes == sorted(amplitudes)
    assert weather.CLOUD_PATHS[0] == weather.STILL
    assert weather.CLOUD_PATHS[12] == weather.SCROLL


@pytest.mark.parametrize("path", sorted(set(weather.CLOUD_PATHS)))
def test_cloud_paths_loop_without_a_jump(path):
    """Each step, including from the last frame back to the first, is small."""
    steps = [(path[(i + 1) % 5] - path[i]) % 20 for i in range(5)]
    assert all(step in (0, 1, 19, 4) for step in steps), steps
    assert all(step == 4 for step in steps) or max(path) <= 2


@pytest.mark.parametrize("force", [0, 1, 3, 5, 9])
def test_the_cloud_follows_its_path(force):
    w = make(wind_speed=bft(force), cloud_cover=60, rain_chance=0, code=3)
    frames = weather.frames(w)
    path = weather.CLOUD_PATHS[force]
    clouds = [pixels_of(frame, render.WHITE) for frame in frames]
    for step in range(5):
        assert clouds[step] == shifted(clouds[0], path[step] - path[0])


def test_scrolling_sky_comes_back_round():
    w = make(wind_speed=bft(8), cloud_cover=90, rain_chance=0, code=3)
    first, *_, last = weather.frames(w)
    assert shifted(pixels_of(last, render.WHITE), 4) == pixels_of(first, render.WHITE)


def test_calm_snow_falls_one_row_per_frame_and_loops():
    """Rain moves the same way; snowflakes are single pixels, so they are easy to follow."""
    w = make(wind_speed=bft(0), cloud_cover=90, rain_chance=100, code=73)
    zone = range(weather.CLOUD_BOTTOM + 1, weather.SKY_BOTTOM + 1)
    flakes = [
        pixels_of(frame, render.WHITE, (0, zone[0], 19, zone[-1])) for frame in weather.frames(w)
    ]
    for step in range(5):
        fallen = {(x, zone[(zone.index(y) + 1) % len(zone)]) for x, y in flakes[step]}
        assert fallen == flakes[(step + 1) % 5]


@pytest.mark.parametrize("force", [0, 1, 3])
@pytest.mark.parametrize("cover", [20, 60, 90])
def test_rain_never_moves_back_and_forth(force, cover):
    """Under a still or swaying cloud, rain keeps its columns in every frame."""
    w = make(wind_speed=bft(force), cloud_cover=cover, rain_chance=100)
    columns = [{x for x, _ in pixels_of(frame, render.BLUE)} for frame in weather.frames(w)]
    assert columns[0]
    assert all(c == columns[0] for c in columns)


def test_rain_zone_is_as_tall_as_the_loop():
    assert weather.SKY_BOTTOM - weather.CLOUD_BOTTOM == weather.FRAMES


def test_windy_rain_slants():
    w = make(wind_speed=bft(8), cloud_cover=90, rain_chance=100)
    drops = pixels_of(weather.frames(w)[1], render.BLUE)
    assert any(((x + 1) % 20, y + 1) in drops for x, y in drops)  # diagonal streaks
    assert not any((x, y + 1) in drops for x, y in drops)  # no vertical ones


@pytest.mark.parametrize("force", [0, 3, 8])
@pytest.mark.parametrize("cover", [20, 60, 90])
def test_rain_only_falls_under_the_cloud(force, cover):
    w = make(rain_chance=100, cloud_cover=cover, wind_speed=bft(force))
    cloud = weather.cloud_for(w)
    for step, grid in enumerate(weather.frames(w)):
        x = cloud.x + weather.CLOUD_PATHS[force][step]
        under = {(x + c) % 20 for c in cloud.underside}
        drops = pixels_of(grid, render.BLUE)
        assert all(x in under for x, _ in drops)
        assert all(y > weather.CLOUD_BOTTOM for _, y in drops)


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        frame = weather.frames(make(rain_chance=chance, cloud_cover=60))[0]
        return len(pixels_of(frame, render.BLUE))

    assert drops(0) == 0
    assert drops(0) < drops(30) < drops(70) < drops(100)


@pytest.mark.parametrize("force", [0, 2, 5, 9])
def test_gusts_show_wind_in_a_clear_sky(force):
    w = make(wind_speed=bft(force), cloud_cover=0, rain_chance=0, code=0)
    frames = weather.frames(w)
    gusts = [pixels_of(frame, render.CYAN) for frame in frames]
    assert len(gusts[0]) == weather.GUSTS[force] * weather.GUST_LENGTH[force]
    assert all(x >= 10 for x, _ in gusts[0])  # beside the sun, not over it
    if force:
        assert len({frozenset(g) for g in gusts}) == 5  # they move every frame


def test_gusts_loop_without_a_jump():
    w = make(wind_speed=bft(9), cloud_cover=60, rain_chance=0, code=3)
    gusts = [pixels_of(frame, render.CYAN) for frame in weather.frames(w)]
    for step in range(5):
        assert shifted(gusts[step], 4) == gusts[(step + 1) % 5]


def test_gusts_under_a_dry_cloud_but_not_in_the_rain():
    dry = weather.frames(make(wind_speed=bft(5), cloud_cover=60, rain_chance=0, code=3))[0]
    wet = weather.frames(make(wind_speed=bft(5), cloud_cover=60, rain_chance=80))[0]
    assert pixels_of(dry, render.CYAN)
    assert not pixels_of(wet, render.CYAN)
    assert all(y > weather.CLOUD_BOTTOM for _, y in pixels_of(dry, render.CYAN))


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
    assert cloud.top + len(cloud.rows) - 1 == weather.CLOUD_BOTTOM  # all share a bottom
    assert cloud.x + len(cloud.rows[0]) <= 20


def test_snow_is_white_and_rain_is_blue():
    below = (0, weather.CLOUD_BOTTOM + 1, 19, weather.SKY_BOTTOM)
    rain = weather.frames(make(code=63, cloud_cover=90))[0]
    snow = weather.frames(make(code=73, cloud_cover=90))[0]
    assert colours(rain, below) == {render.OFF, render.BLUE}
    assert colours(snow, below) == {render.OFF, render.WHITE}


def test_lightning_flashes_in_one_frame():
    first, *others = weather.frames(make(code=95, cloud_cover=90))
    assert pixels_of(first, render.YELLOW)
    assert not any(pixels_of(frame, render.YELLOW) for frame in others)


def test_sun_or_moon_shows_unless_a_big_cloud_hides_it():
    def sun(**changes):
        return pixels_of(weather.frames(make(rain_chance=0, code=0, **changes))[0], render.YELLOW)

    assert sun(cloud_cover=0, is_day=True)
    assert sun(cloud_cover=20, is_day=True)
    assert sun(cloud_cover=0, is_day=False)
    assert not sun(cloud_cover=60, is_day=True)
    assert not sun(cloud_cover=95, is_day=True)


def test_fog_drifts_with_the_wind():
    calm = weather.frames(make(code=45, wind_speed=bft(0)))
    windy = weather.frames(make(code=45, wind_speed=bft(6)))
    assert lit(calm[0], SKY) == lit(calm[2], SKY)
    assert lit(windy[0], SKY) != lit(windy[1], SKY)


# Numbers ------------------------------------------------------------------------------


def test_numbers_are_at_the_bottom_and_stay_put():
    first, *others = weather.frames(make(temperature=7.6, feels_like=3.2))
    for other in others:
        assert first[weather.SKY_BOTTOM + 1 :] == other[weather.SKY_BOTTOM + 1 :]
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
