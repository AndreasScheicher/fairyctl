"""A quantum particle in a box with a random landscape: the Schrödinger equation, live.

The time-dependent Schrödinger equation (with hbar = m = 1 and one grid cell as
the unit of length) is solved on a 40 x 40 grid, two cells per pixel, with hard
walls round the edge. Visscher's method keeps the real part of the wavefunction at
whole time steps and the imaginary part half a step later, and updates each from
the other. It is simple, explicit and conserves probability very well when
dt * (largest energy) < 2.

The packet bounces off hills higher than its energy (or tunnels through them),
speeds up across wells, and interferes with its own reflections. Once it has
spread through the box, a measurement finds the particle somewhere, with
probability |psi|^2, and the wavefunction collapses to a new packet there.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue

SIZE = curtain.CURTAIN_COLUMNS
CELLS = 2  # grid cells along each side of a pixel
N = SIZE * CELLS
DT = 0.25  # stable while DT * (4 + highest potential) < 2
STEPS = 4  # time steps per frame
HILLS = (4, 7)  # how many hills and wells a landscape has
HEIGHT = (-0.6, 1.4)  # their heights; the walls (outlines) are those above the energy
SIGMA = 3.5  # cells: the width of a fresh packet
WAVENUMBER = (0.8, 1.2)  # radians per cell: wavelengths of 5 to 8 cells
SPREAD = 0.4  # share of the box the particle can be found in before it is measured
MAX_FRAMES = 400  # measure anyway after this long: 40 s at 10 fps
SHOWN = 0.12  # a pixel lights up above this share of the densest pixel
FLASH_FRAMES = 4  # how long a measurement's white dot shows
MEASUREMENTS_PER_LANDSCAPE = 3


def landscape(rng: random.Random) -> list[float]:
    """A random potential: smooth hills and wells, as a flat list of N * N cells."""
    bumps = [
        (
            rng.uniform(4, N - 5),
            rng.uniform(4, N - 5),
            rng.uniform(3, 6),
            rng.uniform(*HEIGHT),
        )
        for _ in range(rng.randint(*HILLS))
    ]
    v = []
    for y in range(N):
        for x in range(N):
            v.append(
                sum(
                    h * math.exp(-((x - bx) ** 2 + (y - by) ** 2) / (2 * w * w))
                    for bx, by, w, h in bumps
                )
            )
    return [max(HEIGHT[0], min(HEIGHT[1], value)) for value in v]


class Box:
    """The wavefunction psi = re + i * im on the grid, with zero at the walls."""

    def __init__(self, potential: list[float]) -> None:
        self.v = potential
        self.re = [0.0] * (N * N)
        self.im = [0.0] * (N * N)
        self.inside = [y * N + x for y in range(1, N - 1) for x in range(1, N - 1)]
        self._inside = set(self.inside)
        self.energy = 0.0

    def launch(self, x: float, y: float, kx: float, ky: float, sigma: float = SIGMA) -> None:
        """A Gaussian wave packet at (x, y) moving with wave vector (kx, ky)."""
        for i in range(N * N):
            cx, cy = i % N, i // N
            if i not in self._inside:
                self.re[i] = self.im[i] = 0.0
                continue
            envelope = math.exp(-((cx - x) ** 2 + (cy - y) ** 2) / (4 * sigma * sigma))
            phase = kx * cx + ky * cy
            self.re[i] = envelope * math.cos(phase)
            self.im[i] = envelope * math.sin(phase)
        norm = math.sqrt(sum(r * r + m * m for r, m in zip(self.re, self.im, strict=True)))
        self.re = [r / norm for r in self.re]
        self.im = [m / norm for m in self.im]
        self.energy = self._energy()

    def _h(self, f: list[float], i: int) -> float:
        """(H f) at cell i: -1/2 times the Laplacian of f, plus V f."""
        return (2 + self.v[i]) * f[i] - 0.5 * (f[i - 1] + f[i + 1] + f[i - N] + f[i + N])

    def _energy(self) -> float:
        return sum(
            self.re[i] * self._h(self.re, i) + self.im[i] * self._h(self.im, i) for i in self.inside
        )

    def step(self) -> None:
        re, im, v = self.re, self.im, self.v
        for _ in range(STEPS):
            for i in self.inside:
                re[i] += DT * (
                    (2 + v[i]) * im[i] - 0.5 * (im[i - 1] + im[i + 1] + im[i - N] + im[i + N])
                )
            for i in self.inside:
                im[i] -= DT * (
                    (2 + v[i]) * re[i] - 0.5 * (re[i - 1] + re[i + 1] + re[i - N] + re[i + N])
                )

    def density(self) -> list[float]:
        return [r * r + m * m for r, m in zip(self.re, self.im, strict=True)]

    def spread(self) -> float:
        """The share of the box the particle is spread over (the participation ratio)."""
        density = self.density()
        total = sum(density)
        return total * total / sum(p * p for p in density) / len(self.inside)

    def measure(self, rng: random.Random) -> tuple[int, int]:
        """Where a position measurement finds the particle: a cell, chosen by |psi|^2."""
        (i,) = rng.choices(range(N * N), weights=self.density())
        return i % N, i // N


def frames(rng: random.Random) -> Iterator[curtain.Grid]:
    """Endless frames: a packet bouncing round a random landscape, measured and
    relaunched whenever it has spread through the box."""
    potential = landscape(rng)
    box = Box(potential)
    measurements = 0
    x, y = rng.uniform(8, N - 9), rng.uniform(8, N - 9)
    while True:
        angle = rng.uniform(0, 2 * math.pi)
        k = rng.uniform(*WAVENUMBER)
        box.launch(x, y, k * math.cos(angle), k * math.sin(angle))
        walls = _walls(potential, box.energy)
        t = 0.0
        for frame in range(MAX_FRAMES):
            yield _draw(box, walls, t)
            box.step()
            t += STEPS * DT
            if frame > 20 and box.spread() > SPREAD:
                break
        x, y = box.measure(rng)
        dot = [[OFF] * SIZE for _ in range(SIZE)]
        dot[y // CELLS][x // CELLS] = WHITE
        for _ in range(FLASH_FRAMES):
            yield dot
        measurements += 1
        if measurements % MEASUREMENTS_PER_LANDSCAPE == 0:
            potential = landscape(rng)
            box = Box(potential)
        x = min(max(x, 4), N - 5)  # keep the new packet off the walls
        y = min(max(y, 4), N - 5)


def _walls(potential: list[float], energy: float) -> set[tuple[int, int]]:
    """Pixels on the edge of the regions the packet's energy can't classically reach."""
    blocked = {
        (px, py)
        for py in range(SIZE)
        for px in range(SIZE)
        if sum(
            potential[(py * CELLS + dy) * N + px * CELLS + dx]
            for dy in range(CELLS)
            for dx in range(CELLS)
        )
        / (CELLS * CELLS)
        > energy
    }
    return {
        (px, py)
        for px, py in blocked
        if any((px + dx, py + dy) not in blocked for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    }


def _draw(box: Box, walls: set[tuple[int, int]], t: float) -> curtain.Grid:
    """Phase as colour where the particle is likely to be, relative to the overall
    rotation e^(-iEt), which no measurement could ever see."""
    turn = box.energy * t
    cos, sin = math.cos(turn), math.sin(turn)
    pixels = []
    for py in range(SIZE):
        for px in range(SIZE):
            re = im = weight = 0.0
            for dy in range(CELLS):
                for dx in range(CELLS):
                    i = (py * CELLS + dy) * N + px * CELLS + dx
                    re += box.re[i]
                    im += box.im[i]
                    weight += box.re[i] ** 2 + box.im[i] ** 2
            pixels.append((weight, re * cos - im * sin, re * sin + im * cos))
    densest = max(weight for weight, _, _ in pixels)
    grid: list[list[RGB]] = []
    for py in range(SIZE):
        row = []
        for px in range(SIZE):
            weight, re, im = pixels[py * SIZE + px]
            if weight > SHOWN * densest:
                row.append(hue(math.degrees(math.atan2(im, re))))
            else:
                row.append(WHITE if (px, py) in walls else OFF)
        grid.append(row)
    return grid


# Tunnelling: the same equation in one dimension, drawn as a graph ----------------------
#
# Position runs across, |psi| is the height of each column and the phase its colour,
# with barriers as white walls. Where the wave meets a barrier part of it reflects
# and interferes with the incoming wave (tall and short columns half a wavelength
# apart), and part tunnels in, dying away inside the wall, and out the other side.
# The line is short and its ends reflect, so the wave never spreads out evenly the
# way the 2D one does: a measurement simply comes after a while.

LINE_CELLS = 4  # grid cells per column
M = SIZE * LINE_CELLS
LINE_DT = 0.5  # stable while LINE_DT * (2 + highest potential) < 2
LINE_STEPS = 10  # time steps per frame
LINE_SIGMA = 6.0  # cells: the width of a fresh packet
LINE_K = (0.35, 0.5)  # radians per cell: wavelengths of 3 to 4.5 columns
BARRIER_WIDTHS = (4, 8)  # cells: one or two columns
TRANSMISSION = (0.05, 0.6)  # how much of the wave a single barrier lets through
LINE_FRAMES = (150, 250)  # frames before a measurement: 15 to 25 s at 10 fps
PEAK_ROWS = 13  # a fresh packet's highest column, in rows


def transmission(energy: float, height: float, width: float) -> float:
    """How much of a plane wave with `energy` gets through a rectangular barrier."""
    kappa = math.sqrt(2 * (height - energy))
    return 1 / (1 + height**2 * math.sinh(kappa * width) ** 2 / (4 * energy * (height - energy)))


def barriers(rng: random.Random, energy: float) -> list[tuple[int, int, float]]:
    """One or two barriers (first cell, width, height) that let some of the wave through."""
    while True:
        width = rng.choice(BARRIER_WIDTHS)
        height = energy * rng.uniform(1.05, 1.8)
        if TRANSMISSION[0] < transmission(energy, height, width) < TRANSMISSION[1]:
            break
    if rng.random() < 0.4:  # two barriers with a gap between them: resonant tunnelling
        gap = rng.randrange(8, 20, LINE_CELLS)
        start = (M - 2 * width - gap) // 2 // LINE_CELLS * LINE_CELLS
        return [(start, width, height), (start + width + gap, width, height)]
    start = rng.randrange(28, M - 28 - width, LINE_CELLS)
    return [(start, width, height)]


class Line:
    """psi = re + i * im on a line of M cells, zero at both ends."""

    def __init__(self, potential: list[float]) -> None:
        self.v = potential
        self.re = [0.0] * M
        self.im = [0.0] * M
        self.energy = 0.0

    def launch(self, x: float, k: float, sigma: float = LINE_SIGMA) -> None:
        for i in range(M):
            envelope = 0.0 if i in (0, M - 1) else math.exp(-((i - x) ** 2) / (4 * sigma * sigma))
            self.re[i] = envelope * math.cos(k * i)
            self.im[i] = envelope * math.sin(k * i)
        norm = math.sqrt(sum(self.density()))
        self.re = [r / norm for r in self.re]
        self.im = [m / norm for m in self.im]
        self.energy = self._energy()

    def _energy(self) -> float:
        def h(f: list[float], i: int) -> float:
            return (1 + self.v[i]) * f[i] - 0.5 * (f[i - 1] + f[i + 1])

        return sum(self.re[i] * h(self.re, i) + self.im[i] * h(self.im, i) for i in range(1, M - 1))

    def step(self) -> None:
        re, im, v = self.re, self.im, self.v
        for _ in range(LINE_STEPS):
            for i in range(1, M - 1):
                re[i] += LINE_DT * ((1 + v[i]) * im[i] - 0.5 * (im[i - 1] + im[i + 1]))
            for i in range(1, M - 1):
                im[i] -= LINE_DT * ((1 + v[i]) * re[i] - 0.5 * (re[i - 1] + re[i + 1]))

    def density(self) -> list[float]:
        return [r * r + m * m for r, m in zip(self.re, self.im, strict=True)]

    def measure(self, rng: random.Random) -> int:
        (i,) = rng.choices(range(M), weights=self.density())
        return i

    def columns(self) -> list[tuple[float, float, float]]:
        """For each column: (|psi|, re, im), summed over its cells."""
        result = []
        for column in range(SIZE):
            cells = range(column * LINE_CELLS, (column + 1) * LINE_CELLS)
            weight = sum(self.re[i] ** 2 + self.im[i] ** 2 for i in cells)
            result.append(
                (math.sqrt(weight), sum(self.re[i] for i in cells), sum(self.im[i] for i in cells))
            )
        return result


def tunnelling(rng: random.Random) -> Iterator[curtain.Grid]:
    """Endless frames: a packet meeting barriers, measured after 15 to 25 seconds and
    relaunched from where it was found, with new barriers every few measurements."""
    measurements = 0
    x: float | None = None
    while True:
        if measurements % MEASUREMENTS_PER_LANDSCAPE == 0:
            k = rng.uniform(*LINE_K)
            walls = barriers(rng, k * k / 2)
            potential = [0.0] * M
            for start, width, height in walls:
                for i in range(start, start + width):
                    potential[i] = height
            line = Line(potential)
            wall_columns = {
                i // LINE_CELLS for start, width, _ in walls for i in range(start, start + width)
            }
            first, last = walls[0][0], walls[-1][0] + walls[-1][1]
        if x is None or first - 6 <= x <= last + 6:
            x = (
                rng.uniform(14, first - 14)
                if rng.random() < 0.5
                else rng.uniform(last + 14, M - 14)
            )
        towards = 1 if x < first else -1 if x > last else rng.choice((-1, 1))
        line.launch(x, towards * k)
        scale = PEAK_ROWS / max(a for a, _, _ in line.columns())
        t = 0.0
        for _ in range(rng.randint(*LINE_FRAMES)):
            yield _draw_line(line, wall_columns, scale, t)
            line.step()
            t += LINE_STEPS * LINE_DT
        x = line.measure(rng)
        flash = [[OFF] * SIZE for _ in range(SIZE)]
        for row in flash:
            row[int(x) // LINE_CELLS] = WHITE
        for _ in range(FLASH_FRAMES):
            yield flash
        measurements += 1


def _draw_line(line: Line, walls: set[int], scale: float, t: float) -> curtain.Grid:
    turn = line.energy * t
    cos, sin = math.cos(turn), math.sin(turn)
    grid = [[WHITE if x in walls else OFF for x in range(SIZE)] for _ in range(SIZE)]
    for x, (amplitude, re, im) in enumerate(line.columns()):
        rows = min(round(amplitude * scale), SIZE)
        colour = hue(math.degrees(math.atan2(re * sin + im * cos, re * cos - im * sin)))
        for y in range(SIZE - rows, SIZE):
            grid[y][x] = colour
    return grid
