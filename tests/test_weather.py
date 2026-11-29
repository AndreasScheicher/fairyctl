"""Weather parsing and drawing, with made-up Open-Meteo data."""

from datetime import datetime

import pytest

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import as_shown
from fairyctl.scenes import weather
from fairyctl.web import FetchError

SAMPLE = {
    "latitude": 52.0,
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
WARMING = (8.0, 9.0, 10.0, 11.0, 12.0, 12.0, 11.0, 10.0, 9.0, 8.0)

SKY = (0, weather.SKY_TOP, 19, weather.CLOUD_BOTTOM)
TIMELINE = (0, weather.TIMELINE_TOP, 19, weather.TIMELINE_BOTTOM)
NUMBERS = (0, weather.NUMBERS_TOP, 19, weather.NUMBERS_BOTTOM)
FLAG = (15, 0, 19, 2)
CORNER = (14, 0, 19, 3)  # the flag and its dark edge


def make(**changes):
    values = {
        "temperature": 7.6,
        "feels_like": 3.2,
        "wind_speed": 9.1,
        "cloud_cover": 64,
        "code": 61,
        "is_day": True,
        "rain_hours": (40, 75),
        "temperature_hours": WARMING,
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
    return {(x, y) for x, y in lit(grid, box) if grid[y][x] == colour}


def colours(grid, box):
    left, top, right, bottom = box
    return {grid[y][x] for y in range(top, bottom + 1) for x in range(left, right + 1)}


def region(grid, box):
    left, top, right, bottom = box
    return [row[left : right + 1] for row in grid[top : bottom + 1]]


# Data ---------------------------------------------------------------------------------


def test_parse():
    when = datetime(2026, 1, 15, 8, 0)
    expected = make(temperature_hours=(7.6, 8.1), moon_phase=weather.moon_phase(when))
    assert weather.parse(SAMPLE) == expected


def test_parse_knows_the_southern_hemisphere():
    assert not weather.parse(SAMPLE).southern
    assert weather.parse({**SAMPLE, "latitude": -23.5}).southern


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


@pytest.mark.parametrize(
    ("when", "phase"),
    [
        (datetime(2024, 1, 11, 12, 0), 0.0),  # new moon
        (datetime(2024, 1, 18, 4, 0), 0.25),  # first quarter
        (datetime(2024, 1, 25, 18, 0), 0.5),  # full moon
        (datetime(2024, 2, 2, 23, 0), 0.75),  # last quarter
    ],
)
def test_moon_phase(when, phase):
    found = weather.moon_phase(when)
    assert min(abs(found - phase), abs(found - phase - 1)) < 0.02


# Colours ------------------------------------------------------------------------------


def test_every_degree_has_its_own_tone():
    shown = [as_shown(weather.temperature_colour(t)) for t in range(-10, 36)]
    assert len(set(shown)) == len(shown)


def test_temperature_colour_is_clamped_and_rounded():
    assert weather.temperature_colour(-30) == weather.temperature_colour(-10)
    assert weather.temperature_colour(45) == weather.temperature_colour(35)
    assert weather.temperature_colour(7.4) == weather.temperature_colour(7)


# Movement ---------------------------------------------------------------------------


def test_eight_frames_the_most_the_light_plays():
    assert len(weather.frames(make())) == weather.FRAMES == curtain.ANIMATION_SLOTS


@pytest.mark.parametrize("force", [1, 3, 4, 7, 12])
def test_clouds_drift_with_the_wind_and_come_round(force):
    w = make(wind_speed=bft(force), cloud_cover=70, rain_hours=DRY, code=3)
    clouds = [pixels_of(frame, render.WHITE) for frame in weather.frames(w)]
    dx = weather.DRIFT[force]
    for step in range(8):  # including from the last frame back to the first
        moved = {(x + dx, y) for x, y in clouds[step] if x + dx < 20}
        assert moved == {(x, y) for x, y in clouds[(step + 1) % 8] if x >= dx}


def test_calm_clouds_stand_still():
    w = make(wind_speed=bft(0), cloud_cover=70, rain_hours=DRY, code=3)
    first, *others = weather.frames(w)
    assert all(region(other, SKY) == region(first, SKY) for other in others)


def test_more_wind_never_slows_the_clouds():
    drift = weather.DRIFT
    assert len(drift) == 13
    assert drift == sorted(drift)
    assert drift[0] == 0 < drift[1]


# Rain timeline ------------------------------------------------------------------------


def one_hour(hour, chance, **changes):
    rain = [0] * 10
    rain[hour] = chance
    return make(rain_hours=tuple(rain), **changes)


def column_rows(grid, x, colour=render.BLUE):
    return {y for column, y in pixels_of(grid, colour, TIMELINE) if column == x}


def test_every_hour_has_its_own_column_with_now_on_the_left():
    for hour in range(10):
        frames = weather.frames(one_hour(hour, 100))
        columns = set().union(*({x for x, _ in lit(f, TIMELINE)} for f in frames))
        assert columns == {hour * 2}


@pytest.mark.parametrize(
    ("chance", "length"), [(1, 1), (25, 1), (26, 2), (50, 2), (75, 3), (76, 4), (100, 4)]
)
def test_drops_are_longer_for_a_higher_chance(chance, length):
    assert weather.drop_length(chance) == length
    frames = weather.frames(one_hour(3, chance))
    assert max(len(column_rows(frame, 6)) for frame in frames) == length


def test_rain_falls_one_row_per_frame_and_loops():
    frames = weather.frames(one_hour(0, 100))
    for step in range(8):
        now = column_rows(frames[step], 0)
        later = column_rows(frames[(step + 1) % 8], 0)
        assert {y + 1 for y in now if y < weather.TIMELINE_BOTTOM} <= later


def test_snow_falls_half_as_fast_and_loops():
    frames = weather.frames(one_hour(0, 100, code=73))
    flakes = [column_rows(frame, 0, render.WHITE) for frame in frames]
    for step in range(0, 8, 2):
        assert flakes[step] == flakes[step + 1]
        later = flakes[(step + 2) % 8]
        assert {y + 1 for y in flakes[step] if y < weather.TIMELINE_BOTTOM} <= later


def test_snow_falls_as_flakes_more_for_a_higher_chance():
    def flakes(chance):
        frames = weather.frames(one_hour(0, chance, code=73))
        return [column_rows(frame, 0, render.WHITE) for frame in frames]

    for rows in flakes(100):
        assert not any(y + 1 in rows for y in rows)  # flakes, not streaks
    assert sum(map(len, flakes(40))) < sum(map(len, flakes(80)))


def test_clouds_keep_their_pace_in_the_snow():
    w = make(code=73, wind_speed=bft(4), cloud_cover=70, rain_hours=(90,) * 10)
    first, second = weather.frames(w)[:2]
    shift = weather.DRIFT[4]
    assert {(x + shift, y) for x, y in pixels_of(first, render.WHITE) if x + shift < 20} == {
        (x, y) for x, y in pixels_of(second, render.WHITE) if x >= shift
    }


def test_more_rain_chance_means_more_drops():
    def drops(chance):
        frames = weather.frames(make(rain_hours=(chance,) * 10, cloud_cover=60))
        return sum(len(pixels_of(frame, render.BLUE, TIMELINE)) for frame in frames)

    assert drops(20) < drops(40) < drops(70) < drops(100)


@pytest.mark.parametrize(
    "changes",
    [
        {"cloud_cover": 0, "is_day": True},
        {"cloud_cover": 0, "is_day": False},
        {"cloud_cover": 20, "is_day": True},
        {"code": 45},
        {"code": 63, "cloud_cover": 90},
    ],
)
def test_nothing_but_rain_in_the_timeline(changes):
    w = make(**{"code": 0, "wind_speed": bft(6), **changes}, rain_hours=(0, 0, 0, 0, 0, 50))
    for frame in weather.frames(w):
        assert colours(frame, TIMELINE) <= {render.OFF, render.BLUE}


def test_snow_is_white():
    snow = weather.frames(make(code=73, cloud_cover=90))[0]
    assert colours(snow, TIMELINE) == {render.OFF, render.WHITE}


def test_lightning_flashes_in_one_frame():
    first, *others = weather.frames(make(code=95, cloud_cover=90))
    assert pixels_of(first, render.YELLOW, TIMELINE)
    assert not any(pixels_of(frame, render.YELLOW, TIMELINE) for frame in others)


# Temperature snake --------------------------------------------------------------------


def snake(grid):
    """{column: rows} of the snake in one frame."""
    found = {}
    for x, y in lit(grid, TIMELINE):
        found.setdefault(x, set()).add(y)
    return found


def test_without_rain_the_timeline_is_a_temperature_snake():
    grid = weather.frames(make(rain_hours=DRY))[0]
    assert colours(grid, TIMELINE) - {render.OFF} <= {
        weather.temperature_colour(t) for t in range(8, 13)
    }
    assert snake(grid)


def test_one_row_per_degree_warmer_is_higher():
    rows = [y for y, _ in weather.snake_rows(WARMING)]
    hours = rows[::2]  # the first column of every hour
    assert [hours[0] - y for y in hours] == [round(t - 8) for t in WARMING]
    assert min(rows) == weather.TIMELINE_TOP
    assert max(rows) == weather.TIMELINE_BOTTOM


def test_a_small_change_is_centred():
    rows = {y for y, _ in weather.snake_rows((5.0, 5.0, 6.0) + (6.0,) * 7)}
    assert rows <= {8, 9, 10}  # the middle of rows 7-11


def test_a_big_swing_is_squeezed_into_the_rows():
    rows = [y for y, _ in weather.snake_rows((0.0, 5.0, 10.0, 20.0) + (20.0,) * 6)]
    assert rows[0] == weather.TIMELINE_BOTTOM
    assert rows[6] == weather.TIMELINE_TOP
    assert rows == sorted(rows, reverse=True)


def test_the_snake_crawls_right_and_loops():
    frames = weather.frames(make(rain_hours=DRY))
    for step, frame in enumerate(frames):
        expected = {x for x in range(20) if (x - step) % 8 < weather.SNAKE_LENGTH}
        assert set(snake(frame)) == expected


def test_the_snake_stays_in_one_piece_on_a_steep_hour():
    steep = (0.0, 20.0) + (20.0,) * 8
    for frame in weather.frames(make(rain_hours=DRY, temperature_hours=steep)):
        body = snake(frame)
        for x in body:
            if x + 1 in body:
                gap = min(abs(a - b) for a in body[x] for b in body[x + 1])
                assert gap <= 1


def test_no_hourly_temperatures_leaves_the_timeline_empty():
    grid = weather.frames(make(rain_hours=DRY, temperature_hours=()))[0]
    assert not lit(grid, TIMELINE)


# Sky ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("cover", "expected"),
    [
        (0, None),
        (20, weather.FEW),
        (50, weather.SCATTERED),
        (70, weather.BROKEN),
        (90, weather.OVERCAST),
    ],
)
def test_cloud_size_follows_the_cloud_cover(cover, expected):
    assert weather.sky_tile(make(cloud_cover=cover, code=0)) is expected


def test_rain_now_always_has_clouds():
    assert weather.sky_tile(make(cloud_cover=0, code=61)) is weather.SCATTERED


def test_rain_later_does_not_add_clouds_now():
    assert weather.sky_tile(make(cloud_cover=0, code=0, rain_hours=(0, 0, 90))) is None


@pytest.mark.parametrize("tile", [cloud for _, cloud in weather.CLOUD_SIZES] + [weather.FOG])
def test_tiles_are_one_loop_wide_and_fit_the_sky(tile):
    assert all(len(row) == weather.FRAMES for row in tile)
    assert len(tile) <= weather.CLOUD_BOTTOM + 1


def test_more_cloud_cover_means_more_cloud():
    sizes = [sum(row.count("w") for row in cloud) for _, cloud in weather.CLOUD_SIZES]
    assert sizes == sorted(sizes)
    assert len(set(sizes)) == len(sizes)


@pytest.mark.parametrize(
    "changes",
    [
        {"cloud_cover": 0},
        {"cloud_cover": 50},
        {"cloud_cover": 95},
        {"cloud_cover": 0, "is_day": False},
        {"code": 45},
    ],
)
def test_the_sky_leaves_an_empty_row_above_the_timeline(changes):
    for frame in weather.frames(make(**{"code": 3, **changes})):
        assert not lit(frame, (0, weather.CLOUD_BOTTOM + 1, 19, weather.CLOUD_BOTTOM + 1))


def test_the_sun_is_a_quarter_in_the_corner_and_its_rays_turn():
    frames = weather.frames(make(cloud_cover=0, code=0, rain_hours=DRY))
    sun = [pixels_of(frame, render.YELLOW) for frame in frames]
    assert (0, 0) in sun[0]
    assert all(x < 8 for x, _ in sun[0])
    assert sun[0] == sun[1] != sun[2] == sun[3]


def test_sun_and_moon_show_unless_thick_clouds_hide_them():
    def yellow(**changes):
        frame = weather.frames(make(**{"rain_hours": DRY, "code": 0, **changes}))[0]
        return pixels_of(frame, render.YELLOW)

    assert yellow(cloud_cover=0, is_day=True)
    assert yellow(cloud_cover=20, is_day=True)
    assert yellow(cloud_cover=50, is_day=True)
    assert yellow(cloud_cover=0, is_day=False)
    assert not yellow(cloud_cover=70, is_day=True)
    assert not yellow(cloud_cover=95, is_day=False)
    assert not yellow(code=45)


def test_fog_drifts_with_the_wind():
    calm = weather.frames(make(code=45, wind_speed=bft(0), rain_hours=DRY))
    windy = weather.frames(make(code=45, wind_speed=bft(6), rain_hours=DRY))
    assert region(calm[0], SKY) == region(calm[1], SKY)
    assert region(windy[0], SKY) != region(windy[1], SKY)


# Moon ---------------------------------------------------------------------------------


def lit_columns(phase, southern=False):
    pixels = weather.moon_pixels(phase, southern)
    return {x for (x, _), shining in pixels.items() if shining}


def test_new_and_full_moon():
    assert not any(weather.moon_pixels(0.0).values())
    assert all(weather.moon_pixels(0.5).values())


def test_a_waxing_moon_is_lit_on_the_right_and_a_waning_one_on_the_left():
    assert lit_columns(0.25) == {3, 4, 5}
    assert lit_columns(0.75) == {0, 1, 2}
    assert 5 in lit_columns(0.1) < lit_columns(0.25)  # a crescent is thinner


def test_south_of_the_equator_the_moon_is_mirrored():
    assert lit_columns(0.25, southern=True) == {0, 1, 2}


def test_the_moon_shows_its_shadow_side():
    night = make(is_day=False, cloud_cover=0, code=0, rain_hours=DRY, moon_phase=0.25)
    grid = weather.frames(night)[0]
    assert pixels_of(grid, weather.MOON_SHADOW)
    assert pixels_of(grid, render.YELLOW)


def test_stars_twinkle_but_never_where_the_flag_goes():
    night = make(is_day=False, cloud_cover=0, code=0, rain_hours=DRY)
    stars = [pixels_of(frame, render.WHITE) for frame in weather.frames(night)]
    assert stars[0] != stars[2]
    assert not any(star & lit(weather.frames(night)[0], CORNER) for star in stars)
    assert all(not (x >= 14 and y <= 3) for frame in stars for x, y in frame)


# Numbers ------------------------------------------------------------------------------


def test_numbers_are_at_the_bottom_and_stay_put():
    first, *others = weather.frames(make(temperature=7.6, feels_like=3.2))
    for other in others:
        assert first[weather.NUMBERS_TOP - 1 :] == other[weather.NUMBERS_TOP - 1 :]
    assert lit(first, (0, weather.NUMBERS_TOP - 1, 19, weather.NUMBERS_TOP - 1)) == set()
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

NETHERLANDS = [[render.RED] * 5, [render.WHITE] * 5, [render.BLUE] * 5]


@pytest.mark.parametrize("cover", [0, 20, 60, 90])
def test_the_flag_sits_in_the_top_right_corner_with_a_dark_edge(cover):
    w = make(cloud_cover=cover, code=3, wind_speed=bft(6))
    for frame in weather.frames(w, flag="nl"):
        assert region(frame, FLAG) == NETHERLANDS
        assert lit(frame, CORNER) == lit(frame, FLAG)


def test_unknown_flags_are_refused():
    with pytest.raises(ValueError, match="no flag"):
        weather.frames(make(), flag="xx")


def flag_whole(frame):
    return region(frame, FLAG) == NETHERLANDS


@pytest.mark.parametrize("cover", [20, 50, 70, 95])
@pytest.mark.parametrize("force", [0, 2, 5, 9])
def test_behind_the_clouds_the_flag_is_whole_in_two_frames_in_a_row(cover, force):
    w = make(cloud_cover=cover, code=3, wind_speed=bft(force), rain_hours=DRY)
    whole = [flag_whole(frame) for frame in weather.frames(w, flag="nl", flag_behind=True)]
    assert any(whole[step] and whole[(step + 1) % 8] for step in range(8))


def test_behind_the_clouds_the_flag_is_covered_in_the_other_frames():
    w = make(cloud_cover=95, code=3, wind_speed=bft(0), rain_hours=DRY)
    frames = weather.frames(w, flag="nl", flag_behind=True)
    shown = weather.clearest_frames(w)
    assert len(shown) == weather.FLAG_SHOWN
    for step, frame in enumerate(frames):
        assert flag_whole(frame) == (step in shown)


def test_the_flag_comes_forward_where_the_clouds_cover_it_least():
    w = make(cloud_cover=50, code=3, wind_speed=bft(2), rain_hours=DRY)
    plain = weather.frames(w)
    cover = [len(pixels_of(frame, render.WHITE, FLAG)) for frame in plain]
    shown = weather.clearest_frames(w)
    assert sum(cover[s] for s in shown) == min(cover[s] + cover[(s + 1) % 8] for s in range(8))


# All of it ----------------------------------------------------------------------------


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
    for grid in weather.frames(make(**changes), flag="br", flag_behind=True):
        assert len(grid) == 20
        assert all(len(row) == 20 for row in grid)
