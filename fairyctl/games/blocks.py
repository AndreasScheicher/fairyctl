"""Blocks: shapes of four squares fall into a well; fill a row to clear it.

The well is 10 wide and the curtain's full 20 tall. Right of its wall: the next
shape, the level, and a bar with a light for each row cleared on this level.
Every 10 rows the level goes up and the shapes fall faster.
"""

from __future__ import annotations

import random

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import DOWN, LEFT, RIGHT, SIZE, UP, A, B, Input
from fairyctl.render import OFF, RGB, SMALL, WHITE, Canvas, hue

FPS = 15
WIDTH, HEIGHT = 10, SIZE
ROWS_PER_LEVEL = 10
REPEAT_AFTER = 4  # ticks a side button is held before the shape keeps sliding
FLASH_TICKS = 4  # full rows flash this long before they go
KICKS = (0, -1, 1, -2, 2)  # sideways nudges tried when a turn doesn't fit
WALL = hue(230)

# Each shape and its colour; rows top to bottom, '#' a square.
SHAPES: dict[str, tuple[list[str], RGB]] = {
    "I": (["####"], hue(0)),
    "O": (["##", "##"], hue(230)),
    "T": (["###", ".#."], hue(50)),
    "S": ([".##", "##."], hue(300)),
    "Z": (["##.", ".##"], hue(120)),
    "J": (["#..", "###"], hue(185)),
    "L": (["..#", "###"], hue(30)),
}

Cells = frozenset[tuple[int, int]]


def cells(rows: list[str]) -> Cells:
    return frozenset((x, y) for y, row in enumerate(rows) for x, c in enumerate(row) if c == "#")


def turned(rows: list[str]) -> list[str]:
    """The shape turned a quarter clockwise."""
    return ["".join(column) for column in zip(*reversed(rows), strict=True)]


class Blocks:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.board: list[list[RGB | None]] = [[None] * WIDTH for _ in range(HEIGHT)]
        self.bag: list[str] = []
        self.next = self._draw_from_bag()
        self.score = 0  # rows cleared
        self.over = False
        self.clock = 0
        self.held_for = 0
        self.flashing: list[int] = []  # full rows, about to go
        self.flash = 0
        self._spawn()

    @property
    def level(self) -> int:
        return self.score // ROWS_PER_LEVEL

    def _draw_from_bag(self) -> str:
        """Shapes come in shuffled sets of all seven, so none is missing for long."""
        if not self.bag:
            self.bag = list(SHAPES)
            self.rng.shuffle(self.bag)
        return self.bag.pop()

    def _spawn(self) -> None:
        self.kind, self.next = self.next, self._draw_from_bag()
        self.rows, self.colour = SHAPES[self.kind]
        self.x, self.y = (WIDTH - len(self.rows[0])) // 2, 0
        if not self._fits(self.rows, self.x, self.y):
            self.over = True

    def _fits(self, rows: list[str], x: int, y: int) -> bool:
        for dx, dy in cells(rows):
            cx, cy = x + dx, y + dy
            if not (0 <= cx < WIDTH and cy < HEIGHT) or (cy >= 0 and self.board[cy][cx]):
                return False
        return True

    def step(self, keys: Input) -> None:
        if self.flashing:
            self.flash -= 1
            if not self.flash:
                self._clear_rows()
            return
        for button in keys.pressed:
            if button in (UP, A):
                self._turn()
            elif button in (LEFT, RIGHT):
                self._slide(-1 if button == LEFT else 1)
            elif button == B:
                while self._fits(self.rows, self.x, self.y + 1):
                    self.y += 1
                self._lock()
                return
        self._repeat_slide(keys)
        self.clock += 1
        fall_every = 1 if DOWN in keys.held else max(1, 12 - self.level)
        if self.clock >= fall_every:
            self.clock = 0
            if self._fits(self.rows, self.x, self.y + 1):
                self.y += 1
            else:
                self._lock()

    def _turn(self) -> None:
        rows = turned(self.rows)
        x = self.x + (len(self.rows[0]) - len(rows[0])) // 2  # turn about the middle
        for kick in KICKS:
            if self._fits(rows, x + kick, self.y):
                self.rows, self.x = rows, x + kick
                return

    def _slide(self, dx: int) -> None:
        if self._fits(self.rows, self.x + dx, self.y):
            self.x += dx

    def _repeat_slide(self, keys: Input) -> None:
        sides = [b for b in (LEFT, RIGHT) if b in keys.held]
        if len(sides) != 1:
            self.held_for = 0
            return
        self.held_for += 1
        if self.held_for > REPEAT_AFTER and self.held_for % 2 == 0:
            self._slide(-1 if sides[0] == LEFT else 1)

    def _lock(self) -> None:
        for dx, dy in cells(self.rows):
            if self.y + dy < 0:
                self.over = True
                return
            self.board[self.y + dy][self.x + dx] = self.colour
        self.flashing = [y for y, row in enumerate(self.board) if all(row)]
        if self.flashing:
            self.flash = FLASH_TICKS
        else:
            self._spawn()

    def _clear_rows(self) -> None:
        kept = [row for y, row in enumerate(self.board) if y not in self.flashing]
        self.board = [[None] * WIDTH for _ in self.flashing] + kept
        self.score += len(self.flashing)
        self.flashing = []
        self._spawn()

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        for y, row in enumerate(self.board):
            for x, colour in enumerate(row):
                flashing = y in self.flashing and self.flash % 2 == 0
                canvas.set(x, y, WHITE if flashing else colour or OFF)
        if not self.flashing:
            for dx, dy in cells(self.rows):
                canvas.set(self.x + dx, self.y + dy, self.colour)
        canvas.fill(WIDTH, 0, 1, HEIGHT, WALL)
        rows, colour = SHAPES[self.next]
        canvas.bitmap(WIDTH + 3, 1, rows, {"#": colour})
        level = str(self.level + 1)
        canvas.text(WIDTH + 1 + (9 - SMALL.width(level)) // 2, 6, level, WHITE)
        for i in range(self.score % ROWS_PER_LEVEL):
            canvas.set(WIDTH + 3 + i % 5, 13 + i // 5, hue(50))
        return canvas.grid()
