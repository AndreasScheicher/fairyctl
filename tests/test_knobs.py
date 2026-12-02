import itertools
import json
import random

import pytest

from fairyctl import cli
from fairyctl.app import bridge
from fairyctl.scenes import biology, live, simulations
from fairyctl.scenes.knobs import Knob, Settings, toggle

KNOBBED = {name: scene for name, scene in live.SCENES.items() if scene.knobs}
TEMPERATURE = simulations.ISING_KNOBS[0]


def test_an_untouched_knob_is_the_scenes_own_value():
    settings = Settings()
    assert settings("temperature", 2.5) == 2.5
    assert settings.used == {"temperature": 2.5}


def test_a_turned_knob_wins_stays_in_range_and_goes_back_to_auto():
    settings = Settings()
    settings.turn(TEMPERATURE, 9.0)
    assert settings("temperature", 2.5) == TEMPERATURE.high
    settings.turn(TEMPERATURE, None)
    assert settings("temperature", 2.5) == 2.5
    assert settings.chosen == {}


def test_scenes_with_knobs_include_the_ones_worth_turning():
    assert {"ising", "pendulum", "lorenz", "epidemic", "boids", "fission"} <= set(KNOBBED)


@pytest.mark.parametrize("name", KNOBBED)
def test_every_knob_is_described_and_sensible(name):
    for knob in KNOBBED[name].knobs:
        assert knob.low < knob.high and 0 < knob.step <= knob.high - knob.low
        assert knob.label and knob.hint.endswith(".")
    names = [knob.name for knob in KNOBBED[name].knobs]
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("name", KNOBBED)
@pytest.mark.parametrize("end", ["low", "high"])
def test_scenes_run_at_either_end_of_every_knob_and_read_them_all(name, end):
    scene = KNOBBED[name]
    settings = Settings()
    for knob in scene.knobs:
        settings.turn(knob, getattr(knob, end))
    frames = live.frames(name, seed=1, settings=settings)
    for frame in itertools.islice(frames, 40):
        assert len(frame) == 20 and all(len(row) == 20 for row in frame)
    assert set(settings.used) == {knob.name for knob in scene.knobs}


@pytest.mark.parametrize("name", KNOBBED)
def test_a_turn_mid_run_and_back_to_auto_keeps_it_running(name):
    settings = Settings()
    frames = live.frames(name, seed=2, settings=settings)
    for _ in range(10):
        next(frames)
    for knob in KNOBBED[name].knobs:
        settings.turn(knob, (knob.low + knob.high) / 2)
    for _ in range(10):
        next(frames)
    for knob in KNOBBED[name].knobs:
        settings.turn(knob, None)
    for _ in range(10):
        next(frames)


def _agreement(grid):
    """The share of side-by-side pixels of the same colour: high when ordered."""
    pairs = [(row[x], row[x + 1]) for row in grid for x in range(19)]
    return sum(a == b for a, b in pairs) / len(pairs)


def test_the_ising_temperature_knob_orders_or_melts_the_magnet():
    cold, hot = Settings(temperature=1.2), Settings(temperature=4.0)
    cold_frames = live.frames("ising", seed=3, settings=cold)
    hot_frames = live.frames("ising", seed=3, settings=hot)
    for _ in range(60):
        cold_grid, hot_grid = next(cold_frames), next(hot_frames)
    assert _agreement(cold_grid) > 0.85 > 0.75 > _agreement(hot_grid)


def test_lorenz_settles_into_a_steady_roll_below_the_chaos():
    frames = live.frames("lorenz", seed=4, settings=Settings(rho=15))
    *_, frame = itertools.islice(frames, 1500)
    lit = {(x, y) for y, row in enumerate(frame) for x, p in enumerate(row) if p != (0, 0, 0)}
    assert len(lit) < 25  # a short tail circling one point, not two wings


def _caught(vaccinated: float) -> float:
    """The share of the unvaccinated who caught it, at the end of a run."""
    settings = Settings(vaccinated=vaccinated)
    *_, last = biology._epidemic_run(random.Random(5), 0, settings)
    town = [p for row in last[: biology.TOWN_ROWS] for p in row]
    recovered = town.count(biology.RECOVERED)
    return recovered / (recovered + town.count(biology.SUSCEPTIBLE))


def test_vaccinating_enough_people_protects_the_rest():
    assert _caught(0) > 0.6
    assert _caught(80) < 0.2


def test_the_app_lists_knobs_and_turns_them_for_every_view_of_a_scene():
    scenes = {s["name"]: s for s in json.loads(bridge.live_scenes())}
    assert [k["name"] for k in scenes["ising"]["knobs"]] == ["temperature"]
    assert scenes["earth"]["knobs"] == []
    bridge.live_open("card", "ising", 1)
    bridge.live_open("detail", "ising", 2)
    bridge.live_knob("ising", "temperature", 1.5)
    for _ in range(3):  # the first picture is drawn before the knob is read
        bridge.live_next("card")
        bridge.live_next("detail")
    state = json.loads(bridge.live_knobs("ising"))
    assert state == {"chosen": {"temperature": 1.5}, "used": {"temperature": 1.5}}
    bridge.live_knob("ising", "temperature", None)
    assert json.loads(bridge.live_knobs("ising"))["chosen"] == {}
    with pytest.raises(ValueError, match="no knob"):
        bridge.live_knob("ising", "colour", 1)
    bridge.live_close("card")
    bridge.live_close("detail")


def test_the_cli_reads_knobs_as_name_equals_value():
    settings = cli.knob_settings(live.SCENES["boids"], ["align=0", "gather=2.5"])
    assert settings.chosen == {"align": 0.0, "gather": 2.5}
    with pytest.raises(ValueError, match="no knob 'speed'"):
        cli.knob_settings(live.SCENES["boids"], ["speed=2"])
    with pytest.raises(ValueError, match="needs a number"):
        cli.knob_settings(live.SCENES["boids"], ["align=lots"])
    with pytest.raises(ValueError, match="only live scenes"):
        cli.stream_source("ambient/fire", knobs=["x=1"])


def test_knob_can_be_a_power_of_ten():
    gap = next(k for k in simulations.PENDULUM_KNOBS if k.name == "gap")
    assert gap.log and isinstance(gap, Knob)


def test_a_toggle_is_on_or_off():
    clouds = toggle("clouds", "Clouds", "Show the clouds.")
    assert clouds.toggle and (clouds.low, clouds.high, clouds.step) == (0, 1, 1)
    settings = Settings()
    assert settings.on("clouds", True) and settings.used == {"clouds": 1.0}
    settings.turn(clouds, 0)
    assert not settings.on("clouds", True)


def test_the_cli_streams_the_weather_for_home(monkeypatch):
    from fairyctl.scenes.weather_scenarios import SCENARIOS

    asked = []

    def fetch(lat, lon):
        asked.append((lat, lon))
        return SCENARIOS["downpour"]

    monkeypatch.setattr(cli.weather, "fetch", fetch)
    monkeypatch.setattr(cli, "Refreshing", lambda get, every: get)  # fetch in the foreground
    at, _, _ = cli.stream_source("live/weather", home=(1.0, 2.0))
    assert at(0) != live.weather_live.waiting(1) and asked[0] == (1.0, 2.0)
