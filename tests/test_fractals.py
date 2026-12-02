"""fractals: Julia sets, Newton's fractal and the chaos game."""

import itertools
import random

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import fractals as f


def test_julia_set_inside_is_dark_and_its_edge_coloured():
    grid = f.julia_frame(complex(-0.75, 0))  # San Marco, symmetric about the middle
    assert grid[10][10] == OFF  # inside: the orbit stays bounded
    assert grid == [row[::-1] for row in grid]  # c is real: a mirror image left to right
    assert any(p != OFF for row in grid for p in row)


def test_julia_pauses_on_each_famous_set_then_glides():
    at = f.julia(random.Random(1))
    frames = [at(step) for step in range(f.JULIA_PAUSE + 10)]
    assert all(g is frames[0] for g in frames[: f.JULIA_PAUSE])  # drawn once
    assert frames[f.JULIA_PAUSE + 9] != frames[0]
    assert at(f.JULIA_PAUSE + 20.5) not in (at(f.JULIA_PAUSE + 20), at(f.JULIA_PAUSE + 21))


def test_newton_converges_to_the_nearest_root_near_each_root():
    roots = (1 + 0j, complex(-0.5, 0.866), complex(-0.5, -0.866))
    grid = f.newton_frame(roots)
    # A guess close to each root ends there, in that root's colour (or the root itself).
    colours = []
    for root in roots:
        x = round(root.real * f.SIZE / f.NEWTON_WIDTH + 9.5 + 1)
        y = round(root.imag * f.SIZE / f.NEWTON_WIDTH + 9.5)
        colours.append(grid[y][x])
    assert len(set(colours)) == 3 and WHITE not in colours


def test_newton_marks_the_roots_in_white():
    roots = f.newton_roots(0.0)
    assert sum(row.count(WHITE) for row in f.newton_frame(roots)) == 3


@pytest.mark.parametrize("game", f.GAMES, ids=lambda g: g[0])
def test_chaos_games_stay_inside_the_picture(game):
    _, corners, share = game
    rng = random.Random(2)
    z = complex(5, 5)
    for _ in range(2000):
        z += (rng.choice(corners) - z) * share
        assert 0 <= round(z.real) < f.SIZE and 0 <= round(z.imag) < f.SIZE


def test_chaos_game_draws_a_sierpinski_triangle_with_a_hole():
    rng = random.Random(3)
    frames = list(itertools.islice(f.chaos_game(rng), f.CHAOS_FRAMES + f.CHAOS_HOLD))
    final = frames[-1]
    lit = sum(p != OFF for row in final for p in row)
    assert 60 < lit < 400 - 60  # a fractal: neither empty nor full
    assert final == frames[-2]  # held to admire


def test_escape_time_is_smooth_and_none_inside():
    assert f.escape_time(0j, 0j, 50) is None  # z stays at 0
    near = [f.escape_time(0j, complex(0.3 + k * 1e-4, 0), 200) for k in range(5)]
    assert all(n is not None for n in near)
    steps = [b - a for a, b in zip(near, near[1:], strict=False)]
    assert all(0 < -s < 1 for s in steps)  # moving out, it falls a little at a time


def test_cycle_goes_round_the_wheel():
    assert f.cycle(230, 30, 0) == f.hue(230)
    assert f.cycle(230, 30, 5) == f.hue(20)  # 380 degrees
    assert f.cycle(0, 12, 1.5) == f.hue(18)


def test_julia_shows_many_shades():
    grid = f.julia_frame(complex(-0.123, 0.745))  # the rabbit
    assert len({p for row in grid for p in row}) > 10


def test_newton_steps_count_smoothly():
    # Landing just under the limit is a whole step more than landing at its square,
    # which is where the step before would have landed: no jump in between.
    assert f.newton_steps(3, f.NEWTON_CLOSE * 0.999) == pytest.approx(4, abs=0.01)
    assert f.newton_steps(3, f.NEWTON_CLOSE**2) == pytest.approx(3)
    assert 3 < f.newton_steps(3, f.NEWTON_CLOSE**1.5) < 4
