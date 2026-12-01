"""extras: the orrery, sorting algorithms and snowfall."""

import itertools
import random
from datetime import UTC, datetime

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import extras


def test_planets_at_a_known_date():
    # At the March equinox the Sun is at longitude 0 seen from the Earth, so the
    # Earth is at 180 seen from the Sun.
    earth = extras.longitudes(datetime(2026, 3, 20, 15, tzinfo=UTC))[2]
    assert abs(earth - 180) < 3  # circles for orbits: good to a few degrees


def test_orrery_starts_on_today_then_runs():
    when = datetime(2026, 12, 1, tzinfo=UTC)
    frames = list(itertools.islice(extras.orrery(None, lambda: when), extras.ORRERY_TODAY + 5))
    assert frames[0] == frames[extras.ORRERY_TODAY - 1] == extras.orrery_frame(when)
    assert frames[-1] != frames[0]
    assert sum(p != OFF for row in frames[0] for p in row) == 4 + len(extras.PLANETS)


@pytest.mark.parametrize("sort", extras.SORTS)
def test_every_sort_sorts(sort):
    bars = list(range(1, 21))
    random.Random(4).shuffle(bars)
    steps = list(sort(bars))
    final, looking = steps[-1]
    assert final == list(range(1, 21)) and looking == ()
    assert all(len(state) == 20 for state, _ in steps)


def test_quicksort_and_merge_sort_take_fewer_steps_than_bubble_sort():
    bars = list(range(1, 21))
    random.Random(1).shuffle(bars)
    counts = {sort.__name__: sum(1 for _ in sort(bars)) for sort in extras.SORTS}
    assert counts["quicksort"] < counts["bubble_sort"]
    assert counts["merge_sort"] < counts["bubble_sort"]


def test_snow_settles_and_thaws():
    frames = list(itertools.islice(extras.snowfall(random.Random(2)), 1500))
    ground = [sum(row[x] == WHITE for row in g[12:18] for x in (0, 1)) for g in frames]
    assert max(ground) > 1  # snow piles up beside the houses
    assert max(ground[-200:]) <= 2 * (extras.SNOW_LIMIT + 1)


def test_countdown_to_christmas():
    when = datetime(2026, 12, 1, 21, 48, 30, tzinfo=UTC)
    left = extras.until_christmas(when)
    assert (left.days, left.seconds // 60) == (23, 131)
    assert extras.until_christmas(datetime(2026, 12, 25, 10, tzinfo=UTC)).total_seconds() == 0
    assert extras.until_christmas(datetime(2026, 12, 27, tzinfo=UTC)).days == 363


def test_countdown_shows_a_tree_on_christmas_day():
    day = next(extras.countdown(None, lambda: datetime(2026, 12, 25, 9, tzinfo=UTC)))
    assert sum(row.count(extras.hue(120)) for row in day) > 30


def test_fourier_terms_rebuild_the_shape():
    import cmath
    import math

    shape, _ = extras.SHAPES[0]
    terms = extras.fourier_terms(shape)
    for t in (0.3, 1.7, 4.0):
        drawn = sum(c * cmath.exp(1j * speed * t) for speed, c in terms)
        assert abs(drawn - shape(t)) < 0.05
    assert abs(terms[0][1]) >= abs(terms[-1][1])
    assert math.isclose(len(terms), extras.FOURIER_TERMS)


def test_mandelbrot_inside_is_black_and_outside_coloured():
    grid = extras.mandelbrot_frame(3.0, complex(-0.5, 0))
    assert grid[10][10] == OFF  # the main cardioid
    assert grid[0][0] != OFF  # far outside escapes at once
