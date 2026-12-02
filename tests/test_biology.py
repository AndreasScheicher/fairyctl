"""biology: an epidemic, predators and prey, and DNA replication."""

import math
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import biology as b


def _recovered(seed, vaccinated):
    *_, last = b._epidemic_run(random.Random(seed), vaccinated)
    return sum(p == b.RECOVERED for row in last[: b.TOWN_ROWS] for p in row)


def test_vaccination_stops_the_epidemic():
    town = b.SIZE * b.TOWN_ROWS
    unvaccinated = sum(_recovered(seed, 0.0) for seed in range(5)) / 5
    vaccinated = sum(_recovered(seed, 0.7) for seed in range(5)) / 5
    assert unvaccinated > 0.8 * town
    assert vaccinated < 0.1 * town


def test_predators_and_prey_go_round_a_closed_loop():
    orbit = b.lotka_orbit()
    (x0, y0), (x1, y1) = orbit[0], orbit[-1]
    assert abs(x1 - x0) < 0.05 and abs(y1 - y0) < 0.05

    # Volterra's conserved quantity stays put along the way.
    def conserved(x, y):
        return (
            b.FOXES_GROW * x
            - b.FOXES_DIE * math.log(x)
            + b.EATEN * y
            - b.RABBITS_GROW * math.log(y)
        )

    values = [conserved(x, y) for x, y in orbit]
    assert max(values) - min(values) < 1e-6
    rabbits = [x for x, _ in orbit]
    foxes = [y for _, y in orbit]
    # Foxes peak after rabbits do.
    assert foxes.index(max(foxes)) > rabbits.index(max(rabbits))


@pytest.mark.parametrize("draw", [b.lotka_volterra, b.dna])
def test_loops_draw_valid_pictures(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))
    assert draw(0) == draw(b.LOOP)


def test_dna_pairs_follow_the_rule():
    for base in b.SEQUENCE:
        assert b.PARTNER[b.PARTNER[base]] == base
    assert {b.PARTNER["A"], b.PARTNER["G"]} == {"T", "C"}
    # Fully unzipped, each side's new base is the partner of the old one beside it.
    done = b.dna(b.LOOP * 0.95)
    for y, base in enumerate(b.SEQUENCE[: b.SIZE]):
        assert done[y][3] == b.hue(b.BASE_HUES[base])
        assert done[y][4] == b.hue(b.BASE_HUES[b.PARTNER[base]])
