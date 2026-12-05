"""planets: the other planets turning, from real maps."""

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import planet_maps, planets

DRAWINGS = [
    planets.mercury,
    planets.venus,
    planets.mars,
    planets.jupiter,
    planets.saturn,
    planets.uranus,
    planets.neptune,
]


@pytest.mark.parametrize("draw", DRAWINGS)
def test_planets_turn_and_loop_seamlessly(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))  # raises unless 20x20 of valid colours
    assert draw(0) == draw(planets.LOOP)


def test_every_map_is_whole_and_every_kind_has_a_colour():
    for planet in planets.PLANETS.values():
        rows = planet_maps.MAPS[planet.name]
        assert len(rows) == 180 // planet_maps.STEP
        assert {len(row) for row in rows} == {360 // planet_maps.STEP}
        assert set("".join(rows)) <= set("0123456789") | set(planet.special)


def test_the_globe_fills_a_disc():
    grid = planets.mars(0)
    middle, corner = grid[10][10], grid[0][0]
    assert middle not in (OFF, WHITE)
    assert corner in (OFF, WHITE)  # space, or a star


def test_jupiter_shows_the_great_red_spot_as_it_comes_round():
    spot = planets.JUPITER.special["s"]
    frames = [planets.jupiter(t / 4) for t in range(32)]
    assert any(spot in row for grid in frames for row in grid)


def test_each_planet_shades_through_many_hues():
    for name, planet in planets.PLANETS.items():
        shown = {p for t in range(8) for row in planets.globe(planet, t) for p in row}
        assert len(shown - {OFF, WHITE}) >= 6, name


def test_saturns_rings_pass_in_front_of_the_globe_and_behind_it():
    samples = planets._samples("saturn")
    ring_colours = {ring.colour for ring in planets.SATURN.rings}
    middle_column = [samples[y * planets.SIZE + 10] for y in range(planets.SIZE)]
    hits = [[s for s in pixel if s is not None] for pixel in middle_column]
    on_globe = [y for y, pixel in enumerate(hits) if any(len(s) == 2 for s in pixel)]
    rings = [y for y, pixel in enumerate(hits) if any(s in ring_colours for s in pixel)]
    assert any(y in on_globe for y in rings)  # in front, across the globe's lower half
    assert min(rings) > min(on_globe)  # behind it at the top, hidden
