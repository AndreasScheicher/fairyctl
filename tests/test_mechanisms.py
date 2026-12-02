"""mechanisms: gears, escapement, Geneva drive, linkages, a generator, a motor and a
differential."""

import math

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import mechanisms as m

DRAWINGS = [
    m.gears,
    m.escapement,
    m.geneva,
    m.peaucellier,
    m.jansen,
    m.generator,
    m.dc_motor,
    m.differential,
]


@pytest.mark.parametrize("draw", DRAWINGS)
def test_mechanisms_loop_seamlessly(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))  # raises unless 20x20 of valid colours
    assert draw(0) == draw(m.LOOP)
    assert draw(0) != draw(m.LOOP / 5)


def test_circles_meet_where_both_bars_reach():
    for point in m.circles_meet((0, 0), 5, (6, 1), 4):
        assert math.dist(point, (0, 0)) == pytest.approx(5)
        assert math.dist(point, (6, 1)) == pytest.approx(4)


def test_planet_carrier_turns_at_sun_over_sun_plus_ring():
    sun, planet = m.planet_angles(30)
    assert sun == pytest.approx(30 * (m.SUN_TEETH + m.RING_TEETH) / m.SUN_TEETH)
    # Rolling inside the held ring without slipping: the teeth that pass the
    # contact with the ring are the same number on the planet and on the ring.
    assert (planet - 30) * m.PLANET_TEETH == pytest.approx(-30 * m.RING_TEETH)


def test_geneva_wheel_steps_a_quarter_turn_each_turn_and_rests_between():
    assert m.geneva_angle(0.1) == m.geneva_angle(0.2)  # resting
    assert m.geneva_angle(1.1) == pytest.approx(m.geneva_angle(0.1) - 90)
    steps = [m.geneva_angle(i / 400) for i in range(400)]
    assert max(abs(a - b) for a, b in zip(steps, steps[1:], strict=False)) < 5  # no jumps


def test_peaucellier_draws_a_straight_line():
    xs = [m.peaucellier_joints(swing)["p"][0] for swing in range(-50, 51, 5)]
    assert max(xs) - min(xs) < 1e-9
    ys = [m.peaucellier_joints(swing)["p"][1] for swing in (-50, 50)]
    assert abs(ys[0] - ys[1]) > 10  # while it moves a long way along it


def test_jansen_bars_keep_their_lengths_and_the_foot_walks_flat():
    lengths: dict = {}
    heights = []
    for crank in range(0, 360, 10):
        joints = m.jansen_joints(crank)
        for bar in m.JANSEN_BARS:
            lengths.setdefault(bar, []).append(math.dist(*(joints[j] for j in bar)))
        heights.append(joints["foot"][1])
    for values in lengths.values():
        assert max(values) - min(values) < 1e-6
    ground = sorted(heights)[: len(heights) // 3]  # a third of the turn on the ground
    assert max(ground) - min(ground) < 3  # in Jansen's units: almost flat
    assert max(heights) - min(heights) > 15  # and it lifts clear the rest of the time


def test_differential_gives_the_outer_wheel_more_and_evens_out_each_loop():
    left, right = m._wheel_stripes(0.25)  # through the left bend
    assert right > left
    assert sum(m._wheel_stripes(0.25)) / 2 == pytest.approx(m.DISTANCE * 0.25)
    left, right = m._wheel_stripes(1.0)
    assert left == pytest.approx(right) == pytest.approx(m.DISTANCE)
