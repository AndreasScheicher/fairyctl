"""Life, live: an epidemic, predators and prey, and DNA copying itself.

The epidemic is a simulation seeded by a random.Random; Lotka-Volterra and DNA
replication are drawn at any moment of their loop (see live.smooth).
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import WHITE, hue
from fairyctl.scenes import ambient
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
Frames = Iterator[curtain.Grid]


# Epidemic ---------------------------------------------------------------------------
#
# The SIR model on a town of people in a grid: susceptible, infected or recovered
# (and immune). An infected person passes it to each neighbour with a small chance
# a day, and now and then to someone anywhere (people travel), and recovers after
# a few days. Unvaccinated, it sweeps the town; with most people vaccinated, each
# case finds too few to infect and it dies out: herd immunity.

TOWN_ROWS = 14  # the graph is below
CATCH = 0.08  # the chance a day of passing it to each neighbour
TRAVEL = 0.02  # the chance a day that a case infects someone anywhere
ILL_DAYS = 6
VACCINATED = (0.0, 0.7)  # the share vaccinated, a run each
GRAPH_DAYS = 3  # days a column of the graph
SUSCEPTIBLE, INFECTED, RECOVERED, JABBED = hue(210), hue(0), hue(120), hue(280)


EPIDEMIC_KNOBS = (
    Knob(
        "vaccinated",
        "Vaccinated",
        0,
        95,
        5,
        "%",
        hint="Herd immunity: past a threshold each case finds too few people to infect "
        "and it dies out, protecting the unvaccinated too. Here it's about 40%.",
        auto=f"{VACCINATED[0]:.0%}, then {VACCINATED[1]:.0%}, in turn",
    ),
    Knob(
        "catch",
        "Contagiousness",
        1,
        20,
        0.5,
        "% a day",
        hint="The chance a day of passing it to each neighbour. A more contagious "
        "disease needs more vaccinated to stop it: at 12% about 60%.",
    ),
)


def epidemic(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """An epidemic in a town (each pixel a person): the infected (red) pass it to
    their neighbours and now and then to someone far off, then recover (green). Below,
    the shares susceptible (blue), infected and recovered over time. One run nobody is
    vaccinated and it sweeps the town; the next most people are (purple) and it
    fizzles out: herd immunity. A turn of the vaccinated share starts a new run."""
    knobs = knobs or Settings()
    for run in range(10**9):
        yield from _epidemic_run(rng, VACCINATED[run % len(VACCINATED)], knobs)


def _epidemic_run(rng: random.Random, auto: float, knobs: Settings | None = None) -> Frames:
    knobs = knobs or Settings()
    vaccinated = knobs("vaccinated", 100 * auto)
    people = [(x, y) for y in range(TOWN_ROWS) for x in range(SIZE)]
    town = set(people)
    state: dict[tuple[int, int], int | str] = {}  # days ill, "R" or "V"; missing: susceptible
    for spot in people:
        if rng.random() < vaccinated / 100:
            state[spot] = "V"
    for spot in rng.sample([p for p in people if p not in state], 3):
        state[spot] = 0
    history: list[tuple[float, float, float]] = []
    day = 0
    quiet = 0
    while quiet < 30 and knobs("vaccinated", 100 * auto) == vaccinated:
        catch = knobs("catch", 100 * CATCH) / 100
        catching = set()
        for (x, y), s in state.items():
            if not isinstance(s, int):
                continue
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (x + dx, y + dy)
                    if n in town and n not in state and rng.random() < catch:
                        catching.add(n)
            if rng.random() < TRAVEL:
                catching.add(rng.choice(people))
        for spot, s in list(state.items()):
            if isinstance(s, int):
                state[spot] = "R" if s + 1 >= ILL_DAYS else s + 1
        for spot in catching:
            if spot not in state:
                state[spot] = 0
        ill = sum(isinstance(s, int) for s in state.values())
        quiet = quiet + 1 if ill == 0 else 0
        if day % GRAPH_DAYS == 0:
            total = len(people)
            recovered = sum(s == "R" for s in state.values())
            history.append(((total - len(state)) / total, ill / total, recovered / total))
        day += 1
        canvas = render.Canvas()
        for spot in people:
            s = state.get(spot)
            colour = SUSCEPTIBLE
            if s == "V":
                colour = JABBED
            elif s == "R":
                colour = RECOVERED
            elif isinstance(s, int):
                colour = WHITE if s == 0 else INFECTED
            canvas.set(*spot, colour)
        for x, shares in enumerate(history[-SIZE:]):
            for share, colour in zip(shares, (SUSCEPTIBLE, INFECTED, RECOVERED), strict=True):
                canvas.set(x, SIZE - 1 - round(share * (SIZE - TOWN_ROWS - 2)), colour)
        yield canvas.grid()


# Predators and prey -------------------------------------------------------------------
#
# Lotka and Volterra's equations: rabbits breed (x' = ax - bxy) unless eaten, foxes
# starve (y' = dxy - cy) unless they eat. Rabbits boom, then foxes boom on them,
# rabbits crash, then foxes starve, and round again for ever, on a closed loop.

RABBITS_GROW, EATEN, FOXES_GROW, FOXES_DIE = 1.0, 1.0, 0.5, 0.5
START = (1.8, 0.45)  # rabbits and foxes
SERIES_ROWS = 11  # the time series on top; the phase plane below
WINDOW = 1.4  # periods the time series shows
PHASE = (6, 12, 8)  # the phase plane's left column, top row and size
RABBIT, FOX = hue(110), hue(15)


def _lotka_step(x: float, y: float, dt: float) -> tuple[float, float]:
    """One Runge-Kutta step of the equations."""

    def slope(x: float, y: float) -> tuple[float, float]:
        return RABBITS_GROW * x - EATEN * x * y, FOXES_GROW * x * y - FOXES_DIE * y

    k1 = slope(x, y)
    k2 = slope(x + k1[0] * dt / 2, y + k1[1] * dt / 2)
    k3 = slope(x + k2[0] * dt / 2, y + k2[1] * dt / 2)
    k4 = slope(x + k3[0] * dt, y + k3[1] * dt)
    return (
        x + (k1[0] + 2 * k2[0] + 2 * k3[0] + k4[0]) * dt / 6,
        y + (k1[1] + 2 * k2[1] + 2 * k3[1] + k4[1]) * dt / 6,
    )


@cache
def lotka_orbit(samples: int = 1200) -> tuple[tuple[float, float], ...]:
    """One whole cycle of the populations from START, at equal steps of time: the
    period is found by stepping on until the rabbits come back up through where
    they started."""
    dt = 0.002
    x, y = START
    path = [(x, y)]
    while True:
        nx, ny = _lotka_step(x, y, dt)
        if len(path) > 100 and x < START[0] <= nx and ny < START[1] * 2:
            break
        x, y = nx, ny
        path.append((x, y))
    step = len(path) / samples
    return tuple(path[int(i * step)] for i in range(samples))


def lotka_volterra(t: float) -> curtain.Grid:
    """Predators and prey: rabbits (green) breed, foxes (red) eat them. Rabbits
    boom, foxes follow, rabbits crash, foxes starve, and round again, for ever.
    Above, the numbers over time; below, the one against the other: a closed loop
    they go round and round (white)."""
    orbit = lotka_orbit()
    n = len(orbit)
    now = t % LOOP / LOOP * n
    canvas = render.Canvas()
    top_x = max(p[0] for p in orbit)
    top_y = max(p[1] for p in orbit)
    top = max(top_x, top_y)
    for x in range(SIZE):
        i = round(now - (SIZE - 1 - x) * WINDOW * n / SIZE) % n
        rabbits, foxes = orbit[i]
        canvas.set(x, round(SERIES_ROWS - 1 - rabbits / top * (SERIES_ROWS - 1)), RABBIT)
        canvas.set(x, round(SERIES_ROWS - 1 - foxes / top * (SERIES_ROWS - 1)), FOX)
    left, upper, side = PHASE

    def plane(p: tuple[float, float]) -> tuple[int, int]:
        return (
            left + round(p[0] / top_x * (side - 1)),
            upper + side - 1 - round(p[1] / top_y * (side - 1)),
        )

    for i in range(0, n, 10):
        canvas.set(*plane(orbit[i]), hue(230))
    canvas.set(*plane(orbit[round(now) % n]), WHITE)
    return canvas.grid()


# DNA replication -------------------------------------------------------------------------
#
# The double helix: two backbones twisting round each other, joined by pairs of
# bases, A always with T and G always with C. To copy it, an enzyme (helicase) unzips
# it from one end, and polymerases build a new partner for each half from loose
# bases, by that pairing rule. Two copies, each half old and half new.

SEQUENCE = "ATGCGTACCTAGGCTAACGTTGCA"
PARTNER = {"A": "T", "T": "A", "G": "C", "C": "G"}
BASE_HUES = {"A": 0, "T": 55, "G": 120, "C": 220}
TWIST = 0.55  # radians per row
TURNS = 3  # turns of the helix per loop
UNZIPPING = 0.8  # the share of the loop the fork takes to pass through
LAG = 2  # rows the polymerases are behind the fork
NEW_STRAND = hue(185)


def dna(t: float) -> curtain.Grid:
    """DNA replication: the double helix turning, its base pairs coloured (A red with
    T yellow, G green with C blue). The fork (white) unzips it from the top; on each
    freed half a new strand (cyan) is built from matching bases, so each copy is half
    old, half new."""
    share = t % LOOP / LOOP
    fork = min(share / UNZIPPING, 1) * (SIZE + LAG + 1) - 1
    spin = math.tau * TURNS * share
    canvas = render.Canvas()
    for y in range(SIZE):
        base = SEQUENCE[y % len(SEQUENCE)]
        partner = PARTNER[base]
        if y < fork:
            # Unzipped: the old halves out at the sides, new partners built on them.
            for backbone, step, mine, other in ((2, 1, base, partner), (17, -1, partner, base)):
                canvas.set(backbone, y, WHITE)
                canvas.set(backbone + step, y, hue(BASE_HUES[mine]))
                if y < fork - LAG:
                    canvas.set(backbone + 2 * step, y, hue(BASE_HUES[other]))
                    canvas.set(backbone + 3 * step, y, NEW_STRAND)
            continue
        angle = y * TWIST + spin
        x1, x2 = 9.5 + 4 * math.sin(angle), 9.5 - 4 * math.sin(angle)
        front = math.cos(angle) > 0
        lo, hi = sorted((x1, x2))
        for x in range(round(lo) + 1, round(hi)):
            near_first = abs(x - x1) < abs(x - x2)
            canvas.set(x, y, hue(BASE_HUES[base if near_first else partner]))
        canvas.set(round(x1), y, WHITE if front else hue(230))
        canvas.set(round(x2), y, hue(230) if front else WHITE)
    if 0 <= fork < SIZE:
        canvas.fill(8, math.floor(fork), 4, 1, WHITE)  # the helicase at the fork
    return canvas.grid()
