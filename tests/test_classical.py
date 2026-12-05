"""classical: waves, orbits, a gas and light."""

import itertools
import math
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import classical as c

LOOPS = [c.pendulum_wave, c.standing, c.doppler, c.kepler, c.optics, c.rainbow, c.lens]


@pytest.mark.parametrize("draw", LOOPS)
def test_loops_loop_seamlessly(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))  # raises unless 20x20 of valid colours
    assert draw(0) == draw(c.LOOP)


def _lit_columns(grid):
    return {x for row in grid for x, p in enumerate(row) if p != OFF}


def test_pendulums_start_and_end_in_line_and_part_in_between():
    assert len(_lit_columns(c.pendulum_wave(0))) == 1
    assert len(_lit_columns(c.pendulum_wave(c.LOOP * 0.137))) > 5


def test_kepler_solves_keplers_equation():
    r, _ = c.orbit_position(0)
    assert r == pytest.approx(c.SEMI_MAJOR * (1 - c.ECCENTRICITY))
    r, angle = c.orbit_position(math.pi)
    assert r == pytest.approx(c.SEMI_MAJOR * (1 + c.ECCENTRICITY))
    assert abs(angle) == pytest.approx(math.pi)


def test_equal_times_sweep_equal_areas():
    def area(m0, m1, steps=2000):
        total = 0.0
        for i in range(steps):
            r0, a0 = c.orbit_position(m0 + (m1 - m0) * i / steps)
            r1, a1 = c.orbit_position(m0 + (m1 - m0) * (i + 1) / steps)
            total += r0 * r1 * math.sin((a1 - a0) % math.tau) / 2
        return total

    near, far = area(0, 0.5), area(math.pi - 0.25, math.pi + 0.25)
    assert near == pytest.approx(far, rel=1e-3)


def test_gas_collisions_keep_energy():
    rng = random.Random(3)
    pos = [[rng.uniform(1, 19), rng.uniform(1, 13)] for _ in range(30)]
    vel = [[rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)] for _ in range(30)]
    energy = sum(vx * vx + vy * vy for vx, vy in vel)
    for _ in range(200):
        c._gas_step(pos, vel, 0.5)
    assert sum(vx * vx + vy * vy for vx, vy in vel) == pytest.approx(energy)


def test_sand_gathers_on_the_still_lines():
    modes = list(c.CHLADNI_MODES)
    random.Random(2).shuffle(modes)  # as the scene does with the same seed
    n, m, sign = modes[0]
    *_, last = itertools.islice(c.chladni(random.Random(2)), 120)
    sand = [(x + 0.5, y + 0.5) for y, row in enumerate(last) for x, p in enumerate(row) if p != OFF]
    everywhere = [(x + 0.5, y + 0.5) for y in range(c.SIZE) for x in range(c.SIZE)]

    def moving(spots):
        return sum(abs(c._plate(n, m, sign, x / c.SIZE, y / c.SIZE)) for x, y in spots) / len(spots)

    # Lit pixels, not grains: a line packed with sand counts once, like a stray grain.
    assert moving(sand) < moving(everywhere) * 0.8


def test_critical_angle_for_glass():
    assert pytest.approx(41.8, abs=0.1) == c.CRITICAL


def test_real_water_sends_the_rainbow_back_at_42_degrees():
    red = max(c.rainbow_angle(h / 200, 1.331) for h in range(1, 200))
    violet = max(c.rainbow_angle(h / 200, 1.343) for h in range(1, 200))
    assert red == pytest.approx(42.4, abs=0.1)
    assert violet == pytest.approx(40.6, abs=0.1)


def test_twice_reflected_the_bow_is_at_51_degrees_with_its_colours_turned_over():
    red = min(abs(c.rainbow_angle(-h / 1000, 1.331, 2)) for h in range(1, 1000))
    violet = min(abs(c.rainbow_angle(-h / 1000, 1.343, 2)) for h in range(1, 1000))
    assert red == pytest.approx(50.4, abs=0.1)
    assert violet == pytest.approx(53.5, abs=0.1)  # violet outside, red inside


def test_the_rainbow_shows_each_order_with_its_number_and_a_bow():
    for order in range(1, c.ORDERS + 1):
        end = c.rainbow(c.LOOP * (order - 0.01) / c.ORDERS)
        digit = [row[c.SIZE - 4 : c.SIZE - 1] for row in end[c.SIZE - 6 : c.SIZE - 1]]
        assert any(WHITE in row for row in digit)
        edge = [*end[0], *end[-1], *(row[0] for row in end), *(row[-1] for row in end)]
        assert len(set(edge) - {OFF, WHITE}) >= 4  # a bow of several colours


def test_doppler_colours_the_pitch_higher_ahead_and_lower_behind():
    ahead, behind, side = (c.pitch_colour(0.5, a) for a in (1, -1, 0))
    assert ahead == c.render.hue(240)  # a whole octave up: blue
    assert behind != ahead and side == c.render.hue(-60)  # unchanged: magenta


def test_lens_equation():
    assert c.image_distance(8, 4) == pytest.approx(8)  # twice the focal length: same size
    assert c.image_distance(6, 4) > c.image_distance(9, 4)  # nearer object, further image
