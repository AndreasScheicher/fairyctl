"""maths: series, chance, curves, a tesseract and number theory."""

import itertools
import math
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import maths as m


@pytest.mark.parametrize("draw", [m.fourier_series, m.hilbert, m.tesseract, m.pythagoras, m.peano])
def test_loops_draw_valid_pictures_and_close(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))
    assert draw(0) == draw(m.LOOP)


@pytest.mark.parametrize("order", [1, 2, 3, 4])
def test_hilbert_curve_visits_every_cell_once_in_unit_steps(order):
    cells = [m.hilbert_point(order, d) for d in range(4**order)]
    assert len(set(cells)) == 4**order
    for (x0, y0), (x1, y1) in itertools.pairwise(cells):
        assert abs(x0 - x1) + abs(y0 - y1) == 1


def test_galton_board_piles_up_highest_in_the_middle():
    frames = itertools.islice(m.galton(random.Random(1)), m.BALLS * m.DROP_EVERY + 20)
    *_, last = frames
    heights = [sum(row[x] != OFF for row in last[m.BIN_TOP :]) for x in range(0, m.SIZE, 2)]
    assert max(heights[3:7]) > 2 * max(heights[0], heights[-1], 1)


def test_monte_carlo_hits_the_quarter_circle_in_proportion():
    *_, last = itertools.islice(m.monte_carlo(random.Random(3)), m.THROWS)
    greens = {m.dart_colour(True, n) for n in range(1, 40)}
    blues = {m.dart_colour(False, n) for n in range(1, 40)}
    assert not greens & blues
    inside = sum(p in greens for row in last for p in row)
    outside = sum(p in blues for row in last for p in row)
    assert inside > 2 * outside  # pi / 4 of the square, less the box for the digits in it
    assert len({p for row in last for p in row} & greens) >= 5  # shaded by darts per pixel
    corner = [row[:4] for row in last[-6:-1]]
    assert any(m.WHITE in row for row in corner)  # the estimate, bottom left


def test_the_sieve_leaves_exactly_the_primes():
    frames = itertools.islice(m.sieve(random.Random()), 130)  # done, showing the primes
    *_, last = frames
    primes = {n for n in range(2, 401) if all(n % d for d in range(2, math.isqrt(n) + 1))}
    left = {
        y * m.SIZE + x + 1 for y, row in enumerate(last) for x, p in enumerate(row) if p == WHITE
    }
    assert left == primes


def test_collatz_27():
    steps = m.collatz_steps(27)
    assert len(steps) == 112 and max(steps) == 9232 and steps[-1] == 1


def test_pascal_mod_2_is_sierpinski():
    *_, done = itertools.islice(m.pascal(random.Random()), m.SIZE)
    for row in range(m.SIZE):
        for j in range(m.SIZE):
            odd = j <= row and (j & row) == j  # Lucas' theorem
            assert (done[row][j] != OFF) == odd


def test_pythagoras_leaves_equal_areas_both_ways():
    first = m.pythagoras(0)
    second = m.pythagoras(m.LOOP * 6 / m.PYTHAGORAS_STEPS)  # at rest the other way
    c_squared = sum(p == m.HYPOTENUSE for row in first for p in row)
    a_squared = sum(p == m.SQUARE_A for row in second for p in row)
    b_squared = sum(p == m.SQUARE_B for row in second for p in row)
    assert (a_squared, b_squared) == (m.LEG_A**2, m.LEG_B**2)
    assert abs(c_squared - (m.LEG_A**2 + m.LEG_B**2)) <= 6  # a tilted square in pixels


@pytest.mark.parametrize("order", [1, 2])
def test_peano_curve_visits_every_cell_by_single_steps(order):
    points = m.peano_points(order)
    side = 3**order
    assert sorted(points) == [(x, y) for x in range(side) for y in range(side)]
    assert all(
        abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(points, points[1:], strict=False)
    )
    assert points[0] == (0, 0) and points[-1] == (side - 1, side - 1)  # corner to corner
