"""An Advent wreath and an Advent calendar that follow the date.

The wreath lights one more candle on each of the four Sundays before Christmas, and
the candles burn down week by week. As a loop its flames flicker through eight
frames; live (wreath_live) each one flickers on its own and bends in a draught.

The calendar shows today's door, shut, with a row of lights below for the doors
opened so far. What is behind it stays a surprise until someone opens it, live
(Calendar, played like a game with a button).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from typing import TYPE_CHECKING

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RGB, WHITE, hue

if TYPE_CHECKING:  # the games import this module, for the calendar
    from fairyctl.games.engine import Input

FRAMES = 8
CANDLES = 4
DOORS = 24
WREATH_SPEED = 60
CALENDAR_SPEED = 40

GREEN = hue(120)
RED = hue(0)
GOLD = hue(50)
ORANGE = hue(30)

PALETTE: dict[str, RGB] = {
    "g": GREEN,
    "r": RED,
    "y": GOLD,
    "o": ORANGE,
    "W": WHITE,
    "b": hue(220),
    "p": hue(300),
}


def first_advent(year: int) -> date:
    """The first Sunday of Advent: four Sundays before Christmas."""
    christmas = date(year, 12, 25)
    last_sunday = christmas - timedelta(days=christmas.isoweekday() % 7 or 7)
    return last_sunday - timedelta(weeks=CANDLES - 1)


def candles_lit(today: date) -> int:
    """How many Advent Sundays have come, so far this year: 0 to 4."""
    days = (today - first_advent(today.year)).days
    return 0 if days < 0 else min(days // 7 + 1, CANDLES)


def doors_open(today: date) -> int:
    """How many calendar doors are open: one per day from 1 December, up to 24."""
    return min(today.day, DOORS) if today.month == 12 else 0


# Wreath ----------------------------------------------------------------------------

# The ring of fir seen from a little above, with gold baubles. Candles stand on it:
# the outer two on the front, the inner two further back, so they stand higher.
RING = (
    "....ggyggggggygg....",
    "..gggggyggggyggggg..",
    ".gygg..........ggyg.",
    ".gyg............gyg.",
    ".gggy..........yggg.",
    "..gggyggggggggyggg..",
    "....gggyggggyggg....",
)
RING_TOP = 12
RING_BACK = 2  # rows of the ring behind the candles; the rest is in front of their feet
CANDLE_WIDTH = 3
CANDLE_HEIGHT = 6  # a new candle; each Sunday it has burned takes a row off
# (left column, bottom row) of each candle, lit in this order: round the wreath.
CANDLE_SPOTS = ((1, 14), (6, 12), (11, 12), (16, 14))
STARS = ((1, 2), (5, 0), (9, 1), (14, 2), (18, 0), (3, 5), (17, 5))

# The flame's tip moves at most one column and its height one row per frame.
# Each candle starts at a different point of this loop, so they flicker on their own.
FLICKER = ((0, 3), (0, 2), (1, 3), (1, 3), (0, 2), (-1, 3), (-1, 3), (0, 2))  # (lean, height)


def candle_height(index: int, lit: int) -> int:
    """Rows left of candle `index` once `lit` are lit: the first one, lit on the
    first Sunday, has burned the longest."""
    return CANDLE_HEIGHT - max(lit - 1 - index, 0)


def wreath(today: date) -> list[curtain.Grid]:
    lit = candles_lit(today)
    return [wreath_frame(lit, step) for step in range(FRAMES)]


def wreath_frame(lit: int, step: int, flames: list[tuple[int, int]] | None = None) -> curtain.Grid:
    """The wreath with `lit` candles burning. Each flame is (lean, height), from
    FLICKER unless `flames` gives them."""
    canvas = render.Canvas()
    for index, (x, y) in enumerate(STARS):
        if (step + index * 3) % 4 == 0:  # each star twinkles twice per loop
            canvas.set(x, y, WHITE)
    draw_candles(canvas, lit, flames or [FLICKER[(step + i * 3) % FRAMES] for i in range(lit)])
    return canvas.grid()


def draw_candles(canvas: render.Canvas, lit: int, flames: list[tuple[int, int]]) -> None:
    """The back of the ring, the candles on it, burned down by the Sundays they've
    been lit, their flames, and the front of the ring before their feet."""
    canvas.bitmap(0, RING_TOP, RING[:RING_BACK], PALETTE)
    for index, (left, bottom) in enumerate(CANDLE_SPOTS):
        height = candle_height(index, lit)
        top = bottom - height + 1
        canvas.fill(left, top, CANDLE_WIDTH, height, RED)
        if index < lit:
            draw_flame(canvas, left + 1, top, *flames[index])
    canvas.bitmap(0, RING_TOP + RING_BACK, RING[RING_BACK:], PALETTE)


def draw_flame(canvas: render.Canvas, centre: int, top: int, lean: int, height: int) -> None:
    """A candle flame shaped like a drop over the wick in column `centre`: a white
    core with yellow beside it, yellow above, then the orange tip, which leans with
    the air. Tall (4) flares up red at the very tip; short (2) has no orange."""
    canvas.set(centre, top - 1, WHITE)
    if height >= 3:
        canvas.set(
            centre - 1 if lean > 0 else centre + 1 if lean < 0 else centre - 1, top - 1, GOLD
        )
    canvas.set(centre + (lean if height >= 3 else 0), top - 2, GOLD)
    if height >= 3:
        canvas.set(centre + lean, top - 3, ORANGE)
    if height >= 4:
        canvas.set(centre + lean, top - 4, RED)


class Flame:
    """A flame flickering live: it mostly stands still, leans now and then and
    shrinks or flares for a moment, and every flame bends together in a draught."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.lean = 0
        self.height = 3

    def step(self, draught: int) -> tuple[int, int]:
        rng = self.rng
        if draught:
            self.lean = draught if rng.random() < 0.8 else 0
        elif rng.random() < 0.12:
            self.lean = rng.choice((-1, 0, 0, 0, 1)) if self.lean == 0 else 0
        roll = rng.random()
        self.height = 2 if roll < 0.08 else 4 if roll < 0.13 else 3
        if draught and rng.random() < 0.3:
            self.height = 2  # pressed down by the moving air
        return self.lean, self.height


SNOWFLAKES = 6
DRAUGHT_CHANCE = 0.01  # per frame
DRAUGHT_FRAMES = (5, 15)


def wreath_live(today: Callable[[], date], rng: random.Random) -> Iterator[curtain.Grid]:
    """The wreath for `today()`, live: every flame flickers on its own, a draught now
    and then bends them all the same way, stars twinkle and snow drifts down behind."""
    flames = [Flame(rng) for _ in CANDLE_SPOTS]
    stars: dict[tuple[int, int], int] = {}
    flakes = [[rng.uniform(0, 20), rng.uniform(0, 20)] for _ in range(SNOWFLAKES)]
    draught, draught_left = 0, 0
    while True:
        if draught_left:
            draught_left -= 1
        elif rng.random() < DRAUGHT_CHANCE:
            draught, draught_left = rng.choice((-1, 1)), rng.randint(*DRAUGHT_FRAMES)
        else:
            draught = 0
        canvas = render.Canvas()
        for flake in flakes:
            flake[1] += 0.12
            flake[0] += rng.choice((-0.15, 0, 0.15)) + 0.05 * draught
            if flake[1] > RING_TOP + 2:
                flake[:] = [rng.uniform(0, 20), -1.0]
            canvas.set(round(flake[0]) % 20, round(flake[1]), WHITE)
        if rng.random() < 0.15:
            stars[rng.choice(STARS)] = rng.randint(3, 10)
        for spot, left in list(stars.items()):
            canvas.set(*spot, WHITE)
            stars[spot] = left - 1
            if left <= 1:
                del stars[spot]
        lit = candles_lit(today())
        draw_candles(canvas, lit, [flame.step(draught) for flame in flames[:lit]])
        yield canvas.grid()


# Calendar --------------------------------------------------------------------------
#
# Today's door stays shut until someone opens it: as a loop the light only shows the
# closed door, and played live (Calendar) a button swings it open on its hinge to
# show the surprise.

DOOR_LEFT, DOOR_TOP = 4, 0  # the frame round today's door
DOOR_WIDTH, DOOR_HEIGHT = 12, 16
PANEL = DOOR_WIDTH - 2  # the door itself, inside the frame
KNOB_ROW = DOOR_TOP + 11  # below the number
PROGRESS_ROWS = (17, 19)  # days 1-12 and 13-24, one light each
PROGRESS_LEFT = 4

# Surprises behind the doors, 7x12, in the doorway beside the open door. "T"
# twinkles between white and gold.
SURPRISES: tuple[tuple[str, ...], ...] = (
    (  # star
        ".......",
        ".......",
        "...T...",
        "...y...",
        "..yyy..",
        ".yyyyy.",
        "..yyy..",
        ".yy.yy.",
        ".y...y.",
        ".......",
        ".......",
        ".......",
    ),
    (  # present
        ".......",
        ".......",
        ".r...r.",
        "..r.r..",
        "bbbrbbb",
        "bbbrbbb",
        "rrrrrrr",
        "bbbrbbb",
        "bbbrbbb",
        "bbbrbbb",
        "bbbrbbb",
        ".......",
    ),
    (  # bell
        ".......",
        "...r...",
        "...y...",
        "..yyy..",
        "..Tyy..",
        "..Tyy..",
        ".yyyyy.",
        ".yyyyy.",
        "...r...",
        ".......",
        ".......",
        ".......",
    ),
    (  # candy cane
        ".......",
        "..rWr..",
        ".W...W.",
        ".r...r.",
        ".....W.",
        ".....r.",
        ".....W.",
        ".....r.",
        ".....W.",
        ".....r.",
        ".......",
        ".......",
    ),
    (  # snowflake
        ".......",
        "...T...",
        "T..W..T",
        ".W.W.W.",
        "..WWW..",
        "TWWWWWT",
        "..WWW..",
        ".W.W.W.",
        "T..W..T",
        "...T...",
        ".......",
        ".......",
    ),
    (  # little tree
        ".......",
        "...T...",
        "...g...",
        "..ggg..",
        "..grg..",
        ".ggggg.",
        ".gyggg.",
        "gggggpg",
        "ggrgggg",
        "...o...",
        "...o...",
        ".......",
    ),
)


def calendar(today: date) -> list[curtain.Grid]:
    """Today's door, shut, as a loop: the light can't be asked to open it."""
    opened = doors_open(today)
    return [calendar_frame(opened, step) for step in range(FRAMES)]


def calendar_frame(
    day: int, step: int, opening: float = 0.0, sparkle: bool = False
) -> curtain.Grid:
    """Door number `day` (0 before December: no number, nothing to open), `opening`
    from 0 (shut) to 1 (wide open). Today's progress light blinks until it is."""
    canvas = render.Canvas()
    draw_door(canvas, day, step, opening, sparkle)
    for door in range(1, DOORS + 1):
        row, column = divmod(door - 1, 12)
        lit = door < day or (door == day and (opening == 1 or step % 2 == 0))
        canvas.set(PROGRESS_LEFT + column, PROGRESS_ROWS[row], GOLD if lit else RED)
    return canvas.grid()


def draw_door(canvas: render.Canvas, day: int, step: int, opening: float, sparkle: bool) -> None:
    right = DOOR_LEFT + DOOR_WIDTH - 1
    bottom = DOOR_TOP + DOOR_HEIGHT - 1
    for x in range(DOOR_LEFT, right + 1):
        canvas.set(x, DOOR_TOP, GOLD)
        canvas.set(x, bottom, GOLD)
    for y in range(DOOR_TOP, bottom + 1):
        canvas.set(DOOR_LEFT, y, GOLD)
        canvas.set(right, y, GOLD)

    inside_left, inside_top = DOOR_LEFT + 1, DOOR_TOP + 1
    if opening > 0 and day:
        surprise = SURPRISES[(day - 1) % len(SURPRISES)]
        twinkle = WHITE if sparkle else GOLD
        canvas.bitmap(inside_left + 2, inside_top + 1, surprise, {**PALETTE, "T": twinkle})
    # The door turns on its hinge on the left: seen from the front it gets narrower.
    width = max(1, round(PANEL * math.cos(opening * math.pi / 2)))
    canvas.fill(inside_left, inside_top, width, DOOR_HEIGHT - 2, RED)
    number = str(day) if day else ""
    if number and render.BIG.width(number) + 2 <= width:
        left = inside_left + (width - render.BIG.width(number)) // 2
        canvas.text(left, inside_top + 2, number, WHITE, render.BIG)
    if width >= 3:  # the knob, on the edge that swings; it glints now and then
        glint = opening == 0 and step % 8 == 0
        canvas.set(inside_left + width - 2, KNOB_ROW, WHITE if glint else GOLD)


OPEN_FRAMES = 12  # frames for the door to swing open: just over a second at 10 fps
CALENDAR_FPS = 10


class Calendar:
    """Today's door, played live like a game: it starts shut and a button (space on
    a keyboard) swings it open, and it stays open. It never ends, so there is no
    score. Before December there is no door to open: it only rattles."""

    score = 0
    over = False

    def __init__(self, today: date) -> None:
        self.day = doors_open(today)
        self.opening = 0.0
        self.target = 0.0
        self.ticks = 0
        self.rattle = 0

    def step(self, keys: Input) -> None:
        self.ticks += 1
        if keys.any_pressed():
            if self.day:
                self.target = 1.0
            elif not self.rattle:
                self.rattle = 4
        self.opening = min(self.opening + 1 / OPEN_FRAMES, self.target)
        self.rattle = max(self.rattle - 1, 0)

    def draw(self) -> curtain.Grid:
        # Ease in and out, so the door swings rather than slides.
        swing = (1 - math.cos(self.opening * math.pi)) / 2
        grid = calendar_frame(self.day, self.ticks // 5, swing, sparkle=self.ticks // 3 % 2 == 0)
        if self.rattle:
            shift = 1 if self.rattle % 2 else -1  # the shut door shakes
            grid = [
                row[shift:] + row[:shift] if y < DOOR_HEIGHT else row for y, row in enumerate(grid)
            ]
        return grid


# Each loop scene: how to draw it for a day, and the light's speed for it.
SCENES = {"wreath": (wreath, WREATH_SPEED), "calendar": (calendar, CALENDAR_SPEED)}
