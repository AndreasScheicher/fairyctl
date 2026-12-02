"""chaos: the Burning Ship, the logistic map and Clifford attractors."""

import itertools
import random

import pytest

from fairyctl.render import OFF
from fairyctl.scenes import chaos


def test_burning_ship_hull_stays_and_far_points_escape():
    assert chaos.ship_escape(complex(-1.5, -0.01)) is None  # on the mast: bounded
    assert chaos.ship_escape(complex(1.5, 1.5)) < 3


def test_burning_ship_frame_has_dark_ship_and_fire():
    grid = chaos.ship_frame(complex(-1.762, -0.028), 0.1)
    colours = {p for row in grid for p in row}
    assert OFF in colours and len(colours) > 10  # fine shading, not a few bands


@pytest.mark.parametrize(("r", "settled"), [(2.9, True), (3.2, True), (3.5, True), (3.9, False)])
def test_lyapunov_exponent_tells_cycles_from_chaos(r, settled):
    assert (chaos.lyapunov_exponent([r]) < 0) == settled


@pytest.mark.parametrize(("r", "period"), [(2.9, 1), (3.2, 2), (3.5, 4), (3.83, 3)])
def test_logistic_orbit_settles_into_its_period(r, period):
    points = chaos.orbit(r)
    assert len({round(x, 6) for x in points}) == period


def test_bifurcation_draws_column_by_column():
    count = chaos.BIFURCATION_COLUMN * 5
    frames = list(itertools.islice(chaos.bifurcation(random.Random(1)), count))
    lit = [{x for row in grid for x, p in enumerate(row) if p != OFF} for grid in frames]
    assert max(lit[-1]) == 4 and lit[0] == {0}


def test_lyapunov_fractal_wipes_in_from_the_top():
    frames = list(itertools.islice(chaos.lyapunov(random.Random(1)), 3))
    assert any(p != OFF for row in frames[1][:2] for p in row)
    assert all(p == OFF for row in frames[1][2:] for p in row)


def test_clifford_points_stay_within_reach():
    params = chaos.CLIFFORD_BASE
    x = y = 0.1
    for _ in range(1000):
        x, y = chaos.clifford_rule(params, x, y)
        assert abs(x) <= 1 + abs(params[2]) and abs(y) <= 1 + abs(params[3])


def test_clifford_glows_on_part_of_the_picture():
    grid = list(itertools.islice(chaos.clifford(random.Random(2)), 40))[-1]
    lit = sum(p != OFF for row in grid for p in row)
    assert 30 < lit < 380
