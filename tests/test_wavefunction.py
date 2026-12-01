"""wavefunction: the Schrödinger equation in a box with a random landscape."""

import itertools
import random

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import wavefunction as w


def box(seed=1, potential=None):
    b = w.Box(potential or w.landscape(random.Random(seed)))
    b.launch(20, 20, 1.0, 0.4)
    return b


def test_launch_is_normalised_and_zero_at_the_walls():
    b = box()
    assert sum(b.density()) == 1.0 or abs(sum(b.density()) - 1) < 1e-9
    assert b.re[0] == b.im[0] == 0.0  # a corner, on the wall


def test_probability_and_energy_are_conserved():
    b = box()
    energy = b.energy
    for _ in range(200):
        b.step()
    assert abs(sum(b.density()) - 1) < 0.05  # Visscher's |psi|^2 wobbles, never drifts
    assert abs(b._energy() - energy) < 0.03 * abs(energy) + 0.01


def test_free_packet_moves_along_its_wave_vector():
    b = w.Box([0.0] * (w.N * w.N))
    b.launch(12, 20, 1.0, 0.0)  # moving right

    def mean_x():
        density = b.density()
        return sum((i % w.N) * p for i, p in enumerate(density)) / sum(density)

    before = mean_x()
    for _ in range(5):
        b.step()  # 5 frames, 5 time units: about 5 cells at a speed of k = 1
    assert 3.5 < mean_x() - before < 6.5


def test_a_high_wall_reflects_the_packet():
    potential = [w.HEIGHT[1] if 26 <= i % w.N <= 29 else 0.0 for i in range(w.N * w.N)]
    b = w.Box(potential)
    b.launch(14, 20, 1.0, 0.0)  # energy about 0.5, far below the wall
    for _ in range(25):
        b.step()
    beyond = sum(p for i, p in enumerate(b.density()) if i % w.N > 29)
    assert beyond < 0.02


def test_measurement_finds_the_particle_where_it_is():
    b = box()
    rng = random.Random(2)
    for _ in range(20):
        x, y = b.measure(rng)
        assert abs(x - 20) < 12 and abs(y - 20) < 12


def test_walls_outline_what_the_energy_cannot_reach():
    potential = [
        1.0 if 10 <= i % w.N < 20 and 10 <= i // w.N < 20 else 0.0 for i in range(w.N * w.N)
    ]
    walls = w._walls(potential, energy=0.5)
    assert (5, 5) in walls and (7, 7) not in walls  # the edge, not the inside
    assert w._walls(potential, energy=1.5) == set()


def test_frames_run_on_with_measurements(monkeypatch):
    monkeypatch.setattr(w, "SPREAD", 0.2)  # measure sooner, to keep the test quick
    frames = list(itertools.islice(w.frames(random.Random(7)), 200))
    flashes = [sum(p != OFF for row in g for p in row) == 1 for g in frames]
    assert 0 < sum(flashes) < 40
    assert any(WHITE in row for g in frames for row in g)
