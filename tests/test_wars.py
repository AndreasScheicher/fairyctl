"""wars: the major wars since 1914."""

import random

from fairyctl.render import WHITE
from fairyctl.scenes import earthview, wars


def test_every_war_has_places_and_sensible_years():
    for war in wars.WARS:
        for front in war.fronts:
            assert front.places and wars.FIRST_YEAR - 10 <= front.start <= wars.END_YEAR
            assert front.end is None or front.start <= front.end <= wars.END_YEAR


def test_the_world_wars_are_on_in_their_years_only():
    names = {w.name for w in wars.active(1916)} | {w.name for w in wars.active(1943)}
    assert {"World War I", "World War II"} <= names
    assert not any(w.name.startswith("World War") for w in wars.active(1930))
    assert len(wars.active(1991)) < 20  # the bar has room


def test_a_new_war_flashes_white_then_burns():
    korea = earthview.flat().pixel(38.0, 127.5)
    grid = wars.draw(1950.0, earthview.flat(), random.Random(1))
    assert grid[korea[1]][korea[0]] == WHITE
    grid = wars.draw(1951.5, earthview.flat(), random.Random(1))
    assert grid[korea[1]][korea[0]] in wars.FIRE
    grid = wars.draw(1960.5, earthview.flat(), random.Random(1))
    assert grid[korea[1]][korea[0]] not in (*wars.FIRE, WHITE)
