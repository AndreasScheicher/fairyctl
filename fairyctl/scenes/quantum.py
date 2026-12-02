"""Quantum mechanics as eight-frame loops, each computed from the real equations.

- Grover's search on four qubits: a state vector put through Hadamard gates, the
  oracle and the diffusion operator, three rounds and a measurement.
- A Schrodinger cat state of a harmonic oscillator: its Wigner function turning in
  phase space, with the negative fringes that no classical state can have.
- Kerr collapse and revival: a coherent state in a Kerr medium splits into 2- and
  4-component cats and comes back whole, as measured in a superconducting cavity.
- Quantum revivals of a particle in a box: at fractions of the revival time the
  wave packet comes back as several copies of itself.
- Two qubits entangling under an Ising coupling: each one's Bloch vector shrinks
  as they become entangled, then grows back.

Colour means phase wherever a complex number is drawn (hue = argument), and
phase-space pictures use red for positive and blue for negative quasi-probability.
"""

from __future__ import annotations

import cmath
import math
from functools import cache

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue, ramp

FRAMES = curtain.ANIMATION_SLOTS
SIZE = curtain.CURTAIN_COLUMNS
CENTRE = (SIZE - 1) / 2


def _blank() -> list[list[RGB]]:
    return [[OFF] * SIZE for _ in range(SIZE)]


def _phase_colour(z: complex) -> RGB:
    """Domain colouring: the argument as hue, red for a positive real number."""
    return hue(math.degrees(cmath.phase(z)))


# Grover's search -------------------------------------------------------------------

QUBITS = 4
STATES = 2**QUBITS
MARKED = 0b1011  # the item the oracle recognises
BAR_LEFT = (SIZE - STATES) // 2
AXIS_ROW = 10  # amplitude zero: bars grow up for positive, down for negative
BAR_SCALE = 9  # rows for an amplitude of 1


def hadamard_all(state: list[float]) -> list[float]:
    """A Hadamard gate on every qubit (the Walsh-Hadamard transform)."""
    state = list(state)
    span = 1
    while span < len(state):
        for start in range(0, len(state), 2 * span):
            for i in range(start, start + span):
                a, b = state[i], state[i + span]
                state[i], state[i + span] = (a + b) / math.sqrt(2), (a - b) / math.sqrt(2)
        span *= 2
    return state


def oracle(state: list[float]) -> list[float]:
    """Flip the sign of the marked item's amplitude."""
    return [-a if i == MARKED else a for i, a in enumerate(state)]


def diffusion(state: list[float]) -> list[float]:
    """Grover's diffusion operator, built from gates: H on every qubit, a phase
    flip of every state except |0000>, then H again. Its effect is to reflect
    each amplitude about their mean."""
    state = hadamard_all(state)
    state = [a if i == 0 else -a for i, a in enumerate(state)]
    return hadamard_all(state)


@cache
def grover_states() -> tuple[tuple[tuple[float, ...], str], ...]:
    """(amplitudes, what just happened) for each frame: the uniform superposition,
    then oracle and diffusion three times (the best count for 16 items is
    pi/4 * sqrt(16), rounded down), then a measurement."""
    state = hadamard_all([1.0] + [0.0] * (STATES - 1))
    steps = [(tuple(state), "start")]
    for _ in range(3):
        state = oracle(state)
        steps.append((tuple(state), "oracle"))
        state = diffusion(state)
        steps.append((tuple(state), "diffusion"))
    steps.append((tuple(1.0 if i == MARKED else 0.0 for i in range(STATES)), "measured"))
    return tuple(steps)


def grover(step: int) -> curtain.Grid:
    """Grover's search over 16 items on four qubits. Each bar is a basis state's
    amplitude, coloured by sign. The oracle flips the marked one; the dashed line
    is the mean that diffusion then reflects every bar about. After three rounds
    the marked state holds 96% of the probability, and a measurement finds it."""
    amplitudes, stage = grover_states()[step % FRAMES]
    grid = _blank()
    for x in (0, SIZE - 1):
        grid[AXIS_ROW][x] = hue(270)
    for index, amplitude in enumerate(amplitudes):
        x = BAR_LEFT + index
        rows = round(abs(amplitude) * BAR_SCALE)
        colour = WHITE if stage == "measured" else hue(0) if amplitude > 0 else hue(185)
        for r in range(1, rows + 1):
            grid[AXIS_ROW - r if amplitude > 0 else AXIS_ROW + r][x] = colour
    if stage == "oracle":  # the mean that diffusion will reflect about
        mean = sum(amplitudes) / STATES
        row = AXIS_ROW - round(mean * BAR_SCALE)
        for x in range(BAR_LEFT - 2, BAR_LEFT + STATES + 2, 2):
            grid[row][x] = WHITE
    return grid


# Phase space: Wigner functions ------------------------------------------------------

FOCK = 40  # number states kept; the states here have at most about 6 photons


def coherent(alpha: complex) -> list[complex]:
    """A coherent state's number-state amplitudes."""
    amplitudes, term = [], math.exp(-(abs(alpha) ** 2) / 2) + 0j
    for n in range(FOCK):
        amplitudes.append(term)
        term *= alpha / math.sqrt(n + 1)
    return amplitudes


def _normalised(state: list[complex]) -> list[complex]:
    norm = math.sqrt(sum(abs(c) ** 2 for c in state))
    return [c / norm for c in state]


def _wavefunction(state: list[complex], x: float) -> complex:
    """psi(x) = sum of c_n times the oscillator's n-th eigenfunction (hbar = m = w = 1)."""
    total = 0j
    before, now = 0.0, math.pi**-0.25 * math.exp(-x * x / 2)
    for n, c in enumerate(state):
        total += c * now
        before, now = now, math.sqrt(2 / (n + 1)) * x * now - math.sqrt(n / (n + 1)) * before
    return total


def wigner(state: list[complex], extent: float) -> list[list[float]]:
    """The Wigner function on the pixel grid, times pi so that it runs from -1 to 1:
    W(x, p) = 1/pi * integral of psi*(x + y) psi(x - y) exp(2ipy) dy, with x across
    and p up, both from -extent to extent. Sampled at half a pixel, so x + y and
    x - y land on one shared grid."""
    pixel = 2 * extent / SIZE
    half = pixel / 2
    reach = math.ceil(2 * (extent + 4) / pixel)
    psi = {u: _wavefunction(state, u * half) for u in range(-2 * reach, 2 * reach + 1)}
    grid = []
    for row in range(SIZE):
        p = (CENTRE - row) * pixel
        line = []
        for column in range(SIZE):
            u = 2 * column - (SIZE - 1)  # x = u * half
            total = 0j
            for j in range(-reach, reach + 1):
                y = j * half
                total += psi[u + j].conjugate() * psi[u - j] * cmath.exp(2j * p * y)
            line.append((total * half).real)
        grid.append(line)
    return grid


QUASI_ZERO, QUASI_WHITE, QUASI_DEEP = 0.06, 0.4, 0.25  # W times pi


def _quasi_colour(w: float) -> RGB:
    """W times pi as colour: red through orange to white where positive, blue
    through cyan where negative, and off near zero."""
    if w > QUASI_WHITE:
        return WHITE
    if w > QUASI_ZERO:
        return ramp(0, 40, (w - QUASI_ZERO) / (QUASI_WHITE - QUASI_ZERO))
    if w < -QUASI_ZERO:
        return ramp(235, 185, (-w - QUASI_ZERO) / (QUASI_DEEP - QUASI_ZERO))
    return OFF


CAT_ALPHA = 1.6
CAT_EXTENT = 4.5
CAT_STEPS = 8  # steps per frame of the loop, so a stream can turn the cat smoothly


@cache
def cat_wigner(substep: int) -> tuple[tuple[float, ...], ...]:
    """The Wigner function `substep` of FRAMES * CAT_STEPS into a half turn of an
    even cat state |a> + |-a>, which brings it back to itself: a harmonic oscillator
    adds phase exp(-i n t), and an even cat has only even n."""
    cat = _normalised(
        [a + b for a, b in zip(coherent(CAT_ALPHA), coherent(-CAT_ALPHA), strict=True)]
    )
    turn = math.pi * substep / (FRAMES * CAT_STEPS)
    state = [c * cmath.exp(-1j * n * turn) for n, c in enumerate(cat)]
    return tuple(tuple(row) for row in wigner(state, CAT_EXTENT))


def cat(step: float) -> curtain.Grid:
    """Schrodinger's cat in a harmonic oscillator: two coherent states (the blobs)
    at once, with interference fringes between them that dip below zero (blue).
    A negative quasi-probability is the signature of a quantum state. Takes
    fractions of a step too, to the nearest 1/CAT_STEPS."""
    substep = round(step * CAT_STEPS) % (FRAMES * CAT_STEPS)
    return [[_quasi_colour(w) for w in row] for row in cat_wigner(substep)]


KERR_ALPHA = 2.5
KERR_EXTENT = 5.5


def kerr_state(step: int) -> list[complex]:
    """A coherent state after Kt = 2 pi step/8 under the Kerr Hamiltonian
    K/2 a+a+aa, which adds phase exp(-i Kt n(n-1)/2) to n photons. n(n-1)/2 is a
    whole number, so at Kt = 2 pi every phase is a whole turn and the state is back."""
    kt = 2 * math.pi * step / FRAMES
    return [c * cmath.exp(-0.5j * kt * n * (n - 1)) for n, c in enumerate(coherent(KERR_ALPHA))]


@cache
def kerr_frames() -> tuple[tuple[tuple[float, ...], ...], ...]:
    """Wigner functions over one loop: coherent, cats of many parts, a 4-component
    cat at Kt = pi/2, a 2-component cat at pi, and back the other way."""
    return tuple(
        tuple(tuple(row) for row in wigner(kerr_state(step), KERR_EXTENT)) for step in range(FRAMES)
    )


def kerr(step: int) -> curtain.Grid:
    """Collapse and revival in a Kerr medium: a coherent state smears round a
    circle, splits into cat states of 2 and 4 parts, and revives."""
    return [[_quasi_colour(w) for w in row] for row in kerr_frames()[step % FRAMES]]


# Quantum revivals in a box ---------------------------------------------------------

BOX_MODES = 40
PACKET = (0.28, 0.075, 3.0)  # centre, width (as shares of the box) and waves across it


def _box_packet() -> list[float]:
    """The packet's amplitude on each sine mode of the box, by numerical integration."""
    centre, width, waves = PACKET
    samples = 400
    modes = []
    for n in range(1, BOX_MODES + 1):
        total = 0j
        for i in range(samples):
            s = (i + 0.5) / samples
            packet = cmath.exp(-((s - centre) ** 2) / (4 * width**2) + 2j * math.pi * waves * s)
            total += math.sqrt(2) * math.sin(n * math.pi * s) * packet
        modes.append(total / samples)
    return modes


@cache
def box_frames() -> tuple[tuple[complex, ...], ...]:
    """psi along one side of the box at the eight times t = k T/8. Energy goes as
    n squared, so after the revival time T every mode's phase is a whole turn and
    the packet is back. At T/2 it's mirrored, at T/4 and T/8 it's 2 and 4 copies."""
    modes = _box_packet()
    frames = []
    for step in range(FRAMES):
        t = step / FRAMES
        row = []
        for px in range(SIZE):
            s = (px + 0.5) / SIZE
            row.append(
                sum(
                    c
                    * cmath.exp(-2j * math.pi * n * n * t)
                    * math.sqrt(2)
                    * math.sin(n * math.pi * s)
                    for n, c in enumerate(modes, start=1)
                )
            )
        frames.append(tuple(row))
    return tuple(frames)


def revival(step: int) -> curtain.Grid:
    """A particle in a square box. The box is separable, so psi(x, y) is the 1D
    wave times itself, along x and along y. Colour is phase (the hue turning across
    a packet is its momentum) and dark pixels are where the particle is unlikely."""
    wave = box_frames()[step % FRAMES]
    peak = max(abs(a) for a in wave) ** 2
    grid = _blank()
    for y in range(SIZE):
        for x in range(SIZE):
            psi = wave[x] * wave[SIZE - 1 - y]
            if abs(psi) ** 2 > 0.1 * peak:
                grid[y][x] = _phase_colour(psi)
    return grid


# Two entangling qubits -------------------------------------------------------------

SPHERE_RADIUS = 4
SPHERES = (4, 15)  # centre columns of the two Bloch spheres
SPHERE_ROW = 6
TILT = 0.45  # how far we look down onto the equator, in radians
ENTROPY_ROWS = (14, 15)


def entangling_state(step: int) -> list[complex]:
    """Two qubits, both starting in |+>, under H = J Z1 Z2 + w/2 (Z1 - Z2), as the
    amplitudes of |00>, |01>, |10> and |11>. Over the loop Jt runs to pi/2, which
    turns |++> into |-->, and the field turns the qubits half a circle each, in
    opposite directions, which turns them back: so the loop closes."""
    jt = math.pi / 2 * step / FRAMES
    wt = math.pi * step / FRAMES
    state = []
    for bits in range(4):
        z1, z2 = (-1 if bits & 2 else 1), (-1 if bits & 1 else 1)
        state.append(0.5 * cmath.exp(-1j * (jt * z1 * z2 + wt / 2 * (z1 - z2))))
    return state


def bloch_vector(state: list[complex], qubit: int) -> tuple[float, float, float]:
    """One qubit's Bloch vector (<X>, <Y>, <Z>), from its reduced density matrix:
    the two-qubit state with the other qubit traced out. Qubit 0 is the high bit."""

    def amplitude(mine: int, other: int) -> complex:
        return state[mine << 1 | other] if qubit == 0 else state[other << 1 | mine]

    coherence = sum(amplitude(0, o).conjugate() * amplitude(1, o) for o in (0, 1))
    z = sum(abs(amplitude(0, o)) ** 2 - abs(amplitude(1, o)) ** 2 for o in (0, 1))
    return 2 * coherence.real, 2 * coherence.imag, z


def entanglement_entropy(length: float) -> float:
    """Von Neumann entropy in bits of a qubit whose Bloch vector has this length:
    for a pure two-qubit state, the entanglement between the two."""
    entropy = 0.0
    for p in ((1 + length) / 2, (1 - length) / 2):
        if p > 1e-12:
            entropy -= p * math.log2(p)
    return entropy


def _project(cx: int, x: float, y: float, z: float) -> tuple[int, int]:
    """A point of the Bloch sphere on the picture, seen from a little above."""
    column = cx + SPHERE_RADIUS * x
    row = SPHERE_ROW - SPHERE_RADIUS * (z * math.cos(TILT) - y * math.sin(TILT))
    return round(column), round(row)


def entangle(step: int) -> curtain.Grid:
    """Two qubits with an Ising coupling, each drawn as a Bloch sphere. Both start
    pointing along x, turning opposite ways in a field. As they entangle, each qubit on its own
    becomes mixed and its Bloch vector shrinks, to nothing at a Bell state. Then it
    grows back on the far side. The bar is their entanglement entropy, 0 to 1 bit."""
    grid = _blank()
    state = entangling_state(step)
    for qubit, cx in enumerate(SPHERES):
        for row in range(SIZE):
            for column in range(SIZE):
                if abs(math.hypot(column - cx, row - SPHERE_ROW) - SPHERE_RADIUS) < 0.5:
                    grid[row][column] = hue(230)
        for k in range(0, 64, 4):  # the equator, dashed
            a = 2 * math.pi * k / 64
            column, row = _project(cx, math.cos(a), math.sin(a), 0)
            if grid[row][column] == OFF:
                grid[row][column] = hue(185)
        x, y, z = bloch_vector(state, qubit)
        for i in range(SPHERE_RADIUS):
            column, row = _project(
                cx, x * i / SPHERE_RADIUS, y * i / SPHERE_RADIUS, z * i / SPHERE_RADIUS
            )
            grid[row][column] = hue(50)
        if math.hypot(x, y, z) > 0.1:
            column, row = _project(cx, x, y, z)
            grid[row][column] = WHITE
    entropy = entanglement_entropy(math.hypot(*bloch_vector(state, 0)))
    width = SIZE - 4
    for i in range(width):
        lit = i < round(entropy * width)
        for row in ENTROPY_ROWS:
            grid[row][2 + i] = hue(300) if lit else OFF
    for row in (ENTROPY_ROWS[0] - 1, ENTROPY_ROWS[1] + 1):  # marks at 0 and 1 bit
        grid[row][2] = grid[row][SIZE - 3] = hue(230)
    return grid
