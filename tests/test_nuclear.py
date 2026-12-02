"""nuclear: radioactive decay and a chain reaction."""

import itertools
import random

from fairyctl.scenes import nuclear


def _atoms(grid):
    return sum(p == nuclear.NUCLEUS for row in grid[: nuclear.ATOM_ROWS] for p in row)


def test_half_the_atoms_are_left_after_a_half_life():
    frames = list(itertools.islice(nuclear.decay(random.Random(5)), 2 * nuclear.HALF_LIFE))
    start = nuclear.SIZE * nuclear.ATOM_ROWS
    assert abs(_atoms(frames[nuclear.HALF_LIFE - 1]) / start - 0.5) < 0.08
    assert abs(_atoms(frames[2 * nuclear.HALF_LIFE - 1]) / start - 0.25) < 0.08


def _splits(density, runs=30):
    total = 0
    for seed in range(runs):
        *_, last = nuclear._chain_run(random.Random(seed), density)
        total += sum(p == nuclear.PRODUCTS for row in last for p in row)
    return total / runs


def test_chain_reaction_fizzles_when_sparse_and_runs_away_when_dense():
    sparse, dense = nuclear.DENSITIES
    assert _splits(sparse) < 5
    assert _splits(dense) > 80
