"""Weather parsing and drawing, with made-up Open-Meteo data."""

import pytest

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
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
        "temperature_2m": [7.6, 8.1],
    },
}
DRY = (0,) * 10

SKY = (0, weather.SKY_TOP, 19, weather.SKY_BOTTOM)
NUMBERS = (0, weather.SKY_BOTTOM + 1, 19, 19)


def make(**changes):
    values = {
        "temperature": 7.6,
        "feels_like": 3.2,
        "wind_speed": 9.1,
        "cloud_cover": 64,
        "code": 61,
        "is_day": True,
        "rain_hours": (40, 75),
        "temperature_hours": (7.6, 8.1),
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


def test_parse_counts_missing_rain_values_as_dry():
    data = {**SAMPLE, "hourly": {"precipitation_probability": [None, 30]}}
    assert weather.parse(data).rain_hours == (0, 30)


def test_parse_fills_missing_temperatures_with_the_hour_before():
    hourly = {"precipitation_probability": [], "temperature_2m": [None, 9.0, None]}
    assert weather.parse({**SAMPLE, "hourly": hourly}).temperature_hours == (7.6, 9.0, 9.0)


def test_parse_rejects_unexpected_data():
    with pytest.raises(FetchError):
        weather.parse({"current": {}})


def test_query_asks_for_everything_drawn():
    params = weather.query(52.0, 4.0)
    assert params["wind_speed_unit"] == "ms"
    for name in ("apparent_temperature", "wind_speed_10m", "cloud_cover"):
        assert name in params["current"]
    assert params["hourly"] == "precipitation_probability,temperature_2m"
    assert params["forecast_hours"] == 10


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


def test_eight_frames_the_most_the_light_plays():
    assert len(weather.frames(make())) == weather.FRAMES == curtain.ANIMATION_SLOTS


@pytest.mark.parametrize("table", [weather.GUSTS, weather.GUST_LENGTH])
def test_wind_effects_never_shrink_with_more_wind(table):
    assert len(table) == 13
    assert table == sorted(table)


def test_cloud_paths_go_from_still_through_sway_to_scrolling():
    amplitudes = [max(path) for path in weather.CLOUD_PATHS]
    assert len(amplitudes) == 13
    assert amplitudes == sorted(amplitudes)
    assert weather.CLOUD_PATHS[0] == weather.STILL
    assert weather.CLOUD_PATHS[5] == weather.SCROLL
    assert weather.CLOUD_PATHS[12] == weather.FAST_SCROLL


@pytest.mark.parametrize("path", sorted(set(weather.CLOUD_PATHS)))
def test_cloud_paths_loop_without_a_jump(path):
    """Each step, including from the last frame back to the first, is small or even."""
    steps = [(path[(i + 1) % 8] - path[i]) % 20 for i in range(8)]
    swaying = all(step in (0, 1, 19) for step in steps)
    scrolling = min(steps) >= 2 and max(steps) - min(steps) <= 1
    assert swaying or scrolling, steps


@pytest.mark.parametrize("force", [0, 1, 3, 5, 9])
def test_the_cloud_follows_its_path(force):
    w = make(wind_speed=bft(force), cloud_cover=60, rain_hours=DRY, code=3)
    path = weather.CLOUD_PATHS[force]
    clouds = [pixels_of(frame, render.WHITE) for frame in weather.frames(w)]
    for step in range(8):
        assert clouds[step] == shifted(clouds[0], path[step] - path[0])


@pytest.mark.parametrize(("force", "last_step"), [(6, 3), (10, 5)])
def test_scrolling_sky_comes_back_round(force, last_step):
    w = make(wind_speed=bft(force), cloud_cover=90, rain_hours=DRY, code=3)
    first, *_, last = weather.frames(w)
    assert shifted(pixels_of(last, render.WHITE), last_step) == pixels_of(first, render.WHITE)


# Rain timeline ------------------------------------------------------------------------

TIMELINE = (0, weather.RAIN_TOP, 19, weather.SKY_BOTTOM)


def one_hour(hour, chance, **changes):
    rain = [0] * 10
    rain[hour] = chance
    return make(rain_hours=tuple(rain), **changes)


def column_rows(grid, x, colour=render.BLUE):
    return {y for column, y in pixels_of(grid, colour, TIMELINE) if column == x}


def test_every_hour_has_its_own_column_with_now_on_the_left():
    for hour in range(10):
        frames = weather.frames(one_hour(hour, 100))
        columns = set().union(*({x for x, _ in pixels_of(f, render.BLUE)} for f in frames))
        assert columns == {hour * 2}


@pytest.mark.parametrize(
    ("chance", "length"), [(0, 0), (1, 1), (25, 1), (26, 2), (50, 2), (75, 3), (76, 4), (100, 4)]
)
def test_drops_are_longer_for_a_higher_chance(chance, length):
    assert weather.drop_length(chance) == length
    frames = weather.frames(one_hour(3, chance))
    assert max(len(column_rows(frame, 6)) for frame in frames) == length


@pytest.mark.parametrize(("code", "colour"), [(61, render.BLUE), (73, render.WHITE)])
def test_rain_and_snow_fall_one_row_per_frame_and_loop(code, colour):
    frames = weather.frames(one_hour(0, 100, code=code))
    for step in range(8):
        now = column_rows(frames[step], 0, colour)
        later = column_rows(frames[(step + 1) % 8], 0, colour)
        assert {y + 1 for y in now if y < weather.SKY_BOTTOM} <= later


def test_snow_falls_as_flakes():
    for frame in weather.frames(one_hour(0, 100, code=73)):
        rows = column_rows(frame, 0, render.WHITE)
        assert not any(y + 1 in rows for y in rows)  # flakes, not streaks


def test_drops_come_round_once_per_loop():
    assert weather.DROP_PERIOD == weather.FRAMES


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        frames = weather.frames(make(rain_hours=(chance,) * 10, cloud_cover=60))
        return sum(len(pixels_of(frame, render.BLUE)) for frame in frames)

    assert drops(0) == 0
    assert drops(0) < drops(20) < drops(40) < drops(70) < drops(100)


def test_snow_is_white_and_rain_is_blue():
    rain = weather.frames(make(code=63, cloud_cover=90))[0]
    snow = weather.frames(make(code=73, cloud_cover=90))[0]
    assert colours(rain, TIMELINE) == {render.OFF, render.BLUE}
    assert colours(snow, TIMELINE) == {render.OFF, render.WHITE}


@pytest.mark.parametrize(
    "changes",
    [
        {"cloud_cover": 0, "is_day": True},
        {"cloud_cover": 0, "is_day": False},
        {"cloud_cover": 20, "is_day": True},
        {"code": 45},
    ],
)
def test_rain_ahead_keeps_the_timeline_rows_for_the_rain(changes):
    w = make(**{"code": 0, "wind_speed": bft(6), **changes}, rain_hours=(0, 0, 0, 0, 0, 50))
    for frame in weather.frames(w):
        assert colours(frame, TIMELINE) <= {render.OFF, render.BLUE}


def test_a_dry_day_gives_the_sun_the_timeline_rows():
    w = make(cloud_cover=0, code=0, rain_hours=DRY)
    assert pixels_of(weather.frames(w)[0], render.YELLOW, TIMELINE)


# Gusts --------------------------------------------------------------------------------


@pytest.mark.parametrize("force", [0, 2, 5, 9])
def test_gusts_show_wind_in_a_clear_sky(force):
    w = make(wind_speed=bft(force), cloud_cover=0, rain_hours=DRY, code=0)
    gusts = [pixels_of(frame, render.CYAN) for frame in weather.frames(w)]
    assert len(gusts[0]) == weather.GUSTS[force] * weather.GUST_LENGTH[force]
    assert all(x >= 10 for x, _ in gusts[0])  # beside the sun, not over it
    if force:
        assert all(gusts[step] != gusts[step + 1] for step in range(7))  # always moving


def test_strong_gusts_loop_twice_without_a_jump():
    w = make(wind_speed=bft(9), cloud_cover=60, rain_hours=DRY, code=3)
    gusts = [pixels_of(frame, render.CYAN) for frame in weather.frames(w)]
    for step in range(8):
        assert shifted(gusts[step], 5) == gusts[(step + 1) % 8]


def test_gusts_under_a_dry_cloud_but_not_over_the_rain():
    dry = weather.frames(make(wind_speed=bft(5), cloud_cover=60, rain_hours=DRY, code=3))[0]
    wet = weather.frames(make(wind_speed=bft(5), cloud_cover=60))[0]
    assert pixels_of(dry, render.CYAN)
    assert not pixels_of(wet, render.CYAN)
    assert all(y > weather.CLOUD_BOTTOM for _, y in pixels_of(dry, render.CYAN))


def test_gusts_stay_above_rain_that_is_still_to_come():
    w = make(wind_speed=bft(5), cloud_cover=0, code=0, rain_hours=(0, 0, 0, 80))
    gusts = pixels_of(weather.frames(w)[0], render.CYAN)
    assert gusts
    assert all(y <= weather.CLOUD_BOTTOM for _, y in gusts)


# Sky ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cover", "expected"),
    [(0, None), (20, weather.SMALL_CLOUD), (60, weather.BIG_CLOUD), (90, weather.OVERCAST)],
)
def test_cloud_size_follows_the_cloud_cover(cover, expected):
    assert weather.cloud_for(make(cloud_cover=cover, code=0)) is expected


def test_rain_now_always_has_a_cloud():
    assert weather.cloud_for(make(cloud_cover=0, code=61)) is weather.SMALL_CLOUD


def test_rain_later_does_not_add_a_cloud_now():
    assert weather.cloud_for(make(cloud_cover=0, code=0, rain_hours=(0, 0, 90))) is None


@pytest.mark.parametrize("cloud", [weather.SMALL_CLOUD, weather.BIG_CLOUD, weather.OVERCAST])
def test_clouds_have_a_flat_bottom_and_fit_the_sky(cloud):
    bottom = cloud.rows[-1].strip(".")
    assert bottom == "w" * len(bottom)
    assert cloud.top + len(cloud.rows) - 1 == weather.CLOUD_BOTTOM  # all share a bottom
    assert cloud.x + len(cloud.rows[0]) <= 20


def test_lightning_flashes_in_one_frame():
    first, *others = weather.frames(make(code=95, cloud_cover=90))
    assert pixels_of(first, render.YELLOW)
    assert not any(pixels_of(frame, render.YELLOW) for frame in others)


def test_sun_or_moon_shows_unless_a_big_cloud_hides_it():
    def sun(**changes):
        frame = weather.frames(make(rain_hours=DRY, code=0, **changes))[0]
        return pixels_of(frame, render.YELLOW)

    assert sun(cloud_cover=0, is_day=True)
    assert sun(cloud_cover=20, is_day=True)
    assert sun(cloud_cover=0, is_day=False)
    assert not sun(cloud_cover=60, is_day=True)
    assert not sun(cloud_cover=95, is_day=True)


def test_fog_drifts_with_the_wind():
    calm = weather.frames(make(code=45, wind_speed=bft(0), rain_hours=DRY))
    windy = weather.frames(make(code=45, wind_speed=bft(6), rain_hours=DRY))
    assert lit(calm[0], SKY) == lit(calm[1], SKY)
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


# Flag ---------------------------------------------------------------------------------

CORNER = (14, 0, 19, 3)  # the flag and its dark edge


@pytest.mark.parametrize("cover", [0, 20, 60, 90])
def test_the_flag_sits_in_the_top_right_corner_with_a_dark_edge(cover):
    w = make(cloud_cover=cover, code=3, wind_speed=bft(6))
    for frame in weather.frames(w, flag="nl"):
        assert [frame[y][15:] for y in range(3)] == [
            [render.RED] * 5,
            [render.WHITE] * 5,
            [render.BLUE] * 5,
        ]
        assert lit(frame, CORNER) == lit(frame, (15, 0, 19, 2))


def test_without_a_flag_the_sky_fills_the_corner():
    w = make(cloud_cover=90, code=3)
    assert lit(weather.frames(w)[0], CORNER) - lit(weather.frames(w, flag="at")[0], CORNER)


def test_unknown_flags_are_refused():
    with pytest.raises(ValueError, match="no flag"):
        weather.frames(make(), flag="xx")


# Temperature curve -------------------------------------------------------------------

CURVE = (0, weather.NUMBERS_TOP, 19, weather.NUMBERS_BOTTOM)
WARMING = (8.0, 9.0, 10.0, 11.0, 12.0, 12.0, 11.0, 10.0, 9.0, 8.0)


def curve_heights(grid):
    """The row of the curve in each hour's two columns, or None where it is missing."""
    rows = []
    for hour in range(10):
        found = {y for x, y in lit(grid, CURVE) if x // 2 == hour}
        rows.append(found.pop() if len(found) == 1 else None)
    return rows


def test_the_curve_takes_turns_with_the_numbers():
    frames = weather.frames(make(temperature_hours=WARMING), curve=True)
    numbers = weather.frames(make(temperature_hours=WARMING))[0]
    for frame in frames[:4]:
        assert frame[13:] == numbers[13:]
    for frame in frames[4:]:
        assert frame[13:] != numbers[13:]
        assert None not in curve_heights(frame)


def test_the_curve_goes_up_one_row_per_degree_when_it_fits():
    grid = weather.frames(make(temperature_hours=WARMING), curve=True)[4]
    heights = curve_heights(grid)
    assert [heights[0] - y for y in heights] == [round(t - 8) for t in WARMING]
    assert grid[heights[4]][8] == weather.temperature_colour(12.0)


def test_a_big_swing_is_stretched_over_the_rows():
    hours = (0.0, 5.0, 10.0, 20.0)
    heights = curve_heights(weather.frames(make(temperature_hours=hours), curve=True)[4])
    assert heights[0] == weather.NUMBERS_BOTTOM
    assert heights[3] == weather.NUMBERS_TOP
    assert heights[0] > heights[1] > heights[2] > heights[3]


def test_without_hourly_temperatures_the_numbers_stay():
    frames = weather.frames(make(temperature_hours=()), curve=True)
    assert all(frame[13:] == frames[0][13:] for frame in frames)


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"temperature": -12.4, "feels_like": -19.6, "wind_speed": 40.0, "rain_hours": (100,) * 10},
        {"temperature": 35.0, "feels_like": 41.0, "wind_speed": 0.0, "cloud_cover": 0},
        {"code": 45},
        {"code": 0, "is_day": False, "cloud_cover": 0, "rain_hours": DRY},
        {"code": 95, "cloud_cover": 100},
    ],
)
def test_frames_are_20_by_20(changes):
    for grid in weather.frames(make(**changes), curve=True):
        assert len(grid) == 20
        assert all(len(row) == 20 for row in grid)
