import cmath
import math

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import quantum


def overlap(a, b):
    return abs(sum(x.conjugate() * y for x, y in zip(a, b, strict=True)))


@pytest.mark.parametrize(
    "draw",
    [quantum.grover, quantum.cat, quantum.kerr, quantum.revival, quantum.entangle],
)
def test_eight_full_frames_that_loop(draw):
    frames = [draw(step) for step in range(quantum.FRAMES + 1)]
    assert frames[quantum.FRAMES] == frames[0]
    assert all(frames[i] != frames[i + 1] for i in range(quantum.FRAMES - 1))
    for grid in frames:
        assert len(grid) == quantum.SIZE
        assert all(len(row) == quantum.SIZE for row in grid)


# Grover ------------------------------------------------------------------------------


def test_hadamard_on_every_qubit_undoes_itself():
    state = [0.1 * i for i in range(quantum.STATES)]
    again = quantum.hadamard_all(quantum.hadamard_all(state))
    assert again == pytest.approx(state)


def test_diffusion_from_gates_reflects_about_the_mean():
    state = [0.1 * i - 0.3 for i in range(quantum.STATES)]
    mean = sum(state) / len(state)
    assert quantum.diffusion(state) == pytest.approx([2 * mean - a for a in state])


def test_grover_finds_the_marked_item_after_three_rounds():
    states = quantum.grover_states()
    amplitudes, stage = states[6]
    assert stage == "diffusion"
    assert sum(a * a for a in amplitudes) == pytest.approx(1)
    assert amplitudes[quantum.MARKED] ** 2 == pytest.approx(0.9613, abs=1e-3)
    assert states[7][1] == "measured"


def test_grover_oracle_frame_shows_the_marked_bar_below_the_axis():
    grid = quantum.grover(1)
    x = quantum.BAR_LEFT + quantum.MARKED
    assert grid[quantum.AXIS_ROW + 1][x] != OFF
    assert grid[quantum.AXIS_ROW - 1][x] == OFF


# Phase space -------------------------------------------------------------------------


def test_coherent_state_wigner_is_normalised_and_positive():
    extent = 5.0
    w = quantum.wigner(quantum.coherent(1.0), extent)
    pixel = 2 * extent / quantum.SIZE
    assert sum(map(sum, w)) * pixel**2 / math.pi == pytest.approx(1, abs=0.01)
    assert min(map(min, w)) > -0.01
    assert max(map(max, w)) <= 1.0


def test_cat_state_wigner_goes_negative():
    frame = quantum.cat_wigner(0)
    assert min(map(min, frame)) < -0.5  # far below anything classical


def test_kerr_state_revives_after_a_loop():
    assert overlap(quantum.kerr_state(quantum.FRAMES), quantum.kerr_state(0)) == pytest.approx(1)


def test_kerr_halfway_is_a_two_component_cat():
    """Yurke and Stoler: at Kt = pi, (1 - i)/2 |i a> + (1 + i)/2 |-i a>."""
    alpha = quantum.KERR_ALPHA
    cat = [
        (1 - 1j) / 2 * a + (1 + 1j) / 2 * b
        for a, b in zip(quantum.coherent(1j * alpha), quantum.coherent(-1j * alpha), strict=True)
    ]
    assert overlap(quantum.kerr_state(quantum.FRAMES // 2), cat) == pytest.approx(1, abs=1e-6)


# Box revivals ------------------------------------------------------------------------


def test_box_packet_is_mirrored_at_half_the_revival_time():
    """At T/2 every mode picks up (-1)^n, which is a mirror image (and a sign)."""
    start, half = quantum.box_frames()[0], quantum.box_frames()[quantum.FRAMES // 2]
    for i in range(quantum.SIZE):
        assert half[quantum.SIZE - 1 - i] == pytest.approx(-start[i], abs=1e-9)


def test_box_packet_splits_into_copies_at_a_quarter():
    def lumps(wave):
        peak = max(abs(a) for a in wave)
        bright = [abs(a) > 0.5 * peak for a in wave]
        return sum(1 for i in range(1, len(bright)) if bright[i] and not bright[i - 1])

    frames = quantum.box_frames()
    assert lumps(frames[0]) == 1
    assert lumps(frames[2]) == 2


# Entangling qubits -------------------------------------------------------------------


@pytest.mark.parametrize("step", range(quantum.FRAMES))
def test_bloch_vectors_shrink_as_cos_2jt(step):
    state = quantum.entangling_state(step)
    assert sum(abs(a) ** 2 for a in state) == pytest.approx(1)
    jt = math.pi / 2 * step / quantum.FRAMES
    for qubit in (0, 1):
        x, y, z = quantum.bloch_vector(state, qubit)
        assert math.hypot(x, y, z) == pytest.approx(abs(math.cos(2 * jt)))
        assert z == pytest.approx(0)


def test_halfway_the_qubits_are_a_bell_pair():
    state = quantum.entangling_state(quantum.FRAMES // 2)
    length = math.hypot(*quantum.bloch_vector(state, 0))
    assert quantum.entanglement_entropy(length) == pytest.approx(1)
    grid = quantum.entangle(quantum.FRAMES // 2)
    assert all(WHITE not in row for row in grid[: quantum.SPHERE_ROW + quantum.SPHERE_RADIUS])


def test_entangling_state_comes_back_up_to_a_phase():
    first, last = quantum.entangling_state(0), quantum.entangling_state(quantum.FRAMES)
    assert overlap(first, last) == pytest.approx(1)
    assert cmath.phase(last[0] / first[0]) == pytest.approx(cmath.phase(last[3] / first[3]))


def test_quasi_probability_shades_by_sign_and_size():
    assert quantum._quasi_colour(0.0) == OFF
    assert quantum._quasi_colour(1.0) == WHITE
    positive = {quantum._quasi_colour(w / 100) for w in range(7, 40)}
    negative = {quantum._quasi_colour(-w / 100) for w in range(7, 30)}
    assert len(positive) > 10 and len(negative) > 10
    assert not positive & negative  # warm one way, blue the other
