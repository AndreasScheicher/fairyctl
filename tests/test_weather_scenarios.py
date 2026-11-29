import pytest

from fairyctl.scenes import weather
from fairyctl.scenes.weather_scenarios import SCENARIOS, bft, hours


def test_bft_lands_inside_the_force():
    assert [weather.Weather(0, 0, bft(f), 0, 0, True).beaufort for f in range(12)] == list(
        range(12)
    )


def test_hours_are_ten_and_follow_the_steps():
    assert hours(5, 1, -2) == (5, 6, 4, 4, 4, 4, 4, 4, 4, 4)


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_scenario_draws(name):
    scenario = SCENARIOS[name]
    assert len(scenario.rain_hours) == len(scenario.temperature_hours) == 10
    for behind in (False, True):
        for grid in weather.frames(scenario, flag="nl", flag_behind=behind):
            assert len(grid) == 20
            assert all(len(row) == 20 for row in grid)


def test_scenarios_cover_the_special_cases():
    codes = {s.code for s in SCENARIOS.values()}
    assert codes & weather.SNOW_CODES
    assert codes & weather.THUNDER_CODES
    assert codes & weather.FOG_CODES
    assert any(not s.is_day for s in SCENARIOS.values())
    assert {s.beaufort for s in SCENARIOS.values()} >= {0, 2, 4, 6, 9}
