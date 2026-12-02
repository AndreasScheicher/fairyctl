"""galaxy: the Milky Way from above."""

import math
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import galaxy as g


def test_the_sun_sits_between_sagittarius_and_perseus():
    radii = [at_sun for at_sun, _, _ in g.ARMS]
    assert max(r for r in radii if r < g.SUN_RADIUS) == pytest.approx(7.0)
    assert min(r for r in radii if r > g.SUN_RADIUS) == pytest.approx(10.06)
    assert g.arm(g.SUN_RADIUS, 0.0) == g.LOCAL  # in the Local arm


def test_the_four_arms_repeat_every_quarter_turn_outwards():
    # Neighbouring arms on a line from the centre are a quarter turn of a log spiral
    # with a 13 degree pitch apart: e^(pi/2 tan 13).
    radii = [at_sun for at_sun, _, _ in g.ARMS]
    step = math.exp(math.pi / 2 * math.tan(g.PITCH))
    for inner, outer in zip(radii, radii[1:], strict=False):
        assert outer / inner == pytest.approx(step, rel=0.01)


def test_the_major_arms_meet_the_ends_of_the_bar():
    # Measured separately, the arms and the bar fit together: 4.4 kpc out, a little
    # inside the bar's tips, each major arm passes one of the bar's ends.
    ends = (-g.BAR_ANGLE, math.pi - g.BAR_ANGLE)
    for at_sun, _, kind in g.ARMS:
        if kind == g.MAJOR:
            angle = math.log(4.4 / at_sun) / math.tan(g.PITCH)
            assert min(abs(g._wrap(angle - end)) for end in ends) < math.radians(3)


def test_inner_stars_lap_the_outer_ones_and_the_arms_turn_slower_still():
    inner, sun = g._angle_at(4.0, 100), g._angle_at(g.SUN_RADIUS, 100)
    assert inner == pytest.approx(sun * g.SUN_RADIUS / 4.0)
    assert g._pattern_angle(100) < sun  # the Sun overtakes the arms


def test_a_galactic_year_takes_about_225_million_years():
    steps = math.tau / g._angle_at(g.SUN_RADIUS, 1)
    assert steps * g.MYR_PER_STEP == pytest.approx(225, rel=0.05)


def test_the_timeline_draws_valid_pictures_and_keeps_its_seed():
    at = g.milky_way(random.Random(1))
    for step in (0, 0.5, 17, 900):
        curtain.pixel_bytes(at(step))
    assert at(40) == g.milky_way(random.Random(1))(40)
    assert at(0)[10][10] == g.CENTRE_COLOUR
