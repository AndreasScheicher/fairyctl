"""Pong against the computer: you are the green paddle on the left. Where the ball
hits a paddle sets its angle, and every hit makes it a little faster. First to 7
wins; the dots along the top count the points."""

from __future__ import annotations

import math
import random

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import DOWN, SIZE, UP, Input
from fairyctl.render import GREEN, RED, WHITE, Canvas, hue

FPS = 20
TOP = 1  # row 0 holds the score dots
PADDLE_H = 4
PLAYER_SPEED = 0.4  # pixels a tick
COMPUTER_SPEED = 0.3
SPEED = 0.4
FASTER = 1.05  # per hit
MAX_SPEED = 0.9
MAX_ANGLE = math.radians(55)
WINNING = 7
SERVE_WAIT = 15  # ticks before the ball sets off
NET = hue(230)


class Pong:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        middle = (TOP + SIZE - PADDLE_H) / 2
        self.player = self.computer = middle
        self.score = 0
        self.lost = 0  # the computer's points
        self.over = False
        self._serve(toward=-1)

    def _serve(self, toward: int) -> None:
        self.x, self.y = SIZE / 2 - 0.5, (TOP + SIZE) / 2
        self.speed = SPEED
        self.wait = SERVE_WAIT
        self._send(toward, self.rng.uniform(-0.6, 0.6))

    def _send(self, toward: int, offset: float) -> None:
        angle = max(-1.0, min(1.0, offset)) * MAX_ANGLE
        self.vx, self.vy = toward * self.speed * math.cos(angle), self.speed * math.sin(angle)

    def step(self, keys: Input) -> None:
        steps = keys.pressed.count(DOWN) - keys.pressed.count(UP)  # a pixel a press
        held = (DOWN in keys.held) - (UP in keys.held)
        self.player = self._clamp(self.player + steps + held * PLAYER_SPEED)
        self._think()
        if self.wait:
            self.wait -= 1
            return
        self._move_ball()

    def _clamp(self, top: float) -> float:
        return min(SIZE - PADDLE_H, max(TOP, top))

    def _think(self) -> None:
        """Follow the ball when it comes this way, else drift back to the middle."""
        target = self.y if self.vx > 0 else (TOP + SIZE) / 2
        gap = target - (self.computer + PADDLE_H / 2)
        self.computer = self._clamp(self.computer + max(-COMPUTER_SPEED, min(COMPUTER_SPEED, gap)))

    def _move_ball(self) -> None:
        self.x += self.vx
        self.y += self.vy
        if self.y < TOP or self.y >= SIZE:
            self.vy = -self.vy
            self.y = min(SIZE - 0.01, max(float(TOP), self.y))
        for column, top, toward in ((0, self.player, 1), (SIZE - 1, self.computer, -1)):
            reaching = self.vx < 0 if toward > 0 else self.vx > 0
            if (
                reaching
                and math.floor(self.x) == column
                and top - 0.5 <= self.y < top + PADDLE_H + 0.5
            ):
                self.speed = min(self.speed * FASTER, MAX_SPEED)
                self._send(toward, (self.y - top - PADDLE_H / 2) / (PADDLE_H / 2))
                self.x = column + 1.0 if toward > 0 else column - 0.01  # off the paddle
        if self.x < 0:
            self.lost += 1
            self._point(toward=-1)
        elif self.x >= SIZE:
            self.score += 1
            self._point(toward=1)

    def _point(self, toward: int) -> None:
        self.over = WINNING in (self.score, self.lost)
        if not self.over:
            self._serve(toward)

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        for y in range(TOP + 1, SIZE, 3):
            canvas.set(SIZE // 2, y, NET)
        for i in range(self.score):
            canvas.set(i, 0, GREEN)
        for i in range(self.lost):
            canvas.set(SIZE - 1 - i, 0, RED)
        canvas.fill(0, round(self.player), 1, PADDLE_H, GREEN)
        canvas.fill(SIZE - 1, round(self.computer), 1, PADDLE_H, RED)
        if 0 <= self.x < SIZE:
            canvas.set(math.floor(self.x), math.floor(self.y), WHITE)
        return canvas.grid()
