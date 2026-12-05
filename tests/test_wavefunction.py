"""wavefunction: the Schrödinger equation in a box with a random landscape."""

import itertools
import random

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import wavefunction as w


def box(seed=1, potential=None):
    b = w.Box(potential or w.landscape(random.Random(seed)))
    b.launch(20, 20, 0.6, 0.25)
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
    b.launch(12, 20, 0.6, 0.0)  # moving right

    def mean_x():
        density = b.density()
        return sum((i % w.N) * p for i, p in enumerate(density)) / sum(density)

    before = mean_x()
    for _ in range(5):
        b.step()  # 5 frames, 8.75 time units: about 5 cells at a speed of sin(0.6)
    assert 3.5 < mean_x() - before < 6.5


def test_a_high_wall_reflects_the_packet():
    potential = [w.HEIGHT[1] if 26 <= i % w.N <= 29 else 0.0 for i in range(w.N * w.N)]
    b = w.Box(potential)
    b.launch(14, 20, 0.6, 0.0)  # energy about 0.18, far below the wall
    for _ in range(25):
        b.step()
    beyond = sum(p for i, p in enumerate(b.density()) if i % w.N > 29)
    assert beyond < 0.02


def test_phase_shades_from_cyan_crests_to_violet_troughs():
    crest, trough, between = w.wave_colour(1, 0), w.wave_colour(-1, 0), w.wave_colour(0, 1)
    assert crest == w.render.hue(w.WAVE_HUES[0]) and trough == w.render.hue(w.WAVE_HUES[1])
    assert between == w.render.hue(sum(w.WAVE_HUES) / 2)


def test_measurement_finds_the_particle_where_it_is():
    b = box()
    rng = random.Random(2)
    for _ in range(20):
        x, y = b.measure(rng)
        assert abs(x - 20) < 16 and abs(y - 20) < 16  # within about three widths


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


# Tunnelling (one dimension) ------------------------------------------------------------


def test_transmission_formula():
    assert w.transmission(0.1, 0.1001, 0.001) > 0.99  # a vanishing barrier
    thin, thick = w.transmission(0.1, 0.15, 4), w.transmission(0.1, 0.15, 12)
    assert 0 < thick < thin < 1


def test_simulated_tunnelling_matches_the_formula():
    k = 0.42
    energy, height, width = k * k / 2, 1.7 * k * k / 2, 4
    potential = [height if 40 <= i < 40 + width else 0.0 for i in range(w.M)]
    line = w.Line(potential)
    line.launch(22, k)
    for _ in range(16):
        line.step()
    through = sum(line.density()[40 + width :])
    assert abs(through - w.transmission(energy, height, width)) < 0.05


def test_line_conserves_probability_and_energy():
    line = w.Line([0.0] * w.M)
    line.launch(30, 0.4)
    energy = line.energy
    for _ in range(300):
        line.step()
    assert abs(sum(line.density()) - 1) < 0.02
    assert abs(line._energy() - energy) < 0.01 * energy


def test_landscapes_have_a_barrier_and_flat_ground_at_both_ends():
    rng = random.Random(3)
    for _ in range(50):
        energy = 0.03
        regions = w.regions(rng, energy)
        assert 2 <= len(regions) <= 3
        assert any(height > energy for _, _, height in regions)
        for start, width, height in regions:
            assert start >= w.FREE_COLUMNS * w.LINE_CELLS
            assert start + width <= w.M - w.END_COLUMNS * w.LINE_CELLS
            assert start % w.LINE_CELLS == 0 and width % w.LINE_CELLS == 0
            if height > energy:
                assert w.TRANSMISSION[0] < w.transmission(energy, height, width) < 1
        ends = [start + width for start, width, _ in regions]
        assert all(end <= start for end, (start, _, _) in zip(ends, regions[1:], strict=False))


def test_the_potential_is_drawn_against_the_wave_energy():
    energy = 0.04
    potential = [0.0] * w.M
    potential[40:52] = [1.25 * energy] * 12  # a barrier above the wave's energy
    potential[60:68] = [-energy] * 8  # a well
    rows = w.profile(potential, energy)
    zero = w.ENERGY_ROW + w.ROWS_PER_ENERGY
    assert rows[0] == zero
    assert rows[10] < w.ENERGY_ROW  # pokes above the wave: classically forbidden
    assert rows[15] == zero + w.ROWS_PER_ENERGY


def test_tunnelling_frames_show_the_landscape_waves_and_measurements(monkeypatch):
    monkeypatch.setattr(w, "LINE_FRAMES", (20, 20))
    frames = list(itertools.islice(w.tunnelling(random.Random(4)), 60))
    wave = frames[10]
    assert any(p not in (OFF, WHITE) for p in wave[w.ENERGY_ROW])  # coloured columns
    assert all(
        WHITE in column for column in zip(*wave, strict=True)
    )  # the potential, over the wave
    flash = frames[21]
    assert all(p in (OFF, WHITE) for row in flash for p in row)
    assert sum(row.count(WHITE) for row in flash[: w.ENERGY_ROW]) >= w.PEAK_ROWS - 1
