"""epicycles: Fourier circles tracing pictures."""

import itertools
import random

from fairyctl.render import WHITE
from fairyctl.scenes import epicycles


def square(size=6):
    return {(x, y) for x in range(2, 2 + size) for y in range(3, 3 + size)}


def test_outline_walks_the_edge_only():
    path = epicycles.outline(square())
    assert len(path) == len(set(path)) == 20  # 6x6: the ring of 20, not the inside 16
    assert (4, 5) not in path


def test_outline_skips_holes_inside():
    shape = square() - {(4, 5), (5, 5)}
    assert set(epicycles.outline(shape)) == set(epicycles.outline(square()))


def test_resample_spaces_points_evenly():
    points = epicycles.resample([(0, 0), (4, 0), (4, 4), (0, 4)], 16)
    assert len(points) == 16
    assert all(abs(abs(b - a) - 1) < 1e-9 for a, b in itertools.pairwise(points))


def test_circles_rebuild_the_shape():
    samples = epicycles.resample(epicycles.outline(square()), epicycles.EPICYCLE_POINTS)
    terms = epicycles.circles(samples)
    n = len(samples)
    import cmath

    for k in range(0, n, 10):
        z = sum(c * cmath.exp(2j * cmath.pi * s * k / n) for s, c in terms)
        assert abs(z - samples[k]) < 0.6


def test_pictures_are_the_library_and_the_tree_and_snowman():
    assert len(epicycles.pictures()) >= 3


def test_trace_then_fill():
    frames = list(itertools.islice(epicycles.epicycles(random.Random(0)), 160))
    assert any(WHITE in row for row in frames[10])  # the joints
    assert sum(p != (0, 0, 0) for row in frames[-1] for p in row) > 60  # filled in
