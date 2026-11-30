"""A Christmas tree and a snowman, drawn in the Hello Fairy app and animated here.

Each scene is an eight-frame loop. The tree scenes get wilder in turn: falling snow,
then swaying, hopping, dancing and finally a rave.

The pictures are split into a sprite (the tree or snowman) and the background (sky,
snowflakes and ground). The background stays put while the snow falls, and the
sprite is moved on top of it, so the snow passes behind it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue

FRAMES = 8
SIZE = 20
SNOW_PERIOD = 8  # a flake every 8 rows in its column, falling one row per frame
SNOW_COLUMNS = range(1, SIZE, 2)  # every other column
SNOW_STAGGER = 3  # rows each snowy column is behind the one before

# One letter per pixel. In the app the trunk is sent as byte FD, a brown that
# fairyctl can't encode yet, so it shows as dark orange here.
COLOURS: dict[str, RGB] = {
    ".": OFF,
    "W": WHITE,
    "g": hue(120),  # tree
    "s": hue(60),  # star
    "r": hue(0),  # ornaments
    "y": hue(60),
    "p": hue(266),
    "t": hue(20),  # trunk
    "b": hue(240),  # night sky
    "n": hue(28),  # carrot nose
}
ORNAMENTS = "ryp"
ORNAMENT_CYCLE = "rypy"


@dataclass(frozen=True)
class Art:
    """A picture from the app: rows of letters, the sky letter, and where the ground
    starts. Everything above the ground that is not sky or a lone flake is the sprite."""

    rows: tuple[str, ...]
    sky: str
    ground: int


TREE = Art(
    (
        ".W........s....W...W",
        ".....W..sssss.......",
        ".........sss........",
        "...W....s.g.s....W..",
        "W........ggg...W....",
        "........WrggW.......",
        "....W..WgggggW......",
        ".W......pggrg.....W.",
        "......WWggggWW......",
        "....WWggggggggWW....",
        "...ggrggygggpggyg..W",
        "W.....gggggggg......",
        ".....WWgrggrgWWW....",
        "...WWWggggggggpWWW..",
        ".WWWpgrggyggyggggWW.",
        "gggrgygggggggggyrggg",
        ".........ttt........",
        ".........ttt........",
        "WWWWWWWWWWWWWWWWWWWW",
        "WWWWWWWWWWWWWWWWWWWW",
    ),
    sky=".",
    ground=18,
)

SNOWMAN = Art(
    (
        "bbbbbbbbbbbbbbWbbbbb",
        "bbbbbbbb...bbbbbbbbb",
        "bbWbbbb.....bbbbbbbb",
        "bbbbbbb.....bbbbbWbb",
        "bbbbbb..WWW..bbbbbbb",
        "bbbbbbbWWWWWbbbbbbbb",
        "bbWbbbbW.W.Wbbbbbbbb",
        "bbbbbnnnnnWWbbbbbbbb",
        "bbbbbbbWWWWWbbbbbbbb",
        "bbbbbbWWWWWWWbbbbbbW",
        "bbbbWWWWWWWWWWWWbbbb",
        "bbbWWWWWWWWWWWWWbbbb",
        "bbbWWWWWWWWWWWWWbbbb",
        "bbbbbbWWWWWWWWbbbbbb",
        "bWbbbbWWWWWWWWbbbbbb",
        "bbbbbWWWWWWWWWWbbbbb",
        "bbbbbWWWWWWWWWWbbWbb",
        "bbbbbWWWWWWWWWWbbbbb",
        "bbbbbbWWWWWWWWbbbbbb",
        "WWWWWWWWWWWWWWWWWWWW",
    ),
    sky="b",
    ground=19,
)

STILL = (0,) * FRAMES


@dataclass(frozen=True)
class Scene:
    """How to animate a picture. Each sequence has a value per frame."""

    art: Art
    speed: int = 50  # how fast the light switches frames, percent
    sway: Sequence[float] = STILL  # pixels the top leans to the right (negative: left)
    hop: Sequence[int] = STILL  # rows the sprite is lifted
    wiggle: int = 0  # pixels of a wave running down the sprite
    party: int = 0  # 0: calm colours, 1: flashing ornaments, 2: everything flashes
    blink: tuple[tuple[int, int], ...] = ()  # pixels that light up in the last frame


def _wave(amplitude: float) -> tuple[float, ...]:
    """One swing over the whole loop: right, back, left, back."""
    return tuple(amplitude * math.sin(2 * math.pi * step / FRAMES) for step in range(FRAMES))


# Every move takes all eight frames and no pixel moves more than one step per frame,
# so the motion looks fluid. The light's speed setting makes it lively.
SCENES: dict[str, Scene] = {
    "tree": Scene(TREE),
    "sway": Scene(TREE, speed=65, sway=_wave(2)),
    "hop": Scene(TREE, speed=70, hop=(0, 1, 2, 3, 3, 2, 1, 0), sway=_wave(1)),
    # bobs up through the middle of each swing and dips into the lean
    "dance": Scene(TREE, speed=75, sway=_wave(2), hop=(1, 1, 0, 1, 1, 1, 0, 1), party=1),
    "rave": Scene(TREE, speed=85, wiggle=2, hop=(0, 1) * 4, party=2),
    "snowman": Scene(SNOWMAN, blink=((8, 6), (10, 6))),
}


def frames(scene: Scene) -> list[curtain.Grid]:
    return [frame(scene, step) for step in range(FRAMES)]


def frame(scene: Scene, step: int) -> curtain.Grid:
    art = scene.art
    grid = [[COLOURS[c] for c in row] for row in art.rows]
    sky = COLOURS[art.sky]
    for y in range(art.ground):
        grid[y] = [sky] * SIZE
    if scene.party == 2:  # the ground flashes
        ground = hue(step * 45)
        for y in range(art.ground, SIZE):
            grid[y] = [ground if c == "W" else COLOURS[c] for c in art.rows[y]]

    for x, y in falling_snow(art, step):
        grid[y][x] = hue((x * 53 + y * 31) % 360) if scene.party == 2 else WHITE

    for index, (x, y, letter) in enumerate(sprite(art)):
        dx, dy = shift(scene, y, step)
        nx, ny = x + dx, y + dy
        if 0 <= nx < SIZE and 0 <= ny < SIZE:
            grid[ny][nx] = _colour(scene, letter, index, x, y, step)

    if step == FRAMES - 1:
        for x, y in scene.blink:
            grid[y][x] = WHITE
    return grid


def shift(scene: Scene, y: int, step: int) -> tuple[int, int]:
    """How far the sprite's row y is moved in this frame: the lean grows towards the
    top, and the wiggle is a wave that runs down the sprite one row per frame."""
    top = scene.art.ground - 1
    lean = scene.sway[step] * (top - y) / top
    wave = scene.wiggle * math.sin(2 * math.pi * (y - step) / FRAMES)
    return round(lean + wave), -scene.hop[step]


def _colour(scene: Scene, letter: str, index: int, x: int, y: int, step: int) -> RGB:
    if letter in ORNAMENTS:
        if scene.party == 2:
            return WHITE if (index + step) % 2 else OFF  # strobing lights
        turn = step if scene.party else step // 2
        return COLOURS[ORNAMENT_CYCLE[(index + turn) % len(ORNAMENT_CYCLE)]]
    if letter == "s":
        if scene.party == 2:
            return hue((step * 90 + x * 30) % 360)
        twinkle = step % 2 if scene.party else step % 4 >= 2
        return WHITE if twinkle and y != 1 else COLOURS["s"]
    if letter == "g" and scene.party == 2:
        return hue((y * 20 + step * 45) % 360)  # rainbow bands climbing the tree
    return COLOURS[letter]


def sprite(art: Art) -> list[tuple[int, int, str]]:
    """The pixels that move: (x, y, letter), top to bottom."""
    lone = flakes(art)
    return [
        (x, y, c)
        for y, row in enumerate(art.rows[: art.ground])
        for x, c in enumerate(row)
        if c != art.sky and (x, y) not in lone
    ]


def flakes(art: Art) -> set[tuple[int, int]]:
    """White pixels with only sky around them: the snowflakes drawn in the app."""
    return {
        (x, y)
        for y, row in enumerate(art.rows[: art.ground])
        for x, c in enumerate(row)
        if c == "W" and all(art.rows[j][i] == art.sky for i, j in _around(x, y))
    }


def falling_snow(art: Art, step: int) -> set[tuple[int, int]]:
    """Evenly spread snow: a flake every SNOW_PERIOD rows in every other column, each
    column SNOW_STAGGER rows behind the one before, so no two flakes touch. Each flake
    falls a row per frame, so the loop is seamless. They stop a row above the ground
    so they don't look like bumps in it."""
    return {
        (x, y)
        for i, x in enumerate(SNOW_COLUMNS)
        for y in range(art.ground - 1)
        if (y - i * SNOW_STAGGER - step) % SNOW_PERIOD == 0
    }


def _around(x: int, y: int) -> list[tuple[int, int]]:
    return [
        (i, j)
        for i, j in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
        if 0 <= i < SIZE and 0 <= j < SIZE
    ]
