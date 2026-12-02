"""growth: L-systems, Barnsley's fern, the Apollonian gasket and a snowflake."""

import itertools
import math
import random

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import growth


def test_rewrite_applies_every_rule_at_once():
    system = growth.SYSTEMS["dragon"]
    assert growth.rewrite(system, 1) == "FX+YF+"
    assert growth.rewrite(system, 2) == "FX+YF++-FX-YF+"


def test_fir_branches_are_longest_at_the_bottom():
    system = growth.SYSTEMS["fir"]
    lines = growth.strokes(system, growth.rewrite(system, 6))
    tips = [b for _, b, _ in lines]
    top = max(p.imag for p in tips)

    def reach(low, high):  # how far out the branch tips reach between two heights
        return max(abs(p.real) for p in tips if low * top <= p.imag < high * top)

    assert reach(0, 1 / 3) > reach(1 / 3, 2 / 3) > reach(2 / 3, 1.01)


@pytest.mark.parametrize("name", list(growth.SYSTEMS))
def test_systems_fit_the_picture(name):
    system = growth.SYSTEMS[name]
    for a, b, _ in growth.fit(growth.strokes(system, growth.rewrite(system, system.generations))):
        for p in (a, b):
            assert -0.5 <= p.real <= 19.5 and -0.5 <= p.imag <= 19.5


def test_fern_stands_on_the_bottom_and_reaches_the_top():
    grid = growth.fern_frame(0.0)
    assert any(p != OFF for p in grid[19]) and any(p != OFF for p in grid[1])


def test_fern_sways():
    assert growth.fern_frame(0.0) != growth.fern_frame(growth.FERN_SWAY)


def _touch(a, b, outer=False):
    (ka, za), (kb, zb) = a, b
    gap = abs(1 / ka + 1 / kb) if not outer else abs(1 / ka) - abs(1 / kb)
    return math.isclose(abs(za - zb), abs(gap), rel_tol=1e-6, abs_tol=1e-6)


@pytest.mark.parametrize("inner", growth.GASKETS)
def test_gasket_circles_sit_inside_and_never_overlap(inner):
    circles = growth.gasket(inner)
    assert len(circles) > 15
    centre = complex(9.5, 9.5)
    for k, z in circles:
        assert abs(z - centre) + 1 / k <= growth.GASKET_RADIUS + 1e-6
    for (k1, z1), (k2, z2) in itertools.combinations(circles, 2):
        assert abs(z1 - z2) >= 1 / k1 + 1 / k2 - 1e-6


def test_descartes_finds_the_circle_in_the_gap():
    outer = (-1.0, 0j)
    left, right = (2.0, complex(-0.5, 0)), (2.0, complex(0.5, 0))
    k, z = growth._fourth(outer, left, right)
    assert k == pytest.approx(3) and abs(z.imag) == pytest.approx(2 / 3)


def test_snowflake_grows_with_sixfold_symmetry():
    water, frozen = next(itertools.islice(growth.reiter(0.4, 0.002), 300, None))
    assert len(frozen) > 7
    for q, r in frozen:  # turning a hexagonal cell 60 degrees: (q, r) -> (-r, q + r)
        assert (-r, q + r) in frozen
    assert all(water[cell] >= 1 for cell in frozen)


def test_snowflake_heart_is_white():
    frames = itertools.islice(growth.snowflake(random.Random(1)), 30)
    assert any(WHITE in row for grid in frames for row in grid)
