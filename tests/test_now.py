"""now: the Earth now, its live layers in turn on one turning globe."""

import itertools
import random
from datetime import UTC, datetime, timedelta

import pytest

from fairyctl.render import RED, WHITE
from fairyctl.scenes import earthview, globe, now, satellites
from fairyctl.scenes.knobs import Settings

START = datetime(2026, 12, 3, 12, tzinfo=UTC)
ISS = {"OBJECT_NAME": "ISS (ZARYA)", "EPOCH": "2026-12-03T00:00:00", "MEAN_MOTION": 15.5,
       "ECCENTRICITY": 0.0005, "INCLINATION": 51.6, "RA_OF_ASC_NODE": 0.0,
       "ARG_OF_PERICENTER": 0.0, "MEAN_ANOMALY": 0.0}  # fmt: skip


def reply(hours=2, cloud=0):
    """An Open-Meteo reply for every map pixel, the same everywhere: mild, windy."""
    names = ("cloud_cover", "precipitation", "temperature_2m", "wind_speed_10m",
             "wind_direction_10m", "wind_speed_250hPa", "wind_direction_250hPa")  # fmt: skip
    values = (cloud, 0.0, 10.0, 5.0, 270, 40.0, 270)
    hourly = {name: [value] * hours for name, value in zip(names, values, strict=True)}
    hourly["time"] = [START.timestamp() + 3600 * h for h in range(hours)]
    return [{"hourly": hourly} for _ in globe.POINTS]


def run(frames, world=None, orbits=None, settings=None):
    moments = (START + timedelta(seconds=i / now.FPS) for i in itertools.count())
    settings = settings or Settings()
    scene = now.earth_now(
        None, lambda: next(moments), lambda: world, lambda: orbits, random.Random(1), settings
    )
    return list(itertools.islice(scene, frames)), settings


def shown_icon(grid):
    corner = tuple(tuple(row[:3]) for row in grid[:3])
    for name, (rows, colour) in now.ICONS.items():
        if corner == tuple(tuple(colour if c != "." else now.OFF for c in r) for r in rows):
            return name
    return None


def test_without_data_it_stays_on_the_lights():
    grids, _ = run(now.HOLD * 2 + 5)
    assert {shown_icon(g) for g in grids} == {"lights"}


def test_with_the_worlds_weather_the_layers_come_in_turn():
    world = globe.parse_globe(reply(hours=2))
    grids, _ = run(now.HOLD * 4 + 5, world=world)
    order = [k for k, _ in itertools.groupby(shown_icon(g) for g in grids)]
    assert order == ["lights", "clouds", "rain", "wind", "lights"]


def test_the_space_station_blinks_red_ahead_of_its_white_path():
    (iss,) = satellites.parse_orbits([ISS], "stations")
    grids, _ = run(now.HOLD, orbits=(iss,), settings=Settings(layer=now.LAYERS.index("iss")))
    assert shown_icon(grids[0]) == "iss"
    below = [[p for row in g[3:] for p in row] for g in grids]
    assert any(WHITE in pixels for pixels in below)  # the path
    shown = [RED in pixels for pixels in below]
    assert any(shown) and not all(shown)  # it blinks, and goes round behind the Earth


def test_the_globe_turns_east_steadily_through_every_change():
    world = globe.parse_globe(reply(hours=2))
    turns = []
    settings = Settings()
    moments = (START + timedelta(seconds=i / now.FPS) for i in itertools.count())
    scene = now.earth_now(
        None, lambda: next(moments), lambda: world, lambda: None, random.Random(1), settings
    )
    for _ in range(now.HOLD * 2 + 20):
        next(scene)
        turns.append(settings.used["turn"])
    steps = {round((a - b) % 360, 3) for a, b in zip(turns, turns[1:], strict=False)}
    assert steps == {earthview.SPIN}


def test_a_new_layer_sweeps_in_from_the_west():
    world = globe.parse_globe(reply(hours=2, cloud=80))  # thin cloud everywhere
    grids, _ = run(now.HOLD + now.WIPE, world=world)
    thin = globe.cloud_colour(80)
    first = grids[now.HOLD]  # the clouds' first frame: only the westmost columns
    columns = {x for y in range(3, 20) for x in range(20) if first[y][x] == thin}
    assert columns and max(columns) < 20 / now.WIPE
    last = grids[now.HOLD + now.WIPE - 1]  # swept all the way across
    assert max(x for y in range(3, 20) for x in range(20) if last[y][x] == thin) >= 18


@pytest.mark.parametrize("layer", range(len(now.LAYERS)))
def test_the_layer_knob_holds_one(layer):
    world = globe.parse_globe(reply(hours=2))
    grids, _ = run(now.HOLD + 20, world=world, orbits=(), settings=Settings(layer=layer))
    assert shown_icon(grids[-1]) == now.LAYERS[layer]
