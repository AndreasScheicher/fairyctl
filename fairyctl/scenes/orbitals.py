"""The hydrogen atom's orbitals, found one measurement at a time.

Each orbital's wavefunction is the exact solution of the Schrödinger equation for
hydrogen: a radial part (a Laguerre polynomial times an exponential) and an angular
part (a spherical harmonic). The picture is a slice through the nucleus with the z
axis up. Each frame measures where the electron is a few times, each with
probability |psi|^2, and the dots pile up into the cloud the theory predicts.
"""

from __future__ import annotations

import bisect
import itertools
import math
import random
from collections.abc import Iterator
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue, ramp

SIZE = curtain.CURTAIN_COLUMNS
CENTRE = (SIZE - 1) / 2 + 1  # the nucleus a pixel right and down, clear of the name
Frames = Iterator[curtain.Grid]

ORBITALS = (  # (n, l, m): 1s, 2s, 2p, 3s, 3p, 3d z^2, 3d xz, 4f z^3, 4f xz^2
    (1, 0, 0),
    (2, 0, 0),
    (2, 1, 0),
    (3, 0, 0),
    (3, 1, 0),
    (3, 2, 0),
    (3, 2, 1),
    (4, 3, 0),
    (4, 3, 1),
)
# The orbital's name in the top-left corner: its shell and its letter for l, in a
# colour the cloud never takes.
LETTERS = {  # 3 x 5, for l = 0, 1, 2, 3
    "s": (".##", "#..", ".#.", "..#", "##."),
    "p": ("##.", "#.#", "##.", "#..", "#.."),
    "d": ("..#", "..#", ".##", "#.#", ".##"),
    "f": (".##", "#..", "##.", "#..", "#.."),
}
LABEL = hue(140)
MEASUREMENTS = 8  # a frame
MEASURING = 100  # frames of measurements for each orbital
SHOWING = 30  # frames to show the finished cloud


def laguerre(k: int, alpha: float, x: float) -> float:
    """The generalised Laguerre polynomial L_k^alpha(x), by its recurrence."""
    if k == 0:
        return 1.0
    previous, current = 1.0, 1 + alpha - x
    for i in range(1, k):
        previous, current = (
            current,
            ((2 * i + 1 + alpha - x) * current - (i + alpha) * previous) / (i + 1),
        )
    return current


def legendre(l: int, m: int, x: float) -> float:  # noqa: E741 (l is the physicists' name)
    """The associated Legendre function P_l^m(x) for 0 <= m <= l (sign left out,
    as only the square matters here)."""
    p = 1.0
    if m > 0:
        p = math.prod(range(1, 2 * m, 2)) * (1 - x * x) ** (m / 2)
    if l == m:
        return p
    previous, current = p, x * (2 * m + 1) * p
    for i in range(m + 2, l + 1):
        previous, current = current, (x * (2 * i - 1) * current - (i + m - 1) * previous) / (i - m)
    return current


def psi(n: int, l: int, m: int, x: float, z: float) -> float:  # noqa: E741
    """The (real) wavefunction at (x, 0, z), in Bohr radii, without normalising."""
    r = math.hypot(x, z)
    rho = 2 * r / n
    radial = math.exp(-rho / 2) * rho**l * laguerre(n - l - 1, 2 * l + 1, rho)
    cos_theta = z / r if r else 1.0
    angular = legendre(l, m, cos_theta) * (1 if x >= 0 or m % 2 == 0 else -1)
    return radial * angular


def extent(n: int) -> float:
    """How many Bohr radii from the nucleus to the picture's edge for shell n."""
    return 1.5 * n * n + 1.5


@cache
def density(n: int, l: int, m: int) -> tuple[float, ...]:  # noqa: E741
    """|psi|^2 at each pixel, row by row, scaled so the largest is 1."""
    scale = extent(n) / (SIZE / 2)
    values = []
    for py in range(SIZE):
        for px in range(SIZE):
            # Four samples a pixel, so a node through a pixel's middle doesn't hide it.
            total = 0.0
            for dx, dy in itertools.product((-0.25, 0.25), repeat=2):
                total += psi(n, l, m, (px + dx - CENTRE) * scale, (CENTRE - py - dy) * scale) ** 2
            values.append(total)
    top = max(values)
    return tuple(v / top for v in values)


def orbitals(rng: random.Random) -> Frames:
    """Hydrogen's orbitals (1s, 2s, 2p, 3s, 3p, two 3d and two 4f) built up from
    measurements: each frame finds the electron a few times (white), each time with
    probability |psi|^2, and the dots pile up into the orbital's cloud, its nodes
    staying dark. Colour shows how often it was found there, and the orbital's
    name (2p, 3d and so on) is in the top-left corner."""
    while True:
        for orbital in ORBITALS:
            weights = list(itertools.accumulate(density(*orbital)))
            counts = [0] * (SIZE * SIZE)
            for frame in range(MEASURING + SHOWING):
                found = []
                if frame < MEASURING:
                    for _ in range(MEASUREMENTS):
                        spot = bisect.bisect(weights, rng.random() * weights[-1])
                        spot = min(spot, len(counts) - 1)
                        counts[spot] += 1
                        found.append(spot)
                yield _cloud(counts, found, orbital)


def name(orbital: tuple[int, int, int]) -> str:
    """The orbital's usual name without its m: 1s, 2p, 3d, 4f."""
    n, l, _ = orbital  # noqa: E741
    return f"{n}{'spdf'[l]}"


def _cloud(counts: list[int], found: list[int], orbital: tuple[int, int, int]) -> curtain.Grid:
    canvas = render.Canvas()
    most = max(counts) or 1
    for spot, count in enumerate(counts):
        if count:
            canvas.set(spot % SIZE, spot // SIZE, ramp(250, 420, math.sqrt(count / most)))
    for spot in found:
        canvas.set(spot % SIZE, spot // SIZE, WHITE)
    shell, letter = name(orbital)
    canvas.fill(0, 0, 8, 6, OFF)  # a dark corner, so the name stands out
    canvas.text(0, 0, shell, LABEL)
    canvas.bitmap(4, 0, LETTERS[letter], {"#": LABEL})
    return canvas.grid()
