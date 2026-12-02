"""computing: mazes, a binary adder, busy beavers, boids and Hanoi."""

import itertools
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF
from fairyctl.scenes import computing as c


def _maze(seed):
    *_, (passages, _) = c.carve(random.Random(seed))
    return passages


def test_carving_makes_a_perfect_maze():
    passages = _maze(1)
    assert len(passages) == c.MAZE * c.MAZE - 1  # a tree: every cell, no loops
    reached, todo = {(0, 0)}, [(0, 0)]
    while todo:
        for n in c._neighbours(todo.pop(), passages):
            if n not in reached:
                reached.add(n)
                todo.append(n)
    assert len(reached) == c.MAZE * c.MAZE


def test_a_star_looks_at_fewer_cells_than_breadth_first():
    goal = (c.MAZE - 1, c.MAZE - 1)
    bfs = astar = 0
    for seed in range(20):
        passages = _maze(seed)
        explored = [cell for cell, _ in c.search(passages, goal, guided=False)]
        assert explored[-1] == goal
        bfs += len(explored)
        astar += len(list(c.search(passages, goal, guided=True)))
    assert astar < bfs


def _read(grid, top, count):
    return sum(1 << bit for bit in range(count) if grid[top][c._column(bit)] != OFF)


def test_the_adder_adds():
    frames = list(itertools.islice(c.adder(random.Random(4)), 200))
    last = frames[2 * c.INTRO + (c.BITS + 1) * c.FRAMES_PER_BIT]
    a, b = _read(last, c.A_ROW, c.BITS), _read(last, c.B_ROW, c.BITS)
    assert _read(last, c.SUM_ROW, c.BITS + 1) == a + b


@pytest.mark.parametrize(("machine", "steps", "ones"), [(0, 6, 4), (1, 21, 5), (2, 107, 13)])
def test_busy_beavers_run_as_long_as_known(machine, steps, ones):
    history = c.run_machine(c.BEAVERS[machine])
    tape, _, state = history[-1]
    assert len(history) - 1 == steps
    assert sum(tape.values()) == ones
    assert state == "H"


def test_boids_keep_their_numbers():
    for grid in itertools.islice(c.boids(random.Random(2)), 100):
        curtain.pixel_bytes(grid)
        assert sum(p != OFF for row in grid for p in row) <= c.BIRDS + 2


def test_hanoi_never_puts_a_disc_on_a_smaller_one():
    moves = c.hanoi_moves(c.DISCS, 0, 2)
    assert len(moves) == 2**c.DISCS - 1
    pegs = [list(range(c.DISCS, 0, -1)), [], []]
    for start, end in moves:
        disc = pegs[start].pop()
        assert not pegs[end] or pegs[end][-1] > disc
        pegs[end].append(disc)
    assert pegs[2] == list(range(c.DISCS, 0, -1))


def test_hanoi_loops_there_and_back():
    assert c.hanoi(0) == c.hanoi(c.LOOP)
    curtain.pixel_bytes(c.hanoi(3.3))
