"""Ambient and generative scenes: eight-frame loops that need no data.

Every scene loops seamlessly. Anything that moves repeats after 8 frames: it moves
one step per frame through a pattern that is 8 long (or 16 at two steps per frame),
and colours turn by 45 degrees a frame, 360 in all. Random choices come from a fixed
seed, so a scene looks the same every time.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue
from fairyctl.scenes import physics, quantum

FRAMES = 8
SIZE = 20
CENTRE = (SIZE - 1) / 2


def _noise(*values: int) -> float:
    """A repeatable pseudo-random number in [0, 1) for a tuple of integers."""
    return random.Random(hash(values)).random()


def _turn(step: int) -> float:
    """How far through the loop this frame is, 0 to just under 1."""
    return step % FRAMES / FRAMES


# Fire ------------------------------------------------------------------------------

FIRE_HUES = (55, 0)  # from the yellow base of the flames to their red tips
SPARK_COLUMNS = (2, 6, 9, 13, 17)
SPARK_REACH = 7  # rows above the flames that sparks rise through


def fire(step: int) -> curtain.Grid:
    """Flames lick up from the bottom, shading from yellow at the base through orange
    to red tips, with holes that rise one row a frame. Sparks rise above them."""
    canvas = render.Canvas()
    t = _turn(step)
    for x in range(SIZE):
        wave = 2.5 * math.sin(2 * math.pi * (x / 7 + t)) + 1.5 * math.sin(
            2 * math.pi * (x / 4.3 - 2 * t)
        )
        height = round(9 + wave)
        for depth in range(height):
            share = depth / height
            if share > 0.55 and _noise(x, (depth - step) % FRAMES) < 0.3:
                continue  # holes rising through the tips
            canvas.set(x, SIZE - 1 - depth, render.ramp(*FIRE_HUES, share))
        if x in SPARK_COLUMNS:
            for y in range(SIZE - height - SPARK_REACH, SIZE - height - 1):
                if (y + step + x * 3) % FRAMES == 0:
                    canvas.set(x, y, hue(40))
    for x in range(SIZE):  # white-hot embers along the bottom
        if _noise(x, step % 2) < 0.3:
            canvas.set(x, SIZE - 1, WHITE)
    return canvas.grid()


# Matrix ----------------------------------------------------------------------------


def _matrix_streams() -> list[tuple[int, int, int, int] | None]:
    """For each column, (speed, period, trail, phase), or None for an empty column.
    A column repeats every `period` rows and moves `speed` rows a frame, and period is
    8 times the speed, so after 8 frames every stream is back where it began."""
    rng = random.Random(1999)
    streams: list[tuple[int, int, int, int] | None] = []
    for _ in range(SIZE):
        if rng.random() < 0.2:
            streams.append(None)
            continue
        speed = rng.choice((1, 1, 2))
        period = FRAMES * speed
        trail = rng.randint(3, 4) if speed == 1 else rng.randint(4, 8)
        streams.append((speed, period, trail, rng.randrange(period)))
    return streams


MATRIX_STREAMS = _matrix_streams()


def matrix(step: int) -> curtain.Grid:
    """Green code raining down: a white head on each stream, a green trail behind it,
    and trail glyphs that blink as they change."""
    canvas = render.Canvas()
    for x, stream in enumerate(MATRIX_STREAMS):
        if stream is None:
            continue
        speed, period, trail, phase = stream
        for y in range(-period, SIZE):
            behind = (y - phase - step * speed) % period  # 0 at a head
            if behind == 0:
                canvas.set(x, y, WHITE)
            elif behind > period - trail:  # the rows just above the head
                if _noise(x, y, step % FRAMES) < 0.15:
                    continue
                canvas.set(x, y, hue(120))
    return canvas.grid()


# Colour fields ---------------------------------------------------------------------


def plasma(step: int) -> curtain.Grid:
    """Slow waves of colour: a hue per pixel from overlapping sine waves, turning
    45 degrees each frame."""
    grid = []
    for y in range(SIZE):
        row = []
        for x in range(SIZE):
            r = math.hypot(x - CENTRE, y - CENTRE)
            field = math.sin(x / 3) + math.sin(y / 4) + math.sin((x + y) / 5) + math.sin(r / 2.5)
            row.append(hue(field * 60 + step * 45))
        grid.append(row)
    return grid


def tunnel(step: int) -> curtain.Grid:
    """Rainbow rings flowing out of the centre, one pixel a frame, with a dark ring
    every fourth. The colour turns smoothly outwards, 45 degrees a pixel."""
    grid = []
    for y in range(SIZE):
        row = []
        for x in range(SIZE):
            out = math.hypot(x - CENTRE, y - CENTRE) - step  # pixels out, flowing
            row.append(OFF if math.floor(out) % 4 == 3 else hue(out * 45))
        grid.append(row)
    return grid


SPIRAL_ARMS = 3


def spiral(step: int) -> curtain.Grid:
    """A three-armed rainbow spiral turning a third of a circle per loop."""
    grid = []
    for y in range(SIZE):
        row = []
        for x in range(SIZE):
            angle = math.atan2(y - CENTRE, x - CENTRE) / (2 * math.pi) % 1
            r = math.hypot(x - CENTRE, y - CENTRE)
            arm = (SPIRAL_ARMS * angle + r / 5 - _turn(step)) % 1
            row.append(hue(angle * 360) if arm < 0.5 else OFF)
        grid.append(row)
    return grid


# Aurora ----------------------------------------------------------------------------

LANDSCAPE = (
    "...g................",
    "..ggg.........g.....",
    ".ggggg..WWW..ggg....",
    "...g..WWWWWWWWgWWW..",
    "WWWWWWWWWWWWWWWWWWWW",
)
AURORA_STARS = ((1, 1), (6, 0), (12, 2), (17, 1), (3, 13), (16, 12), (10, 14))
AURORA_HUES = (125, 75)  # green at the lower edge to yellow-green at the tallest tips
AURORA_TALLEST = 7  # rows from the lower edge to the top of the tallest ray


def aurora(step: int) -> curtain.Grid:
    """Northern lights rippling over a snowy hill: green rays that turn yellow-green
    towards the tips of the tallest, where red light from higher up mixes in, a wave
    that drifts across, and a few twinkling stars."""
    canvas = render.Canvas()
    t = _turn(step)
    for index, (x, y) in enumerate(AURORA_STARS):
        if (step + index * 3) % 4:
            canvas.set(x, y, WHITE)
    for x in range(SIZE):
        bottom = 10 + 2 * math.sin(2 * math.pi * (x / 12 - t)) + math.sin(2 * math.pi * (x / 5 + t))
        length = 3 + 3 * (0.5 + 0.5 * math.sin(2 * math.pi * (x / 7 - 2 * t)))
        bottom, top = round(bottom), round(bottom - length)
        for y in range(top, bottom + 1):
            canvas.set(x, y, render.ramp(*AURORA_HUES, (bottom - y) / AURORA_TALLEST))
    canvas.bitmap(0, SIZE - len(LANDSCAPE), LANDSCAPE, {"g": hue(120), "W": WHITE})
    return canvas.grid()


# Aquarium --------------------------------------------------------------------------

FISH_RIGHT = ("o.oo.", "ooooW", "o.oo.")  # tail on the left, eye on the right
FISH_LEFT = (".pp.p", "Wpppp", ".pp.p")
FISH_GAP = 8  # one fish every 8 columns, swimming one column a frame
WEEDS = ((3, 7), (11, 5), (16, 8))  # (column, height)
BUBBLE_COLUMNS = (8, 9)
SEABED = ("..yy.....yyy....yy..", "yyyyyyyyyyyyyyyyyyyy")


def aquarium(step: int) -> curtain.Grid:
    """Two schools of fish swimming past each other over swaying weed and sand,
    with a stream of bubbles rising."""
    canvas = render.Canvas()
    palette = {"o": hue(25), "p": hue(290), "W": WHITE}
    sway = math.sin(2 * math.pi * _turn(step))
    for column, height in WEEDS:
        for up in range(height):
            canvas.set(column + round(sway * up / height), SIZE - 3 - up, hue(120))
    for x in BUBBLE_COLUMNS:
        for y in range(SIZE - 2):
            if (y + step + x * 4) % FRAMES == 0:
                canvas.set(x, y, WHITE)
    for start in range(-FISH_GAP, SIZE, FISH_GAP):
        canvas.bitmap(start + step, 3, FISH_RIGHT, palette)
        canvas.bitmap(start + 4 - step, 10, FISH_LEFT, palette)
    canvas.bitmap(0, SIZE - len(SEABED), SEABED, {"y": hue(45)})
    return canvas.grid()


# Game of Life ----------------------------------------------------------------------

# Conway's Game of Life, seeded with oscillators whose periods divide 8, far enough
# apart that they never touch: so generation 8 is generation 0 again. "#" is alive.
LIFE_SEED = (
    "....................",
    ".###............##..",
    "................##..",
    "..................##",
    "..................##",
    "....................",
    ".......###..........",
    ".......###..........",
    ".......###..........",
    "..........###.......",
    "..........###.......",
    "..........###.......",
    "....................",
    "....................",
    "..##................",
    "..##................",
    "....##.........###..",
    "....##........###...",
    "....................",
    "....................",
)


def life_generations(count: int = FRAMES) -> list[set[tuple[int, int]]]:
    """The live cells of the first `count` generations, on a board with dead edges."""
    cells = {(x, y) for y, row in enumerate(LIFE_SEED) for x, c in enumerate(row) if c == "#"}
    generations = [cells]
    for _ in range(count - 1):
        generations.append(_next_generation(generations[-1]))
    return generations


def _next_generation(cells: set[tuple[int, int]]) -> set[tuple[int, int]]:
    counts: dict[tuple[int, int], int] = {}
    for x, y in cells:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                spot = (x + dx, y + dy)
                if (dx or dy) and 0 <= spot[0] < SIZE and 0 <= spot[1] < SIZE:
                    counts[spot] = counts.get(spot, 0) + 1
    return {spot for spot, n in counts.items() if n == 3 or (n == 2 and spot in cells)}


LIFE = life_generations(FRAMES + 1)


def life(step: int) -> curtain.Grid:
    """The Game of Life: cells born this generation are white, older ones take the
    colour of where they are."""
    alive, before = LIFE[step], LIFE[(step - 1) % FRAMES]
    return [
        [
            (WHITE if (x, y) not in before else hue(x * 12 + y * 6)) if (x, y) in alive else OFF
            for x in range(SIZE)
        ]
        for y in range(SIZE)
    ]


# Scenes ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Scene:
    """How to draw a frame, and the light's settings for it (percent)."""

    draw: Callable[[int], curtain.Grid]
    speed: int
    brightness: int = 100


SCENES: dict[str, Scene] = {
    "fire": Scene(fire, 70),
    "flames": Scene(physics.flames, 80),
    "matrix": Scene(matrix, 70),
    "plasma": Scene(plasma, 40),
    "tunnel": Scene(tunnel, 60),
    "spiral": Scene(spiral, 60),
    "aurora": Scene(aurora, 35),
    "aquarium": Scene(aquarium, 45),
    "life": Scene(life, 40),
    "lorenz": Scene(physics.lorenz, 50),
    "blackhole": Scene(physics.black_hole, 40),
    "vortex": Scene(physics.vortex, 60),
    "ripples": Scene(physics.ripples, 55),
    "doubleslit": Scene(physics.double_slit, 50),
    "grover": Scene(quantum.grover, 15),
    "cat": Scene(quantum.cat, 40),
    "kerr": Scene(quantum.kerr, 20),
    "revival": Scene(quantum.revival, 20),
    "entangle": Scene(quantum.entangle, 35),
}


def frames(name: str) -> list[curtain.Grid]:
    draw = SCENES[name].draw
    return [draw(step) for step in range(FRAMES)]
