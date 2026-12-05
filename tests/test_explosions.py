"""explosions: every nuclear explosion, 1945 to 2017."""

import collections
import itertools
import random

from fairyctl.render import RED, WHITE, as_shown
from fairyctl.scenes import earthview, explosions, explosions_data
from fairyctl.scenes.knobs import Settings


def test_the_list_runs_from_trinity_to_north_koreas_last():
    first, last = explosions_data.EXPLOSIONS[0], explosions_data.EXPLOSIONS[-1]
    assert first[0] == 19450716 and last[0] == 20170903
    assert len(explosions_data.EXPLOSIONS) == 2057
    assert sum(1 for e in explosions_data.EXPLOSIONS if e[5]) == 2  # Hiroshima, Nagasaki
    per_year = collections.Counter(int(e[0]) for e in explosions.EVENTS)
    assert max(per_year, key=per_year.get) == 1962


def test_hiroshima_flashes_and_rings_red():
    hiroshima = next(e for e in explosions.EVENTS if e[5])
    x, y = earthview.flat().pixel(hiroshima[1], hiroshima[2])
    grid = explosions.draw(hiroshima[0] + 0.01)
    assert grid[y][x] == WHITE and RED in grid[y - 2] + grid[y + 2] + grid[y - 1]


def test_test_sites_keep_their_countrys_colour_and_the_bar_counts_the_year():
    grid = explosions.draw(1962.99)
    nevada = earthview.flat().pixel(37.1, -116.0)
    assert grid[nevada[1]][nevada[0]] in (explosions.COLOURS[0], WHITE)
    lit = sum(1 for p in grid[earthview.MAP_ROWS] if as_shown(p) == as_shown(explosions.BAR))
    assert lit == 178 // explosions.PER_PIXEL


def test_it_opens_on_the_summer_of_1945_slowly_from_trinity_to_nagasaki():
    slow = explosions.opening()
    assert slow[0][1] == "14.7" and slow[-1][1] == "11.8"
    grids = list(itertools.islice(explosions.frames(random.Random(), Settings(flat=1)), len(slow)))
    trinity = earthview.flat().pixel(32.54, -105.57)
    flashing = [i for i, g in enumerate(grids) if g[trinity[1]][trinity[0]] == WHITE]
    assert len(flashing) == explosions.OPENING_FLASH  # three days, not a blink
    war = [i for i, g in enumerate(grids) if any(RED in row for row in g[: earthview.MAP_ROWS])]
    assert len(war) == 2 * explosions.OPENING_FLASH  # Hiroshima, then Nagasaki


def test_rings_are_round():
    grid = earthview.plain(earthview.flat())
    earthview.ring(grid, earthview.flat(), 10, 7, 1, WHITE)
    lit = {(x, y) for y in range(20) for x in range(20) if grid[y][x] == WHITE}
    assert lit == {(9, 7), (11, 7), (10, 6), (10, 8)}
