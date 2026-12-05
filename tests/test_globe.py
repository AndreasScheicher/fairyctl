"""globe: the whole Earth's weather, in layers."""

import itertools
import random
from datetime import UTC, datetime

import pytest

from fairyctl.render import WHITE, as_shown
from fairyctl.scenes import daynight, earthview, globe, weather
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError

START = 1_800_000_000  # seconds since 1970, made up
ALL_OFF = {k.name: False for k in globe.LAYERS}


def reply(hours=3, cloud=0, rain=0.0, temperature=10.0, wind=(5.0, 270), jet=(40.0, 270)):
    """An Open-Meteo reply for every map pixel, the same everywhere."""
    hourly = {
        "time": [START + 3600 * h for h in range(hours)],
        "cloud_cover": [cloud] * hours,
        "precipitation": [rain] * hours,
        "temperature_2m": [temperature] * hours,
        "wind_speed_10m": [wind[0]] * hours,
        "wind_direction_10m": [wind[1]] * hours,
        "wind_speed_250hPa": [jet[0]] * hours,
        "wind_direction_250hPa": [jet[1]] * hours,
    }
    return [{"hourly": hourly} for _ in globe.POINTS]


def test_query_asks_for_every_map_pixel_from_yesterday_to_tomorrow():
    query = globe.globe_query()
    assert len(query["latitude"].split(",")) == len(globe.POINTS) == 20 * daynight.MAP_ROWS
    assert query["past_hours"] == query["forecast_hours"] - 1 == globe.HOURS
    assert "wind_speed_250hPa" in query["hourly"]


def test_parse_turns_wind_from_the_west_into_wind_blowing_east():
    data = globe.parse_globe(reply())
    assert len(data.times) == 3 and len(data.cloud[0]) == len(globe.POINTS)
    east, north = data.wind[0][0]
    assert east == pytest.approx(5) and north == pytest.approx(0, abs=1e-9)


def test_parse_fills_missing_hours_and_rejects_the_wrong_places():
    data = reply()
    data[0]["hourly"]["temperature_2m"] = [3.0, None, 5.0]
    assert globe.parse_globe(data).temperature[1][0] == 3.0
    with pytest.raises(FetchError):
        globe.parse_globe(reply()[:10])
    with pytest.raises(FetchError):
        globe.parse_globe({"error": True})


def test_fields_are_between_the_hours_and_held_outside_them():
    data = reply()
    for place in data:
        place["hourly"] = {**place["hourly"], "temperature_2m": [0.0, 10.0, 20.0]}
    parsed = globe.parse_globe(data)
    assert parsed.field("temperature", START + 1800)[0] == pytest.approx(5)
    assert parsed.field("temperature", START - 9999)[0] == 0
    assert parsed.field("temperature", START + 99999)[0] == 20


def draw(layers, **weather_now):
    data = globe.parse_globe(reply(**weather_now))
    sun = daynight.sun_position(datetime.fromtimestamp(START, UTC))
    return globe.draw(data, START, sun, {**ALL_OFF, **layers})


def test_layers_cloud_rain_snow_and_temperature():
    map_rows = range(daynight.MAP_ROWS)
    cloudy = draw({"clouds": True}, cloud=100)
    assert all(cloudy[y][x] == WHITE for y in map_rows for x in range(20))
    assert WHITE not in draw({"clouds": True}, cloud=50)[5]  # too few clouds to show
    assert draw({"rain": True}, rain=2.0)[5][3] == globe.RAIN
    assert draw({"rain": True}, rain=2.0, temperature=-5.0)[5][3] == globe.SNOW
    hot = draw({"temperature": True}, temperature=30.0)
    assert {hot[y][x] for y in map_rows for x in range(20)} == {weather.temperature_colour(30)}


def test_without_night_the_whole_map_is_lit():
    grid = draw({})
    assert grid[5][2] == daynight.DAY[daynight.PIXELS[5][2][0]]


def test_smoothing_averages_the_pixels_around_weighing_its_own_more():
    field = [0.0] * len(globe.POINTS)
    field[5 * 20 + 0] = 120.0
    smooth = globe.smoothed(tuple(field))
    weights = 8 + globe.CENTRE_WEIGHT
    assert smooth[5 * 20 + 0] == pytest.approx(120 * globe.CENTRE_WEIGHT / weights)
    assert smooth[5 * 20 + 19] == pytest.approx(120 / weights)  # its neighbour round the back
    assert smooth[0] == 0


def test_thin_cloud_shades_towards_cyan_and_thick_is_white():
    assert globe.cloud_colour(globe.THIN - 1) is None
    thin = {globe.cloud_colour(c) for c in range(globe.THIN, globe.CLOUDY)}
    assert len(thin) >= 5 and WHITE not in thin
    assert globe.cloud_colour(globe.CLOUDY) == WHITE


def test_particles_ride_the_wind_east():
    flow = globe.parse_globe(reply()).wind[0]
    drift = earthview.Drift(1, 10_000, random.Random(1))
    drift.particles = [earthview.Particle(10.0, 0.0, 100)]
    drift.step(flow)
    assert drift.particles[0].lon > 0 and drift.particles[0].lat == pytest.approx(10)


def frames(feed, settings=None, when=START + 3600):
    clock = lambda: datetime.fromtimestamp(when, UTC)  # noqa: E731
    return globe.frames(None, clock, feed, random.Random(1), settings or Settings())


def test_waits_on_the_day_and_night_map():
    first = next(frames(lambda: None, Settings(flat=1)))
    assert first == daynight.draw(datetime.fromtimestamp(START + 3600, UTC), None, False)


def test_timelapse_moves_along_the_bar_and_holds_at_the_end():
    data = globe.parse_globe(reply(hours=4))
    end = 3 * 6  # (the globe spins on meanwhile)  # three hours, 10 minutes a frame
    grids = list(itertools.islice(frames(lambda: data), end + globe.HOLD + 2))
    white = [row.index(WHITE) for row in (g[globe.BAR_ROW] for g in grids)]
    assert white[0] == 0 and white[: end + 1] == sorted(white[: end + 1])
    assert set(white[end : end + globe.HOLD + 1]) == {19} and white[-1] == 0  # held, again
    yellow = as_shown(globe.NOW_MARK)
    assert any(as_shown(p) == yellow for p in grids[0][globe.BAR_ROW])


def test_the_hour_knob_holds_the_moment():
    data = globe.parse_globe(reply(hours=4))
    settings = Settings(hour=0)
    grids = list(itertools.islice(frames(lambda: data, settings), 5))
    assert all(g[globe.BAR_ROW] == grids[0][globe.BAR_ROW] for g in grids)
    assert settings.used["hour"] == 0 and settings.used["clouds"] == 1.0


def test_the_globe_spins_on_while_the_timelapse_starts_again():
    data = globe.parse_globe(reply(hours=2))
    settings = Settings()
    grids = frames(lambda: data, settings)
    turns = []
    for _ in range(6 + globe.HOLD + 5):
        next(grids)
        turns.append(settings.used["turn"])
    steps = {round((a - b) % 360, 3) for a, b in zip(turns, turns[1:], strict=False)}
    assert steps == {earthview.SPIN}  # never jumps back when the hours start again


def test_the_clouds_now_fill_a_big_globe():
    data = globe.parse_globe(reply(cloud=100))
    clock = lambda: datetime.fromtimestamp(START, UTC)  # noqa: E731
    grid = next(globe.clouds(None, clock, lambda: data, random.Random(1), Settings(tilt=0)))
    assert grid[10][10] == WHITE and grid[0][0] != WHITE and grid[19][10] == WHITE
