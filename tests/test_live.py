"""live: endless scenes for streaming."""

import itertools

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import live


def take(name, count, seed=1):
    return list(itertools.islice(live.frames(name, seed), count))


@pytest.mark.parametrize("name", list(live.SCENES))
def test_scenes_draw_valid_frames_that_keep_changing(name):
    frames = take(name, 60)
    for grid in frames:
        curtain.pixel_bytes(grid)  # raises unless 20x20 of valid colours
    assert len({str(grid) for grid in frames}) > 20


@pytest.mark.parametrize("name", list(live.SCENES))
def test_scenes_repeat_for_the_same_seed(name):
    assert take(name, 10, seed=7) == take(name, 10, seed=7)
    assert take(name, 10, seed=7) != take(name, 10, seed=8)


def test_life_wraps_round_the_edges():
    blinker = {(19, 5), (0, 5), (1, 5)}  # across the left and right edges
    assert live._wrapped_generation(blinker) == {(0, 4), (0, 5), (0, 6)}


def test_life_newborn_cells_are_white_then_age():
    assert live._life_colour(0) == WHITE
    assert live._life_colour(1) != live._life_colour(10) != WHITE


def test_life_never_goes_dark_for_long():
    lit = [sum(p != OFF for row in g for p in row) for g in take("life", 400)]
    dark_runs = [len(list(run)) for dark, run in itertools.groupby(lit, lambda n: n == 0) if dark]
    assert max(dark_runs, default=0) <= live.LIFE_STALE + 1


def test_pond_drop_keeps_the_level():
    n = 40
    height = [[0.0] * n for _ in range(n)]
    live._drop(height, 20, 20)
    assert abs(sum(map(sum, height))) < 0.1
    assert min(map(min, height)) < -4  # but it does make a dip


def test_pond_still_water_stays_still():
    flat = [[0.5] * 6 for _ in range(6)]
    after = live._wave_step(flat, flat)
    assert [h for row in after for h in row] == pytest.approx([0.5] * 36)


def test_lorenz_head_is_white():
    assert all(any(WHITE in row for row in grid) for grid in take("lorenz", 30))
