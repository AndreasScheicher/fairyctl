"""An Advent wreath and an Advent calendar, each an eight-frame loop that follows the date.

The wreath lights one more candle on each of the four Sundays before Christmas, and
the flames flicker. The calendar shows today's number and opens today's door to a
small surprise, with a row of lights below for the doors opened so far.
"""

from __future__ import annotations

from datetime import date, timedelta

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RGB, WHITE, hue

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
    ".....ggyggggggyg....",
    "..ggygg......ggygg..",
    ".gyg............gyg.",
    ".gggy..........yggg.",
    "..gggyggggggggyggg..",
    "....gggyggggyggg....",
)
RING_TOP = 13
CANDLE_HEIGHT = 6
# (left column, bottom row) of each candle, lit in this order: round the wreath.
CANDLE_SPOTS = ((2, 13), (7, 12), (11, 12), (16, 13))
STARS = ((1, 2), (5, 0), (9, 1), (14, 2), (18, 0), (3, 6), (17, 5))

# The flame's tip moves at most one column and its height one row per frame.
# Each candle starts at a different point of this loop, so they flicker on their own.
FLICKER = ((0, 3), (0, 2), (1, 3), (1, 3), (1, 2), (0, 3), (0, 3), (1, 2))  # (tip, height)


def wreath(today: date) -> list[curtain.Grid]:
    lit = candles_lit(today)
    return [wreath_frame(lit, step) for step in range(FRAMES)]


def wreath_frame(lit: int, step: int) -> curtain.Grid:
    canvas = render.Canvas()
    for index, (x, y) in enumerate(STARS):
        if (step + index * 3) % 4 == 0:  # each star twinkles twice per loop
            canvas.set(x, y, WHITE)
    for index, (left, bottom) in enumerate(CANDLE_SPOTS):
        top = bottom - CANDLE_HEIGHT + 1
        canvas.fill(left, top, 2, CANDLE_HEIGHT, RED)
        if index < lit:
            draw_flame(canvas, left, top, step + index * 3)
    canvas.bitmap(0, RING_TOP, RING, PALETTE)
    return canvas.grid()


def draw_flame(canvas: render.Canvas, left: int, top: int, step: int) -> None:
    """A flame above a two-pixel candle: a hot white core, yellow round it, orange tip."""
    tip, height = FLICKER[step % FRAMES]
    canvas.set(left + tip, top - 1, WHITE)
    canvas.set(left + 1 - tip, top - 1, GOLD)
    canvas.set(left + tip, top - 2, GOLD)
    if height == 3:
        canvas.set(left + tip, top - 3, ORANGE)


# Calendar --------------------------------------------------------------------------

DOOR_LEFT, DOOR_TOP = 10, 1  # the frame round today's door
DOOR_WIDTH, DOOR_HEIGHT = 10, 14
# Door panel width per frame: it swings open, then stays open while the surprise sparkles.
SWING = (8, 7, 5, 3, 2, 1, 1, 1)
PROGRESS_ROWS = (17, 19)  # days 1-12 and 13-24, one light each
PROGRESS_LEFT = 4

# Surprises behind the doors, 7x12: the doorway minus the column where the open door
# stands. "T" twinkles between white and gold once the door is open.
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
    opened = doors_open(today)
    return [calendar_frame(opened, step) for step in range(FRAMES)]


def calendar_frame(opened: int, step: int) -> curtain.Grid:
    """Today's door is door number `opened`. With 0, it's not December yet: every
    door stays shut."""
    canvas = render.Canvas()
    draw_door(canvas, opened, step)
    if opened:
        number = str(opened)
        width = render.BIG.width(number)
        canvas.text((DOOR_LEFT - width) // 2, 5, number, WHITE, render.BIG)
    for day in range(1, DOORS + 1):
        row, column = divmod(day - 1, 12)
        lit = day < opened or (day == opened and step % 2 == 0)  # today blinks
        canvas.set(PROGRESS_LEFT + column, PROGRESS_ROWS[row], GOLD if lit else RED)
    return canvas.grid()


def draw_door(canvas: render.Canvas, opened: int, step: int) -> None:
    right = DOOR_LEFT + DOOR_WIDTH - 1
    bottom = DOOR_TOP + DOOR_HEIGHT - 1
    for x in range(DOOR_LEFT, right + 1):
        canvas.set(x, DOOR_TOP, GOLD)
        canvas.set(x, bottom, GOLD)
    for y in range(DOOR_TOP, bottom + 1):
        canvas.set(DOOR_LEFT, y, GOLD)
        canvas.set(right, y, GOLD)

    inside_left, inside_top = DOOR_LEFT + 1, DOOR_TOP + 1
    width = SWING[step] if opened else SWING[0]
    if opened:
        sparkle = WHITE if width == 1 and step % 2 else GOLD
        surprise = SURPRISES[(opened - 1) % len(SURPRISES)]
        canvas.bitmap(inside_left + 1, inside_top, surprise, {**PALETTE, "T": sparkle})
    canvas.fill(inside_left, inside_top, width, DOOR_HEIGHT - 2, RED)
    if width >= 3:  # the knob, on the edge that swings
        canvas.set(inside_left + width - 2, inside_top + (DOOR_HEIGHT - 2) // 2, GOLD)


# Each scene: how to draw it for a day, and the light's speed for it.
SCENES = {"wreath": (wreath, WREATH_SPEED), "calendar": (calendar, CALENDAR_SPEED)}
