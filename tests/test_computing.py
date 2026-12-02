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


def test_dijkstra_settles_cells_at_their_cheapest_cost():
    land = c.terrain(random.Random(4))
    costs = {cell: cost for cell, cost, _ in c.dijkstra_order(land)}
    assert len(costs) == c.SIZE * c.SIZE
    # Every cell's cost is as cheap as getting to any neighbour and stepping in.
    for (x, y), cost in costs.items():
        if (x, y) == (0, 0):
            continue
        step = c.TERRAIN_COSTS[land[y][x]]
        neighbours = [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
        assert cost == min(costs[n] + step for n in neighbours if n in costs)


def test_dijkstra_scene_draws_valid_pictures():
    for frame in itertools.islice(c.dijkstra(random.Random(2)), 0, 400, 7):
        curtain.pixel_bytes(frame)


@pytest.mark.parametrize(("start", "end"), [((0, 0), (19, 7)), ((5, 18), (2, 1)), ((3, 3), (3, 3))])
def test_bresenham_steps_one_pixel_at_a_time_from_end_to_end(start, end):
    pixels = c.bresenham(start, end)
    assert pixels[0] == start and pixels[-1] == end
    assert len(pixels) == max(abs(end[0] - start[0]), abs(end[1] - start[1])) + 1
    assert all(
        max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1
        for a, b in zip(pixels, pixels[1:], strict=False)
    )


def test_midpoint_circle_stays_within_half_a_pixel_of_the_circle():
    for radius in (3, 6, 9):
        for mirrored in c.midpoint_circle(radius):
            assert len(set(mirrored)) <= 8
            for x, y in mirrored:
                assert abs((x * x + y * y) ** 0.5 - radius) < 0.6


def test_hash_spreads_keys_over_every_bucket():
    counts = [0] * c.SIZE
    for key in range(10_000):
        counts[c.bucket(key)] += 1
    assert min(counts) > 400 and max(counts) < 600


def test_bloom_filter_never_forgets_and_sometimes_imagines():
    rng = random.Random(5)
    bits = [False] * c.BLOOM_BITS
    items = [rng.randrange(10**9) for _ in range(c.BLOOM_ITEMS)]
    for item in items:
        for b in c.bloom_bits(item):
            bits[b] = True
    assert all(all(bits[b] for b in c.bloom_bits(item)) for item in items)  # no false "no"
    others = [rng.randrange(10**9) for _ in range(2000)]
    fooled = sum(all(bits[b] for b in c.bloom_bits(item)) for item in others) / len(others)
    assert 0.2 < fooled < 0.6  # about (1 - e^(-kn/m))^k = 0.39


@pytest.mark.parametrize("scene", [c.lines_and_circles, c.hash_table, c.bloom])
def test_cs_scenes_draw_valid_pictures(scene):
    for frame in itertools.islice(scene(random.Random(1)), 0, 600, 11):
        curtain.pixel_bytes(frame)
