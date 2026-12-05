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

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE

SIZE = curtain.CURTAIN_COLUMNS
CELLS = 2  # grid cells along each side of a pixel
N = SIZE * CELLS
DT = 0.25  # stable while DT * (4 + highest potential) < 2
STEPS = 7  # time steps per frame
HILLS = (4, 7)  # how many hills and wells a landscape has
HEIGHT = (-0.22, 0.5)  # their heights; the walls (outlines) are those above the energy
SIGMA = 5.0  # cells: the width of a fresh packet
WAVENUMBER = (0.5, 0.7)  # radians per cell: wavelengths of 9 to 12 cells, 4 to 6 pixels
# Phase as colour, the way water waves look: cyan at the crests (psi real and
# positive), through blue, to violet in the troughs, shading finely between.
WAVE_HUES = (182, 278)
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


def wave_colour(re: float, im: float) -> RGB:
    """The colour for psi's phase: cyan where it is real and positive (a crest),
    violet where real and negative (a trough), and blue half way."""
    size = math.hypot(re, im) or 1.0
    return render.ramp(*WAVE_HUES, (1 - re / size) / 2)


def _draw(box: Box, walls: set[tuple[int, int]], t: float) -> curtain.Grid:
    """Phase as colour (wave_colour) where the particle is likely to be, relative to
    the overall rotation e^(-iEt), which no measurement could ever see."""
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
                row.append(wave_colour(re, im))
            else:
                row.append(WHITE if (px, py) in walls else OFF)
        grid.append(row)
    return grid


# Tunnelling: the same equation in one dimension, drawn as a graph ----------------------
#
# Position runs across. Below, the potential is a white line (the textbook picture
# of a landscape: hills, a raised plateau, wells), drawn so that the wave's energy
# is the row the wave stands on. Above that row, |psi| is the height of each column
# and the phase its colour. Where the line rises above the wave's row, the wave
# could not go at all classically: there it dies away, and some of it comes out the
# other side. Over a plateau below its energy the wave slows and its wavelength
# grows; across a well it speeds up and the wavelength shrinks; at every change
# some of it reflects and interferes with the incoming wave. The line is short and
# its ends reflect, so the wave never spreads out evenly the way the 2D one does: a
# measurement simply comes after a while.

LINE_CELLS = 4  # grid cells per column
M = SIZE * LINE_CELLS
LINE_DT = 0.5  # stable while LINE_DT * (2 + highest potential) < 2
LINE_STEPS = 16  # time steps per frame
LINE_SIGMA = 10.0  # cells: the width of a fresh packet
LINE_K = (0.2, 0.28)  # radians per cell: wavelengths of 5.5 to 8 columns
TRANSMISSION = (0.08, 0.6)  # how much of the wave a single barrier lets through
LINE_FRAMES = (150, 250)  # frames before a measurement: 15 to 25 s at 10 fps
ENERGY_ROW = 12  # the wave stands on this row: its energy on the potential's scale
ROWS_PER_ENERGY = 3  # rows from zero potential (row 15) up to the wave's energy
PEAK_ROWS = 9  # a fresh packet's highest column, in rows above ENERGY_ROW
FREE_COLUMNS = 6  # flat at the left, for the packet to start in
END_COLUMNS = 3  # flat at least at the right
WIDTHS = {"barrier": (3, 4), "plateau": (3, 5), "well": (2, 4)}  # in columns

Region = tuple[int, int, float]  # first cell, width in cells, potential


def transmission(energy: float, height: float, width: float) -> float:
    """How much of a plane wave with `energy` gets through a rectangular barrier."""
    kappa = math.sqrt(2 * (height - energy))
    return 1 / (1 + height**2 * math.sinh(kappa * width) ** 2 / (4 * energy * (height - energy)))


def barrier_height(rng: random.Random, energy: float, width: int) -> float:
    """A height above `energy` for a barrier `width` cells wide that lets some of
    the wave through: the wider it is, the closer to the energy it has to be."""
    while True:
        height = energy * rng.uniform(1.02, 1.6)
        if TRANSMISSION[0] < transmission(energy, height, width) < TRANSMISSION[1]:
            return height


def regions(rng: random.Random, energy: float) -> list[Region]:
    """Two or three stretches of different potential with flat ground between them,
    always with at least one barrier to tunnel through, room at the left end for
    the packet to start in and some at the right for it to come out into."""
    kinds = rng.sample(["barrier", "plateau", "well", "barrier"], rng.randint(2, 3))
    if "barrier" not in kinds:
        kinds[0] = "barrier"
    widths = [rng.randint(*WIDTHS[kind]) for kind in kinds]
    gaps = [1] * len(kinds) + [END_COLUMNS]  # before each region, and after the last
    room = SIZE - FREE_COLUMNS - sum(widths) - sum(gaps)
    while room < 0:  # too wide to fit: narrow the widest
        widths[widths.index(max(widths))] -= 1
        room += 1
    chosen = list(zip(kinds, widths, strict=True))
    for _ in range(room):
        gaps[rng.randrange(len(gaps))] += 1
    column = FREE_COLUMNS
    result = []
    for (kind, width), gap in zip(chosen, gaps, strict=False):
        column += gap
        cells = width * LINE_CELLS
        if kind == "barrier":
            height = barrier_height(rng, energy, cells)
        elif kind == "plateau":
            height = energy * rng.choice((0.5, 0.75))
        else:
            height = -energy * rng.choice((0.5, 0.75, 1.0))
        result.append((column * LINE_CELLS, cells, height))
        column += width
    return result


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


def profile(potential: list[float], energy: float) -> list[int]:
    """The row of the potential line in each column: the wave's energy on ENERGY_ROW,
    zero ROWS_PER_ENERGY rows lower."""
    rows = []
    for column in range(SIZE):
        cells = potential[column * LINE_CELLS : (column + 1) * LINE_CELLS]
        level = sum(cells) / len(cells) / energy
        rows.append(min(max(round(ENERGY_ROW + (1 - level) * ROWS_PER_ENERGY), 0), SIZE - 1))
    return rows


def tunnelling(rng: random.Random) -> Iterator[curtain.Grid]:
    """Endless frames: a packet crossing a landscape, measured after 15 to 25 seconds
    and relaunched from where it was found, with a new landscape every few measurements."""
    measurements = 0
    x = 0
    while True:
        if measurements % MEASUREMENTS_PER_LANDSCAPE == 0:
            k = rng.uniform(*LINE_K)
            energy = k * k / 2
            potential = [0.0] * M
            for start, width, height in regions(rng, energy):
                potential[start : start + width] = [height] * width
            if rng.random() < 0.5:  # the landscape facing the other way
                potential.reverse()
            line = Line(potential)
            rows = profile(potential, energy)
            flat = [i for i in range(12, M - 12) if not any(potential[i - 10 : i + 11])]
            x = rng.choice(flat)  # a fresh landscape: start on flat ground
        line.launch(x, k if x < M / 2 else -k)  # towards the middle
        scale = PEAK_ROWS / max(a for a, _, _ in line.columns())
        t = 0.0
        for _ in range(rng.randint(*LINE_FRAMES)):
            yield _draw_line(line, rows, scale, t)
            line.step()
            t += LINE_STEPS * LINE_DT
        x = min(max(line.measure(rng), 12), M - 13)
        flash = _draw_potential(rows)
        for y in range(ENERGY_ROW - PEAK_ROWS + 1, ENERGY_ROW + 1):
            flash[y][x // LINE_CELLS] = WHITE
        for _ in range(FLASH_FRAMES):
            yield flash
        measurements += 1


def _draw_potential(rows: list[int], grid: curtain.Grid | None = None) -> curtain.Grid:
    """The potential as a white line, with an upright piece where it steps, on the
    higher side, so a barrier reads as a block. Drawn over the wave, if given."""
    grid = grid or [[OFF] * SIZE for _ in range(SIZE)]
    for x, row in enumerate(rows):
        grid[row][x] = WHITE
        if x and row != rows[x - 1]:
            column = x if row < rows[x - 1] else x - 1
            for y in range(min(row, rows[x - 1]), max(row, rows[x - 1]) + 1):
                grid[y][column] = WHITE
    return grid


def _draw_line(line: Line, rows: list[int], scale: float, t: float) -> curtain.Grid:
    turn = line.energy * t
    cos, sin = math.cos(turn), math.sin(turn)
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for x, (amplitude, re, im) in enumerate(line.columns()):
        height = min(round(amplitude * scale), ENERGY_ROW + 1)
        colour = wave_colour(re * cos - im * sin, re * sin + im * cos)
        for y in range(ENERGY_ROW - height + 1, ENERGY_ROW + 1):
            grid[y][x] = colour
    return _draw_potential(rows, grid)
