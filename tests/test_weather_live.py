"""weather_live: the weather streamed live."""

import dataclasses
import itertools
import random
import threading

import pytest

from fairyctl import web
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import BLUE, WHITE, YELLOW
from fairyctl.scenes import weather_live as wl
from fairyctl.scenes.weather_scenarios import SCENARIOS


def take(name, count, seed=1, **kw):
    weather = SCENARIOS[name]
    return list(itertools.islice(wl.frames(lambda: weather, random.Random(seed), **kw), count))


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_scenario_streams_lightly(name):
    frames = take(name, 120)
    for grid in frames:
        curtain.pixel_bytes(grid)
    changes = [
        sum(a != b for ra, rb in zip(f, g, strict=True) for a, b in zip(ra, rb, strict=True))
        for f, g in zip(frames, frames[1:], strict=False)
    ]
    assert sum(changes) / len(changes) < 20


def test_clouds_drift_with_the_wind():
    westerly = dataclasses.replace(SCENARIOS["cloudy-windy"], wind_direction=270)
    easterly = dataclasses.replace(westerly, wind_direction=90)
    assert wl.drift(westerly) > 0 > wl.drift(easterly)
    assert wl.drift(dataclasses.replace(westerly, wind_speed=0)) == 0


def test_rain_falls_in_the_hour_columns():
    frames = take("downpour", 100)
    blue = {x for g in frames for row in g[7:12] for x, p in enumerate(row) if p == BLUE}
    assert blue and all(x % 2 == 0 for x in blue)


def test_the_sun_hides_behind_thick_cloud():
    sunny, overcast = take("sunny", 5), take("downpour", 5)
    assert sunny[0][0][0] == YELLOW
    assert all(g[0][0] != YELLOW for g in overcast)


def test_a_light_runs_along_the_temperatures():
    frames = take("sunny", 40)
    pulse = [[x for x in range(20) if WHITE in [g[y][x] for y in range(7, 12)]] for g in frames]
    seen = [spots[0] for spots in pulse if spots]
    assert len(seen) > 20 and seen[:10] == sorted(seen[:10])


def test_refreshing_fetches_in_the_background_and_keeps_the_last_good_weather():
    now = [0.0]
    answers = [SCENARIOS["sunny"], RuntimeError("offline")]
    go = threading.Event()

    def fetch():
        go.wait(1)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    latest = web.Refreshing(fetch, every=60, clock=lambda: now[0])
    assert latest() is None  # the first fetch has started, in the background
    go.set()
    _wait_idle(latest)
    assert latest() == SCENARIOS["sunny"]
    now[0] = 61
    latest()
    _wait_idle(latest)
    assert latest() == SCENARIOS["sunny"] and isinstance(latest.error, RuntimeError)


def _wait_idle(latest):
    for _ in range(100):
        if not latest._busy:
            return
        threading.Event().wait(0.01)
