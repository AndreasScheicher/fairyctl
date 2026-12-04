import pytest

from fairyctl.render import WHITE, as_shown
from fairyctl.scenes import ambient


@pytest.mark.parametrize("name", list(ambient.SCENES))
def test_scenes_are_eight_full_frames(name):
    frames = ambient.frames(name)
    assert len(frames) == ambient.FRAMES
    for grid in frames:
        assert len(grid) == ambient.SIZE
        assert all(len(row) == ambient.SIZE for row in grid)


@pytest.mark.parametrize("name", list(ambient.SCENES))
def test_frames_differ_so_something_moves(name):
    frames = ambient.frames(name)
    assert all(frames[i] != frames[i + 1] for i in range(ambient.FRAMES - 1))


@pytest.mark.parametrize("name", list(ambient.SCENES))
def test_draw_is_periodic_so_the_loop_is_seamless(name):
    draw = ambient.SCENES[name].draw
    assert draw(ambient.FRAMES) == draw(0)


def test_life_oscillators_repeat_after_eight_generations():
    generations = ambient.life_generations(ambient.FRAMES + 1)
    assert generations[ambient.FRAMES] == generations[0]
    assert len(set(map(frozenset, generations[: ambient.FRAMES]))) > 2


def test_life_shows_newborn_cells_white_in_every_frame():
    for step in range(ambient.FRAMES):
        assert any(WHITE in row for row in ambient.life(step))


def test_matrix_streams_return_to_the_start_after_a_loop():
    for stream in ambient.MATRIX_STREAMS:
        if stream:
            speed, period, trail, _ = stream
            assert (ambient.FRAMES * speed) % period == 0
            assert trail < period


def test_matrix_is_green_and_white():
    shown = {as_shown(rgb) for grid in ambient.frames("matrix") for row in grid for rgb in row}
    assert shown <= {(0, 0, 0), WHITE, as_shown(ambient.hue(120))}


def test_aquarium_fish_spacing_matches_one_column_a_frame():
    assert ambient.FISH_GAP == ambient.FRAMES


@pytest.mark.parametrize("name", ["fire", "tunnel", "aurora"])
def test_continuous_things_shade_through_many_hues(name):
    shown = {as_shown(rgb) for grid in ambient.frames(name) for row in grid for rgb in row}
    assert len(shown) >= 10
