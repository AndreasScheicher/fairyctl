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
