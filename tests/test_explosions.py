"""explosions: every nuclear explosion, 1945 to 2017."""

import collections

from fairyctl.render import RED, WHITE, as_shown
from fairyctl.scenes import earthview, explosions, explosions_data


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
