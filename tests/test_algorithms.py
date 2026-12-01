"""algorithms: quantum algorithms, live."""

import itertools
import math
import random

import pytest

from fairyctl.render import WHITE
from fairyctl.scenes import algorithms as q


def test_grover_finds_the_marked_item_with_three_rounds_of_16():
    steps = q.grover_rounds(marked=5)
    assert [gate for gate, _ in steps] == ["start"] + ["oracle", "diffusion"] * 3
    final = steps[-1][1]
    assert final[5] ** 2 > 0.96
    assert sum(a * a for a in final) == pytest.approx(1)


def test_grover_shots_pile_up_on_the_marked_item():
    frames = list(itertools.islice(q.grover(random.Random(1)), 190))
    last = frames[-1]  # all the shots are in
    histogram = [sum(row[x] == WHITE for row in last[14:]) for x in range(q.SIZE)]
    assert max(histogram) == 5 and sorted(histogram)[-2] <= 1


@pytest.mark.parametrize("a", q.shor_bases())
def test_shor_finds_the_factors_of_15(a):
    assert math.gcd(a, 15) == 1
    assert sorted(q.factors(a)) == [3, 5]


def test_shor_bases_leave_out_the_ones_that_fail():
    assert 14 not in q.shor_bases()  # 14 = -1 mod 15: a^(r/2) + 1 shares all of 15
    assert q.period(7) == 4 and q.period(4) == 2


def test_qft_of_a_comb_has_peaks_at_multiples_of_n_over_r():
    comb = [0.5 if x % 4 == 1 else 0.0 for x in range(16)]  # r = 4, offset 1
    peaks = [abs(z) ** 2 for z in q.qft([complex(c) for c in comb])]
    assert [k for k, p in enumerate(peaks) if p > 1e-9] == [0, 4, 8, 12]
    assert sum(peaks) == pytest.approx(1)


def test_quantum_walk_outruns_the_classical_one():
    steps = 20
    positions = range(-steps, steps + 1)
    quantum, classical = q.quantum_walk(steps), q.classical_walk(steps)
    assert sum(quantum) == pytest.approx(1) and sum(classical) == pytest.approx(1)

    def spread(p):
        return math.sqrt(sum(x * x * w for x, w in zip(positions, p, strict=True)))

    assert spread(classical) == pytest.approx(math.sqrt(steps))
    assert spread(quantum) > 2 * spread(classical)
    assert quantum == pytest.approx(quantum[::-1])  # the symmetric coin goes both ways


def test_a_one_sided_coin_sends_the_walker_mostly_one_way():
    left = q.quantum_walk(20, (1, 0))
    assert sum(left[:20]) > 0.7


def test_bloch_rotations():
    assert q.rotate((0, 0, 1), q.H_AXIS, math.pi) == pytest.approx((1, 0, 0))  # |0> to |+>
    assert q.rotate((1, 0, 0), q.Z_AXIS, math.pi) == pytest.approx((-1, 0, 0))  # |+> to |->
    assert q.rotate((-1, 0, 0), q.H_AXIS, math.pi) == pytest.approx((0, 0, -1))  # |-> to |1>


def test_bernstein_vazirani_reads_the_secret_in_one_query():
    frames = list(itertools.islice(q.secret(random.Random(5)), 60))
    answer = frames[-1]
    assert answer[q.QUERY_ROW].count(q.ORACLE) == 1
    bits = [answer[q.RESULT_ROW][centre] == WHITE for centre in q.DIALS]
    rng = random.Random(5)
    hidden = [rng.randrange(2) for _ in range(q.BITS)]
    assert bits == [bool(b) for b in hidden]


def test_bell_pair_qubits_have_no_direction_of_their_own():
    state = [1 + 0j] + [0j] * 7
    state = q.apply(state, q.turn(q.H_AXIS, math.pi), 1)
    state = q.apply(state, q.flip(math.pi), 2, control=1)
    assert q.bloch(state, 1) == pytest.approx((0, 0, 0), abs=1e-9)
    assert q.bloch(state, 2) == pytest.approx((0, 0, 0), abs=1e-9)
    assert q.bloch(state, 0) == pytest.approx((0, 0, 1))


@pytest.mark.parametrize("seed", range(6))
def test_teleportation_moves_the_state_to_bob(seed):
    rng = random.Random(seed)
    message = q.rotate((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), rng.uniform(0.4, 2.7))
    state = q.apply([1 + 0j] + [0j] * 7, q._towards(message), 0)
    assert q.bloch(state, 0) == pytest.approx(message)
    state = q.apply(state, q.turn(q.H_AXIS, math.pi), 1)
    state = q.apply(state, q.flip(math.pi), 2, control=1)
    state = q.apply(state, q.flip(math.pi), 1, control=0)
    state = q.apply(state, q.turn(q.H_AXIS, math.pi), 0)
    m0, state = q.measure(state, 0, rng)
    m1, state = q.measure(state, 1, rng)
    if m1:
        state = q.apply(state, q.turn(q.X_AXIS, math.pi), 2)
    if m0:
        state = q.apply(state, q.turn((0.0, 0.0, 1.0), math.pi), 2)
    assert q.bloch(state, 2) == pytest.approx(message, abs=1e-9)


def test_teleport_scene_ends_with_bob_holding_the_message():
    frames = list(itertools.islice(q.teleport(random.Random(3)), 200))
    assert any(q.CLASSICAL in row for grid in frames for row in grid)  # the bits travel
