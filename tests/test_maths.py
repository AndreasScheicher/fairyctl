"""maths: series, chance, curves, a tesseract and number theory."""

import itertools
import math
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import maths as m


@pytest.mark.parametrize("draw", [m.fourier_series, m.hilbert, m.tesseract])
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
    inside = sum(p == m.INSIDE for row in last for p in row)
    outside = sum(p == m.OUTSIDE for row in last for p in row)
    assert inside > 2.5 * outside  # pi / 4 of the square, less the box for the digits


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
