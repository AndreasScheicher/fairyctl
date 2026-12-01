"""Snake: eat the apples, grow longer, don't bite yourself. The edges wrap round,
since the curtain has no frame to show where a wall would be."""

from __future__ import annotations

import random
from collections import deque

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import DOWN, LEFT, RIGHT, SIZE, UP, Input
from fairyctl.render import GREEN, RED, WHITE, Canvas

FPS = 15
START_LENGTH = 3
# Ticks per move, by apples eaten: it speeds up from 5 to 7.5 to 15 moves a second.
PACE = ((0, 3), (10, 2), (40, 1))
STEPS = {UP: (0, -1), DOWN: (0, 1), LEFT: (-1, 0), RIGHT: (1, 0)}

Cell = tuple[int, int]


class Snake:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        middle = SIZE // 2
        self.body: deque[Cell] = deque((middle - i, middle) for i in range(START_LENGTH))
        self.heading = STEPS[RIGHT]
        self.turns: deque[Cell] = deque(maxlen=3)  # quick presses, one per move
        self.grow = 0
        self.clock = 0
        self.score = 0
        self.over = False
        self.apple = self._place_apple()

    def step(self, keys: Input) -> None:
        for button in keys.pressed:
            if button in STEPS:
                self.turns.append(STEPS[button])
        self.clock += 1
        if self.clock < self._ticks_per_move():
            return
        self.clock = 0
        self._turn()
        self._move()

    def _ticks_per_move(self) -> int:
        return next(ticks for apples, ticks in reversed(PACE) if self.score >= apples)

    def _turn(self) -> None:
        while self.turns:
            dx, dy = self.turns.popleft()
            if (dx, dy) != self.heading and (-dx, -dy) != self.heading:
                self.heading = (dx, dy)
                return

    def _move(self) -> None:
        x, y = self.body[0]
        head = ((x + self.heading[0]) % SIZE, (y + self.heading[1]) % SIZE)
        if self.grow:
            self.grow -= 1
        else:
            self.body.pop()
        if head in self.body:
            self.over = True
            return
        self.body.appendleft(head)
        if head == self.apple:
            self.score += 1
            self.grow += 1
            self.apple = self._place_apple()
            self.over = self.apple is None  # the board is full: nowhere left to go

    def _place_apple(self) -> Cell | None:
        free = [(x, y) for y in range(SIZE) for x in range(SIZE) if (x, y) not in self.body]
        return self.rng.choice(free) if free else None

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        if self.apple:
            canvas.set(*self.apple, RED)
        for x, y in self.body:
            canvas.set(x, y, GREEN)
        canvas.set(*self.body[0], RED if self.over else WHITE)
        return canvas.grid()
