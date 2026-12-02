"""simulations: chaos, a phase transition, Turing patterns and Brownian motion."""

import itertools
import math
import random

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import simulations as s


def test_pendulum_conserves_energy():
    state = (2.5, 2.8, 0.0, 0.0)
    energy = s.pendulum_energy(state)
    for _ in range(2000):  # 10 s
        state = s.pendulum_step(state)
    assert abs(s.pendulum_energy(state) - energy) < 1e-3


def test_pendulum_hanging_still_stays_still():
    assert s.pendulum_step((0.0, 0.0, 0.0, 0.0)) == (0.0, 0.0, 0.0, 0.0)


def test_pendulums_a_thousandth_apart_diverge():
    states = [(2.5 + n * s.NUDGE, 2.8, 0.0, 0.0) for n in range(2)]
    for _ in range(200):  # 1 s: still together
        states = [s.pendulum_step(x) for x in states]
    assert abs(states[0][1] - states[1][1]) < 0.05
    for _ in range(1800):  # 10 s in all: apart
        states = [s.pendulum_step(x) for x in states]
    assert abs(states[0][1] - states[1][1]) > 0.5


def test_pendulum_frames_start_white_then_colour():
    frames = list(itertools.islice(s.pendulum(random.Random(1)), 300))
    colours = [{p for row in g for p in row} - {OFF} for g in frames]
    assert colours[0] == {WHITE}  # all three together
    assert any(set(s.PENDULUM_COLOURS) <= c for c in colours[100:])


def test_ising_orders_when_cold_and_not_when_hot():
    rng = random.Random(1)

    def magnetisation(temperature):
        spins = [[1] * s.SIZE for _ in range(s.SIZE)]
        for _ in range(200):
            s.ising_sweep(spins, temperature, rng)
        return abs(sum(map(sum, spins))) / s.SIZE**2

    assert magnetisation(1.5) > 0.9
    assert magnetisation(3.5) < 0.4


def test_ising_sweep_passes_the_critical_point():
    temperatures = [s.ising_temperature(f) for f in range(s.ISING_PERIOD)]
    assert min(temperatures) == s.ISING_RANGE[0]
    assert max(temperatures) == s.ISING_RANGE[1]
    near = sum(abs(t - s.CRITICAL) < 0.3 for t in temperatures)
    assert near > len(temperatures) / 3  # lingers near the transition
    assert abs(s.CRITICAL - 2.269) < 0.001


def test_turing_uniform_state_stays_uniform():
    u, v = [1.0] * s.TURING_N**2, [0.0] * s.TURING_N**2
    s.turing_step(u, v, 0.04, 0.06)
    assert set(u) == {1.0} and set(v) == {0.0}


def test_turing_seed_grows_a_pattern():
    frames = list(itertools.islice(s.turing(random.Random(3)), 60))
    lit = [sum(p != OFF for row in g for p in row) for g in frames]
    assert lit[-1] > lit[0] > 0


def test_brownian_collisions_conserve_momentum_and_energy():
    a = s._Body(5, 5, 0.5, 0.0, 1.0, 1.0)
    b = s._Body(6.5, 5.2, -0.1, 0.0, 1.0, 25.0)
    before = (a.m * a.vx + b.m * b.vx, a.m * a.vy + b.m * b.vy)
    energy = 0.5 * (a.m * (a.vx**2 + a.vy**2) + b.m * (b.vx**2 + b.vy**2))
    s._collide(a, b)
    after = (a.m * a.vx + b.m * b.vx, a.m * a.vy + b.m * b.vy)
    assert math.isclose(before[0], after[0]) and math.isclose(before[1], after[1], abs_tol=1e-12)
    assert math.isclose(energy, 0.5 * (a.m * (a.vx**2 + a.vy**2) + b.m * (b.vx**2 + b.vy**2)))
    assert a.vx < 0.5  # it bounced


def test_brownian_grain_wanders():
    frames = list(itertools.islice(s.brownian(random.Random(4)), 600))

    def grain(g):
        spots = [(x, y) for y, row in enumerate(g) for x, p in enumerate(row) if p == s.GRAIN]
        return sum(x for x, _ in spots) / len(spots), sum(y for _, y in spots) / len(spots)

    start, end = grain(frames[0]), grain(frames[-1])
    assert math.dist(start, end) > 1  # it has moved from the middle


def test_turing_shades_from_edge_to_core_the_short_way():
    levels = [0.0, s.TURING_EDGE + 1e-9, s.TURING_FULL, 1.0] * 100
    grid = s._turing_frame(levels, 0, 300)  # 300 is 60 degrees back from 0
    assert grid[0][:4] == [OFF, s.hue(0), s.hue(300), s.hue(300)]
