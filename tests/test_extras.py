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
