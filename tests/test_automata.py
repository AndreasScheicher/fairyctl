"""automata: Wolfram's rules, Langton's ant and Ulam's spiral."""

import itertools
import random

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import automata


def test_rule_90_draws_pascals_triangle_mod_2():
    cells = [0] * 21
    cells[10] = 1
    rows = [cells]
    for _ in range(4):
        rows.append(automata.step_rule(90, rows[-1]))
    assert rows[1][9:12] == [1, 0, 1]
    assert rows[2][8:13] == [1, 0, 0, 0, 1]
    assert rows[3][7:14] == [1, 0, 1, 0, 1, 0, 1]


def test_rule_30_grows_its_famous_left_edge():
    cells = [0] * 41
    cells[20] = 1
    for _ in range(10):
        cells = automata.step_rule(30, cells)
    assert cells[10] == 1 and not any(cells[:10])


def test_wolfram_writes_a_row_at_a_time_with_a_gap_ahead():
    frames = list(itertools.islice(automata.wolfram(random.Random(1)), 6))
    assert all(p == OFF for p in frames[-1][4])  # the dark row just ahead of row 3


def test_ant_builds_a_highway_after_its_chaos():
    board = [[0] * 200 for _ in range(200)]
    x = y = 100
    heading = 0
    for _ in range(11000):
        x, y, heading = automata.ant_walk(board, x, y, heading)
    start = (x, y)
    for _ in range(104 * 5):  # the highway repeats every 104 steps, moving 2 cells
        x, y, heading = automata.ant_walk(board, x, y, heading)
    assert abs(x - start[0]) == 10 and abs(y - start[1]) == 10


def test_ant_is_drawn_in_white():
    grid = next(automata.ant(random.Random(1)))
    assert sum(row.count(WHITE) for row in grid) == 1


def test_spiral_visits_every_pixel_once():
    assert len(automata.SPIRAL) == len(set(automata.SPIRAL)) == 400


def test_primes():
    assert [n for n in range(30) if automata.is_prime(n)] == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]


def test_ulam_from_41_lights_eulers_diagonal():
    # n^2 + n + 41 for n = 0..: the numbers at spiral steps n^2 + n, along a diagonal.
    lit = []
    for n in range(8):
        x, y = automata.SPIRAL[n * n + n]
        lit.append((x, y))
    diagonal = {x - y for x, y in lit} | {x + y for x, y in lit}
    assert len({x - y for x, y in lit}) == 1 or len({x + y for x, y in lit}) == 1, diagonal
    assert all(automata.is_prime(n * n + n + 41) for n in range(40))
