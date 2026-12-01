"""Bricks: bounce the ball off the paddle to break the wall of bricks. Where it
hits the paddle sets its angle. Three balls; each cleared wall comes back faster."""

from __future__ import annotations

import math
import random

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import LEFT, RIGHT, SIZE, UP, A, Input, Repeat
from fairyctl.render import WHITE, Canvas, hue

FPS = 20
PADDLE_W = 4
PADDLE_Y = SIZE - 1
BRICK_W = 2
BRICK_TOP = 2
BRICK_COLOURS = (hue(0), hue(30), hue(50), hue(120), hue(185))
BALLS = 3
SPEED = 0.35  # pixels a tick
FASTER = 1.15  # per wall cleared
MAX_ANGLE = math.radians(60)  # from straight up, off the paddle's ends
PADDLE = hue(300)
MOVE_DELAY, MOVE_EVERY = 3, 2  # held: moves after 0.15 s, 10 pixels a second


class Bricks:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.paddle = (SIZE - PADDLE_W) // 2
        self.sideways = Repeat(LEFT, RIGHT, MOVE_DELAY, MOVE_EVERY)
        self.balls = BALLS
        self.speed = SPEED
        self.score = 0
        self.over = False
        self._build_wall()
        self._serve()

    def _build_wall(self) -> None:
        self.bricks = {
            (column, BRICK_TOP + row): colour
            for row, colour in enumerate(BRICK_COLOURS)
            for column in range(SIZE // BRICK_W)
        }

    def _serve(self) -> None:
        self.waiting = True  # the ball rides on the paddle until launched
        self.vx = self.vy = 0.0
        self._ride()

    def _ride(self) -> None:
        self.x, self.y = self.paddle + PADDLE_W / 2, PADDLE_Y - 0.5

    def step(self, keys: Input) -> None:
        move = self.sideways.step(keys)
        self.paddle = min(SIZE - PADDLE_W, max(0, self.paddle + move))
        if self.waiting:
            self._ride()
            if any(b in (A, UP) for b in keys.pressed):
                self.waiting = False
                self._aim(self.rng.uniform(-0.5, 0.5))
            return
        self._move_ball()

    def _aim(self, offset: float) -> None:
        """Send the ball up at an angle: offset -1 is far left, 1 far right."""
        angle = max(-1.0, min(1.0, offset)) * MAX_ANGLE
        self.vx, self.vy = self.speed * math.sin(angle), -self.speed * math.cos(angle)

    def _brick_at(self, x: float, y: float) -> tuple[int, int] | None:
        spot = (math.floor(x) // BRICK_W, math.floor(y))
        return spot if spot in self.bricks else None

    def _break(self, brick: tuple[int, int]) -> None:
        del self.bricks[brick]
        self.score += 1

    def _move_ball(self) -> None:
        x = self.x + self.vx
        if not 0 <= x < SIZE:
            self.vx = -self.vx
            x = self.x
        elif brick := self._brick_at(x, self.y):
            self._break(brick)
            self.vx = -self.vx
            x = self.x
        self.x = x

        y = self.y + self.vy
        if y < 0:
            self.vy = -self.vy
            y = self.y
        elif brick := self._brick_at(self.x, y):
            self._break(brick)
            self.vy = -self.vy
            y = self.y
        elif self.vy > 0 and y >= PADDLE_Y and self.paddle <= self.x < self.paddle + PADDLE_W:
            self._aim((self.x - self.paddle - PADDLE_W / 2) / (PADDLE_W / 2))
            y = self.y
        self.y = y

        if self.y >= SIZE:
            self.balls -= 1
            self.over = self.balls == 0
            if not self.over:
                self._serve()
        elif not self.bricks:
            self.speed *= FASTER
            self._build_wall()
            self._serve()

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        for (column, row), colour in self.bricks.items():
            canvas.fill(column * BRICK_W, row, BRICK_W, 1, colour)
        for i in range(self.balls - 1):  # the balls still to come
            canvas.set(SIZE - 1 - 2 * i, 0, PADDLE)
        canvas.fill(self.paddle, PADDLE_Y, PADDLE_W, 1, PADDLE)
        if self.y < SIZE:
            canvas.set(math.floor(self.x), math.floor(self.y), WHITE)
        return canvas.grid()
