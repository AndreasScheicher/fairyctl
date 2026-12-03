"""warming: the world warming band by band, from NASA's measurements."""

import random

import pytest

from fairyctl.render import OFF, WHITE, as_shown
from fairyctl.scenes import daynight, warming, warming_data
from fairyctl.scenes.knobs import Settings


def test_the_data_covers_every_year_from_1880_and_every_band():
    assert warming_data.FIRST_YEAR == 1880 and warming.LAST_YEAR >= 2025
    assert len(warming_data.GLOBAL) == len(warming_data.ZONES)
    assert all(len(zones) == len(warming_data.BANDS) == 8 for zones in warming_data.ZONES)


@pytest.mark.parametrize(("lat", "band"), [(70, 0), (50, 1), (30, 2), (10, 3), (-10, 4), (-70, 7)])
def test_band_of(lat, band):
    assert warming.band_of(lat) == band


def test_colours_run_from_blue_through_white_to_red():
    assert warming.anomaly_colour(0.0) == WHITE
    r, g, b = as_shown(warming.anomaly_colour(-0.6))
    assert b > r and b > g
    r, g, b = as_shown(warming.anomaly_colour(1.2))
    assert r > g and r > b


def test_the_arctic_warms_furthest_and_the_sea_stays_black():
    zones, world = warming.values(warming.LAST_YEAR)
    assert zones[0] > world > warming.values(1900)[1]
    grid = warming.draw(warming.LAST_YEAR)
    for y, row in enumerate(daynight.PIXELS):
        for x, (kind, _) in enumerate(row):
            assert (grid[y][x] == OFF) == (kind == ".")


def test_the_years_play_round_and_hold_the_last():
    grids = warming.frames(random.Random(), Settings(flat=1))
    first = next(grids)
    assert first == warming.draw(1880)
    per_loop = (warming.YEARS + warming.HOLD_YEARS) * warming.STEPS_PER_YEAR
    shown = [next(grids) for _ in range(per_loop)]
    last = (warming.YEARS - 1) * warming.STEPS_PER_YEAR - 1
    assert shown[last] == shown[per_loop - 2] == warming.draw(warming.LAST_YEAR)
    assert shown[-1] == first  # round again
