"""Quantum algorithms, live: each one a real state vector put through its gates,
animated step by step, and measured again and again.

- Grover's search: find the marked one of 16 items. The amplitudes move between
  the gates, and many measurements pile up on the marked item.
- Shor's period finding: factor 15. A superposition of x, the function a^x mod 15
  (colour) repeating with its period, a measurement leaving a comb, the quantum
  Fourier transform turning the comb into peaks, and the factors from the period.
- A quantum walk against a classical random walk: the quantum one spreads in
  proportion to the steps taken, the classical one only to their square root.
- Bernstein-Vazirani: a hidden string of four bits, found with a single question
  to the oracle, where a classical computer needs one question per bit. The qubits
  are Bloch dials that turn with the gates.
"""

from __future__ import annotations

import cmath
import math
import random
from collections.abc import Iterator

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, YELLOW, hue

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]

POSITIVE, NEGATIVE = hue(0), hue(185)  # amplitude signs, as in the Grover loop
SHOT = WHITE


def _blank() -> list[list[RGB]]:
    return [[OFF] * SIZE for _ in range(SIZE)]


def _bars(grid: list[list[RGB]], left: int, axis: int, values: list[float], scale: float,
          colours: list[RGB], down: int = SIZE) -> None:  # fmt: skip
    """Columns from row `axis`: up for positive values, down (at most `down` rows) for
    negative ones."""
    for i, value in enumerate(values):
        rows = round(abs(value) * scale)
        for r in range(1, rows + 1):
            y = axis - r + 1 if value > 0 else axis + r
            if 0 <= y < SIZE and (value > 0 or r <= down):
                grid[y][left + i] = colours[i]


def _histogram(grid: list[list[RGB]], left: int, bottom: int, counts: list[int],
               per_row: int, rows: int) -> None:  # fmt: skip
    for i, count in enumerate(counts):
        for r in range(min(math.ceil(count / per_row), rows)):
            grid[bottom - r][left + i] = SHOT


def _ease(share: float) -> float:
    return (1 - math.cos(math.pi * min(max(share, 0.0), 1.0))) / 2


# Grover's search -------------------------------------------------------------------

GROVER_ITEMS = 16
GROVER_LEFT = (SIZE - GROVER_ITEMS) // 2
GROVER_AXIS = 7  # amplitude zero; bars up to 7 rows above and below
GROVER_SCALE = 7.5  # rows for an amplitude of 1
GROVER_SHOTS = 24
HISTOGRAM_BOTTOM = SIZE - 1
GATE_FRAMES = 10


def grover_rounds(marked: int, items: int = GROVER_ITEMS) -> list[tuple[str, list[float]]]:
    """(gate, amplitudes after it): the uniform superposition, then the oracle and
    diffusion (a reflection about the mean) as many times as is best."""
    state = [1 / math.sqrt(items)] * items
    steps = [("start", state)]
    for _ in range(math.floor(math.pi / 4 * math.sqrt(items))):
        state = [-a if i == marked else a for i, a in enumerate(state)]
        steps.append(("oracle", state))
        mean = sum(state) / items
        state = [2 * mean - a for a in state]
        steps.append(("diffusion", state))
    return steps


def grover(rng: random.Random) -> Frames:
    """Grover's search for a new marked item each time. The bars are the 16 basis
    states' amplitudes, red for positive and cyan for negative. The oracle flips
    the marked one; a dashed line shows the mean, and diffusion reflects every
    bar about it, so the marked one grows. After three rounds, measurements (white,
    below) land on it 96% of the time."""
    while True:
        marked = rng.randrange(GROVER_ITEMS)
        steps = grover_rounds(marked)
        for (_, before), (gate, after) in zip(steps, steps[1:], strict=False):
            for frame in range(GATE_FRAMES + 6):
                share = _ease(frame / GATE_FRAMES)
                state = [a + (b - a) * share for a, b in zip(before, after, strict=True)]
                grid = _grover_bars(state)
                if gate == "oracle" and frame >= GATE_FRAMES:  # the mean to reflect about
                    mean = sum(after) / GROVER_ITEMS
                    row = GROVER_AXIS - round(mean * GROVER_SCALE) + 1
                    for x in range(GROVER_LEFT - 1, GROVER_LEFT + GROVER_ITEMS + 1, 2):
                        grid[row][x] = WHITE
                yield grid
        final = steps[-1][1]
        counts = [0] * GROVER_ITEMS
        for _ in range(GROVER_SHOTS):
            (outcome,) = rng.choices(range(GROVER_ITEMS), weights=[a * a for a in final])
            counts[outcome] += 1
            for _ in range(3):
                grid = _grover_bars(final)
                _histogram(grid, GROVER_LEFT, HISTOGRAM_BOTTOM, counts, 5, 5)
                yield grid
        for _ in range(30):
            yield grid


def _grover_bars(state: list[float]) -> list[list[RGB]]:
    grid = _blank()
    colours = [POSITIVE if a > 0 else NEGATIVE for a in state]
    _bars(grid, GROVER_LEFT, GROVER_AXIS, state, GROVER_SCALE, colours, down=7)
    return grid


# Shor's period finding -------------------------------------------------------------

N = 15
REGISTER = 16  # values of x: four qubits
SHOR_LEFT = (SIZE - REGISTER) // 2
SHOR_BASE = 10  # bottom row of the amplitude bars
SHOR_SCALE = 9.0  # rows for an amplitude of 1
SHOR_SHOTS = 16
CROSS = ("#.#", ".#.", "#.#")


def period(a: int, n: int = N) -> int:
    """The smallest r > 0 with a^r = 1 mod n (found classically, to check the result)."""
    r, value = 1, a % n
    while value != 1:
        value = value * a % n
        r += 1
    return r


def shor_bases(n: int = N) -> list[int]:
    """The a for which Shor's method factors n: coprime to n with an even period r,
    and a^(r/2) not -1 mod n."""
    good = []
    for a in range(2, n - 1):
        if math.gcd(a, n) != 1:
            continue
        r = period(a, n)
        if r % 2 == 0 and pow(a, r // 2, n) != n - 1:
            good.append(a)
    return good


def qft(state: list[complex]) -> list[complex]:
    """The quantum Fourier transform: amplitude k is the sum of e^(2 pi i jk/n) a_j,
    over sqrt(n)."""
    n = len(state)
    return [
        sum(a * cmath.exp(2j * math.pi * j * k / n) for j, a in enumerate(state)) / math.sqrt(n)
        for k in range(n)
    ]


def factors(a: int, n: int = N) -> tuple[int, int]:
    r = period(a, n)
    half = pow(a, r // 2, n)
    return math.gcd(half - 1, n), math.gcd(half + 1, n)


def shor(rng: random.Random) -> Frames:
    """Factoring 15 with Shor's algorithm. The bars are x = 0 to 15 in superposition.
    Then f(x) = a^x mod 15 is computed into a second register: its value shows as
    each bar's colour, repeating with the period r. Measuring that register keeps
    only the x with one value: a comb. The quantum Fourier transform turns the comb
    into peaks 16/r apart (colour is now phase), and measurements land on them,
    which gives r, and from it the factors: 15 = 3 x 5."""
    while True:
        a = rng.choice(shor_bases())
        values = [pow(a, x, N) for x in range(REGISTER)]
        palette = {v: hue(i * 360 / len(set(values))) for i, v in enumerate(sorted(set(values)))}
        uniform = [1 / math.sqrt(REGISTER)] * REGISTER
        for frame in range(10):  # Hadamard gates: the superposition grows
            yield _shor_bars([u * _ease(frame / 8) for u in uniform], [WHITE] * REGISTER)
        for frame in range(REGISTER + 8):  # f(x) computed, x by x
            colours = [palette[v] if x < frame else WHITE for x, v in enumerate(values)]
            yield _shor_bars(uniform, colours)
        seen = rng.choice(values)  # the second register's measurement
        kept = [x for x, v in enumerate(values) if v == seen]
        comb = [1 / math.sqrt(len(kept)) if x in kept else 0.0 for x in range(REGISTER)]
        colours = [palette[v] for v in values]
        for frame in range(12):
            share = _ease(frame / 10)
            yield _shor_bars([u + (c - u) * share for u, c in zip(uniform, comb, strict=True)],
                             colours)  # fmt: skip
        peaks = qft([complex(c) for c in comb])
        for frame in range(GATE_FRAMES + 8):  # the Fourier transform
            share = _ease(frame / GATE_FRAMES)
            state = [complex(c) + (p - c) * share for c, p in zip(comb, peaks, strict=True)]
            yield _shor_bars([abs(z) for z in state], [_phase(z) for z in state])
        counts = [0] * REGISTER
        for _ in range(SHOR_SHOTS):
            (k,) = rng.choices(range(REGISTER), weights=[abs(z) ** 2 for z in peaks])
            counts[k] += 1
            for _ in range(3):
                grid = _shor_bars([abs(z) for z in peaks], [_phase(z) for z in peaks])
                _histogram(grid, SHOR_LEFT, SIZE - 1, counts, 2, 7)
                yield grid
        for _ in range(12):
            yield grid
        result = _factored(*factors(a))
        for _ in range(40):
            yield result


def _phase(z: complex) -> RGB:
    return hue(math.degrees(cmath.phase(z))) if abs(z) > 1e-9 else OFF


def _shor_bars(amplitudes: list[float], colours: list[RGB]) -> list[list[RGB]]:
    grid = _blank()
    _bars(grid, SHOR_LEFT, SHOR_BASE, amplitudes, SHOR_SCALE, colours)
    return grid


def _factored(p: int, q: int) -> list[list[RGB]]:
    """15 above, and its factors below."""
    canvas = render.Canvas()
    canvas.text((SIZE - render.BIG.width(str(N))) // 2, 2, str(N), WHITE, render.BIG)
    small, large = sorted((p, q))
    text_width = render.SMALL.width(str(small)) + 2 + 3 + 2 + render.SMALL.width(str(large))
    left = (SIZE - text_width) // 2
    left += canvas.text(left, 12, str(small), YELLOW) + 2
    canvas.bitmap(left, 13, CROSS, {"#": WHITE})
    canvas.text(left + 5, 12, str(large), YELLOW)
    return canvas.grid()


# Quantum walk ------------------------------------------------------------------------

WALK_STEPS = 20
WALK_FRAMES = 5  # frames per step
WALK_SCALE = 60  # rows for a probability of 1
QUANTUM, CLASSICAL = hue(285), hue(35)


# How the coin starts, (left, right) amplitudes: (|L> + i|R>)/sqrt(2) walks evenly
# both ways; |L> or |R> alone sends most of the walker one way.
COINS = ((1 / math.sqrt(2), 1j / math.sqrt(2)), (1, 0), (0, 1))


def quantum_walk(steps: int, coin: tuple[complex, complex] = COINS[0]) -> list[float]:
    """The probability of each position -steps..steps after a Hadamard walk: a coin
    qubit (left or right) put through a Hadamard gate, then the walker moved by
    it, in superposition."""
    size = 2 * steps + 1
    left = [0j] * size
    right = [0j] * size
    left[steps], right[steps] = coin
    for _ in range(steps):
        new_left, new_right = [0j] * size, [0j] * size
        for i in range(size):
            a, b = (left[i] + right[i]) / math.sqrt(2), (left[i] - right[i]) / math.sqrt(2)
            if i > 0:
                new_left[i - 1] += a
            if i < size - 1:
                new_right[i + 1] += b
        left, right = new_left, new_right
    return [abs(p) ** 2 + abs(q) ** 2 for p, q in zip(left, right, strict=True)]


def classical_walk(steps: int) -> list[float]:
    """The same for a coin tossed at every step: the binomial distribution."""
    return [
        math.comb(steps, (steps + k) // 2) / 2**steps if (steps + k) % 2 == 0 else 0.0
        for k in range(-steps, steps + 1)
    ]


def _bins(probabilities: list[float]) -> list[float]:
    """Positions in pairs, so the walk's every-other-position pattern evens out:
    SIZE bins centred on the start."""
    steps = (len(probabilities) - 1) // 2
    bins = [0.0] * SIZE
    for k, p in enumerate(probabilities):
        column = (k - steps + SIZE) // 2
        if 0 <= column < SIZE:
            bins[column] += p
    return bins


def walk(rng: random.Random) -> Frames:
    """A quantum walk (purple, above) and a classical random walk (orange, below)
    starting together in the middle. The classical walker drifts a distance of
    about the square root of its steps; the quantum one interferes with itself and
    races outwards in peaks, a distance in proportion to the steps. How its coin
    starts decides whether it goes both ways evenly or mostly one way."""
    while True:
        coin = rng.choice(COINS)
        for step in range(WALK_STEPS + 1):
            grid = _blank()
            quantum, classical = _bins(quantum_walk(step, coin)), _bins(classical_walk(step))
            for x in range(SIZE):
                for r in range(min(round(quantum[x] * WALK_SCALE), 9)):
                    grid[8 - r][x] = QUANTUM
                for r in range(min(round(classical[x] * WALK_SCALE), 9)):
                    grid[SIZE - 1 - r][x] = CLASSICAL
            for _ in range(WALK_FRAMES if step < WALK_STEPS else 50):
                yield grid


# Bernstein-Vazirani ------------------------------------------------------------------

BITS = 4
DIAL_ROW = 4  # centre row of the dials
DIALS = tuple(2 + 5 * i for i in range(BITS))  # centre columns
RING = ((-2, 0), (2, 0), (0, -2), (0, 2), (-2, -1), (-2, 1), (2, -1), (2, 1),
        (-1, -2), (1, -2), (-1, 2), (1, 2))  # fmt: skip
RING_COLOUR = hue(230)
HADAMARD, ORACLE = hue(55), hue(300)
GATE_ROW = 8
RESULT_ROW = 11
QUERY_ROW = 18
TURN_FRAMES = 12

Vector = tuple[float, float, float]  # a qubit's Bloch vector (x, y, z)


def rotate(v: Vector, axis: Vector, angle: float) -> Vector:
    """`v` turned by `angle` about the unit vector `axis` (Rodrigues' formula)."""
    x, y, z = v
    ax, ay, az = axis
    cos, sin = math.cos(angle), math.sin(angle)
    dot = x * ax + y * ay + z * az
    cross = (ay * z - az * y, az * x - ax * z, ax * y - ay * x)
    return tuple(
        c * cos + k * sin + a * dot * (1 - cos)
        for c, k, a in zip(v, cross, (ax, ay, az), strict=True)
    )  # type: ignore[return-value]


H_AXIS = (1 / math.sqrt(2), 0.0, 1 / math.sqrt(2))  # a Hadamard is half a turn about it
Z_AXIS = (0.0, 0.0, 1.0)  # the oracle's phase flip is half a turn about z


def secret(rng: random.Random) -> Frames:
    """Bernstein-Vazirani: the oracle hides a string s of four bits and answers
    s.x mod 2 for any x. Each qubit is a Bloch dial seen from the side: up is |0>,
    down |1>, right |+>. Hadamards (yellow) turn every qubit to |+>; the single
    query to the oracle (purple) flips the phase of those where s has a 1, which
    turns them to |->, passing through the middle of the dial; Hadamards again, and
    a measurement reads s off, all at once. A classical computer needs four queries."""
    while True:
        hidden = [rng.randrange(2) for _ in range(BITS)]
        if not any(hidden):
            continue
        state: list[Vector] = [(0.0, 0.0, 1.0)] * BITS
        queries = 0
        yield from _hold(state, None, queries, None, 4)
        for gate in ("H", "oracle", "H"):
            start = list(state)
            if gate == "oracle":
                queries += 1
            for frame in range(1, TURN_FRAMES + 1):
                angle = math.pi * _ease(frame / TURN_FRAMES)
                state = [
                    rotate(v, H_AXIS, angle)
                    if gate == "H"
                    else rotate(v, Z_AXIS, angle)
                    if bit
                    else v
                    for v, bit in zip(start, hidden, strict=True)
                ]
                yield _secret_frame(state, gate, queries, None)
            yield from _hold(state, None, queries, None, 6)
        found = [round((1 - v[2]) / 2) for v in state]  # z = -1 is |1>, certainly
        yield from _hold(state, None, queries, found, 24)


def _hold(
    state: list[Vector], gate: str | None, queries: int, found: list[int] | None, frames: int
) -> Frames:
    grid = _secret_frame(state, gate, queries, found)
    for _ in range(frames):
        yield grid


def _secret_frame(state: list[Vector], gate: str | None, queries: int,
                  found: list[int] | None) -> list[list[RGB]]:  # fmt: skip
    canvas = render.Canvas()
    for centre, (x, _, z) in zip(DIALS, state, strict=True):
        for dx, dy in RING:
            canvas.set(centre + dx, DIAL_ROW + dy, RING_COLOUR)
        canvas.set(centre, DIAL_ROW, WHITE)
        canvas.set(centre + round(x), DIAL_ROW - round(z), WHITE)
        canvas.set(centre + round(2 * x), DIAL_ROW - round(2 * z), YELLOW)
    if gate:
        colour = HADAMARD if gate == "H" else ORACLE
        left = DIALS[0] - 2 if gate == "H" else 0
        width = DIALS[-1] + 3 - left if gate == "H" else SIZE
        canvas.fill(left, GATE_ROW, width, 1, colour)
    if found:
        for centre, bit in zip(DIALS, found, strict=True):
            canvas.text(centre - 1, RESULT_ROW, str(bit), WHITE if bit else RING_COLOUR)
    for i in range(queries):
        canvas.set(9 + 2 * i, QUERY_ROW, ORACLE)
    return canvas.grid()


# Teleportation -----------------------------------------------------------------------
#
# Three qubits as a state vector of 8 amplitudes; qubit 0 is the lowest bit. Each
# dial shows a qubit's own Bloch vector, worked out from the whole state, so while a
# qubit is entangled its pointer shrinks towards the middle: on its own it is in no
# definite direction at all.

Matrix = tuple[tuple[complex, complex], tuple[complex, complex]]
TELEPORT_DIALS = (2, 8, 17)  # Alice's message and her half of the pair; Bob's half
CLASSICAL = hue(30)
BIT_ROW = 9


def apply(
    state: list[complex], matrix: Matrix, target: int, control: int | None = None
) -> list[complex]:
    """`matrix` on qubit `target`, only where qubit `control` (if any) is 1."""
    new = list(state)
    bit = 1 << target
    for i in range(len(state)):
        if i & bit or (control is not None and not i >> control & 1):
            continue
        a, b = state[i], state[i | bit]
        new[i] = matrix[0][0] * a + matrix[0][1] * b
        new[i | bit] = matrix[1][0] * a + matrix[1][1] * b
    return new


def turn(axis: Vector, angle: float) -> Matrix:
    """The rotation of a qubit by `angle` about a Bloch `axis`: exp(-i angle/2 n.sigma)."""
    x, y, z = axis
    c, s = math.cos(angle / 2), math.sin(angle / 2)
    return ((c - 1j * s * z, -1j * s * (x - 1j * y)), (-1j * s * (x + 1j * y), c + 1j * s * z))


def flip(angle: float) -> Matrix:
    """Part way to an X gate: a turn about x times the phase that makes the whole
    turn exactly X. Controlled, a plain turn would also shift the control's phase."""
    phase = cmath.exp(1j * angle / 2)
    (a, b), (c, d) = turn(X_AXIS, angle)
    return ((phase * a, phase * b), (phase * c, phase * d))


def bloch(state: list[complex], qubit: int) -> Vector:
    """A qubit's own Bloch vector: <X>, <Y> and <Z> on the whole state."""
    bit = 1 << qubit
    x = y = z = 0.0
    for i, a in enumerate(state):
        if i & bit:
            z -= abs(a) ** 2
            continue
        z += abs(a) ** 2
        pair = a.conjugate() * state[i | bit]
        x += 2 * pair.real
        y += 2 * pair.imag
    return x, y, z


def measure(state: list[complex], qubit: int, rng: random.Random) -> tuple[int, list[complex]]:
    """Measure a qubit: 1 with the probability of its 1 states, then the state
    collapses to the outcome's part, normalised."""
    bit = 1 << qubit
    one = sum(abs(a) ** 2 for i, a in enumerate(state) if i & bit)
    outcome = int(rng.random() < one)
    kept = [a if bool(i & bit) == bool(outcome) else 0j for i, a in enumerate(state)]
    norm = math.sqrt(sum(abs(a) ** 2 for a in kept))
    return outcome, [a / norm for a in kept]


X_AXIS = (1.0, 0.0, 0.0)


def teleport(rng: random.Random) -> Frames:
    """Quantum teleportation. Alice's first qubit (left) holds a random state. A
    Hadamard and a CNOT entangle her second qubit with Bob's (right): both pointers
    shrink to nothing. Alice entangles her message with her half, turns it with a
    Hadamard and measures both her qubits, getting two random bits. They travel to
    Bob the ordinary way (orange); depending on them he flips his qubit about x
    and z, and it points exactly where Alice's message did, which is now gone."""
    while True:
        message = rotate((0.0, 0.0, 1.0), (0.0, 1.0, 0.0), rng.uniform(0.4, 2.7))
        message = rotate(message, (0.0, 0.0, 1.0), rng.uniform(0, 2 * math.pi))
        state = [1 + 0j] + [0j] * 7
        state = apply(state, _towards(message), 0)
        bits: list[int | None] = [None, None]
        yield from _teleport_hold(state, None, bits, 0, 10)
        for gate, target, control in (
            ("H", 1, None),
            ("CNOT", 2, 1),
            ("CNOT", 1, 0),
            ("H", 0, None),
        ):
            start = state
            for frame in range(1, TURN_FRAMES + 1):
                angle = math.pi * _ease(frame / TURN_FRAMES)
                matrix = turn(H_AXIS, angle) if gate == "H" else flip(angle)
                state = apply(start, matrix, target, control)
                yield _teleport_frame(state, (gate, target, control), bits, 0)
            yield from _teleport_hold(state, None, bits, 0, 4)
        for qubit in (0, 1):
            bits[qubit], state = measure(state, qubit, rng)
            yield from _teleport_hold(state, None, bits, 0, 6)
        for step in range(1, 11):  # the two bits fly to Bob
            yield _teleport_frame(state, None, bits, step / 10)
        for axis, bit in ((X_AXIS, bits[1]), ((0.0, 0.0, 1.0), bits[0])):
            if not bit:
                continue
            start = state
            for frame in range(1, TURN_FRAMES + 1):
                state = apply(start, turn(axis, math.pi * _ease(frame / TURN_FRAMES)), 2)
                yield _teleport_frame(state, ("fix", 2, None), bits, 1)
        yield from _teleport_hold(state, None, bits, 1, 40)


def _towards(v: Vector) -> Matrix:
    """A rotation that turns |0> (straight up) to the Bloch vector `v`."""
    x, y, z = v
    theta, phi = math.acos(max(-1.0, min(1.0, z))), math.atan2(y, x)
    return (
        (complex(math.cos(theta / 2)), -cmath.exp(-1j * phi) * math.sin(theta / 2)),
        (cmath.exp(1j * phi) * math.sin(theta / 2), cmath.exp(0j) * math.cos(theta / 2)),
    )


def _teleport_hold(
    state: list[complex],
    gate: tuple[str, int, int | None] | None,
    bits: list[int | None],
    flight: float,
    frames: int,
) -> Frames:
    grid = _teleport_frame(state, gate, bits, flight)
    for _ in range(frames):
        yield grid


def _teleport_frame(
    state: list[complex],
    gate: tuple[str, int, int | None] | None,
    bits: list[int | None],
    flight: float,
) -> list[list[RGB]]:
    canvas = render.Canvas()
    for y in range(0, 12, 2):  # Alice and Bob are far apart
        canvas.set(12, y, RING_COLOUR)
    for qubit, centre in enumerate(TELEPORT_DIALS):
        x, _, z = bloch(state, qubit)
        for dx, dy in RING:
            canvas.set(centre + dx, DIAL_ROW + dy, RING_COLOUR)
        canvas.set(centre, DIAL_ROW, WHITE)
        canvas.set(centre + round(x), DIAL_ROW - round(z), WHITE)
        canvas.set(centre + round(2 * x), DIAL_ROW - round(2 * z), YELLOW)
    if gate:
        name, target, control = gate
        colour = HADAMARD if name == "H" else ORACLE
        canvas.fill(TELEPORT_DIALS[target] - 2, GATE_ROW, 5, 1, colour)
        if control is not None:
            left, right = sorted((TELEPORT_DIALS[control], TELEPORT_DIALS[target]))
            for x in range(left, right + 1):
                canvas.set(x, GATE_ROW, colour)
            canvas.set(TELEPORT_DIALS[control], GATE_ROW + 1, colour)  # the control's dot
    for qubit, bit in enumerate(bits):
        if bit is None:
            continue
        start = TELEPORT_DIALS[qubit]
        x = round(start + (TELEPORT_DIALS[2] - 3 + 4 * qubit - start) * flight)
        canvas.text(x - 1, RESULT_ROW, str(bit), WHITE if bit else RING_COLOUR)
        if 0 < flight < 1:
            canvas.set(x, BIT_ROW, CLASSICAL)
    return canvas.grid()
