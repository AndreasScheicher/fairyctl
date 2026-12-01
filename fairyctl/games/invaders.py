"""Invaders: shoot the marching rows of aliens before they reach the ground. They
step sideways and down a row at each edge, faster as fewer are left, and drop
bombs; the shields crumble under fire from either side. A saucer crosses the top
now and then for a bonus. Three lives; each wave cleared comes back lower.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import LEFT, RIGHT, SIZE, UP, A, B, Input, Repeat
from fairyctl.render import RED, WHITE, Canvas, hue

FPS = 15
COLUMNS, ROWS = 4, 3
ALIEN_W, ALIEN_H = 3, 2
GAP = 1  # between aliens, across and down
ALIEN_FRAMES = (["###", "#.#"], ["###", ".#."])  # legs in, legs out
ALIEN_COLOURS = (hue(300), hue(185), hue(54))  # top row to bottom
ALIEN_POINTS = (3, 2, 1)
TOP = 3  # first wave's top row; each later wave starts a row lower, down to LOWEST
LOWEST = 6
SHIELD = ["####", "#..#"]
SHIELD_LEFTS = (1, 8, 15)
SHIELD_TOP = 15
SHIELD_COLOUR = hue(120)
PLAYER = [".#.", "###"]
PLAYER_TOP = SIZE - 2
LIVES = 3
MOVE_DELAY, MOVE_EVERY = 2, 2  # held: moves after 2 ticks, then 7.5 pixels a second
BOMB_EVERY = 2  # ticks per row a bomb falls
BOMB_CHANCE = 0.05  # a tick, plus a little more each wave
MAX_BOMBS = 3
SAUCER_ROW = 1
SAUCER_CHANCE = 0.004  # a tick
SAUCER_POINTS = 10
HIT_PAUSE = 15  # ticks after losing a life


@dataclass
class Alien:
    x: int
    y: int
    row: int
    alive: bool = True


class Invaders:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.lives = LIVES
        self.wave = 0
        self.score = 0
        self.over = False
        self.player = (SIZE - len(PLAYER[0])) // 2
        self.sideways = Repeat(LEFT, RIGHT, MOVE_DELAY, MOVE_EVERY)
        self.shot: tuple[int, int] | None = None
        self.bombs: list[list[int]] = []  # [x, y, ticks until it falls a row]
        self.saucer: list[int] | None = None  # [x, heading]
        self.pause = 0
        self.ticks = 0
        self.shields = {
            (left + dx, SHIELD_TOP + dy)
            for left in SHIELD_LEFTS
            for dy, row in enumerate(SHIELD)
            for dx, c in enumerate(row)
            if c == "#"
        }
        self._new_wave()

    def _new_wave(self) -> None:
        top = min(TOP + self.wave, LOWEST)
        width = COLUMNS * (ALIEN_W + GAP) - GAP
        left = (SIZE - width) // 2
        self.aliens = [
            Alien(left + c * (ALIEN_W + GAP), top + r * (ALIEN_H + GAP), r)
            for r in range(ROWS)
            for c in range(COLUMNS)
        ]
        self.heading = 1
        self.frame = 0
        self.march_clock = 0

    def _alive(self) -> list[Alien]:
        return [a for a in self.aliens if a.alive]

    def step(self, keys: Input) -> None:
        self.ticks += 1
        if self.pause:
            self.pause -= 1
            return
        self.player = min(SIZE - len(PLAYER[0]), max(0, self.player + self.sideways.step(keys)))
        fire = {A, B, UP} & (set(keys.pressed) | keys.held)  # held: fires again at once
        if self.shot is None and fire:
            self.shot = (self.player + 1, PLAYER_TOP - 1)
        self._move_shot()
        if not self._alive():
            self.wave += 1
            self._new_wave()
            return
        self._march()
        self._drop_bombs()
        self._fly_saucer()

    def _move_shot(self) -> None:
        if self.shot is None:
            return
        x, y = self.shot[0], self.shot[1] - 1
        self.shot = (x, y)
        if y < 0:
            self.shot = None
        elif (x, y) in self.shields:
            self.shields.discard((x, y))
            self.shot = None
        elif self.saucer and y == SAUCER_ROW and 0 <= x - self.saucer[0] < 3:
            self.score += SAUCER_POINTS
            self.saucer = self.shot = None
        else:
            for alien in self._alive():
                if 0 <= x - alien.x < ALIEN_W and 0 <= y - alien.y < ALIEN_H:
                    alien.alive = False
                    self.score += ALIEN_POINTS[alien.row]
                    self.shot = None
                    return

    def _march(self) -> None:
        """A step every few ticks: every tick with one alien left."""
        alive = self._alive()
        self.march_clock += 1
        if self.march_clock < max(1, len(alive) * 3 // 4 - self.wave):
            return
        self.march_clock = 0
        self.frame ^= 1
        left = min(a.x for a in alive)
        right = max(a.x for a in alive) + ALIEN_W - 1
        if not (left + self.heading >= 0 and right + self.heading < SIZE):
            self.heading = -self.heading
            for alien in alive:
                alien.y += 1
        else:
            for alien in alive:
                alien.x += self.heading
        for alien in alive:
            self.shields -= {
                (alien.x + dx, alien.y + dy) for dx in range(ALIEN_W) for dy in range(ALIEN_H)
            }
        if max(a.y for a in alive) + ALIEN_H > PLAYER_TOP:
            self.over = True  # they've landed

    def _drop_bombs(self) -> None:
        for bomb in self.bombs:
            bomb[2] -= 1
            if bomb[2] == 0:
                bomb[1] += 1
                bomb[2] = BOMB_EVERY
        kept = []
        for x, y, clock in self.bombs:
            if (x, y) in self.shields:
                self.shields.discard((x, y))
            elif y >= PLAYER_TOP and y < SIZE and self._player_at(x, y):
                self._hit()
                return
            elif y < SIZE:
                kept.append([x, y, clock])
        self.bombs = kept
        chance = BOMB_CHANCE + 0.01 * self.wave
        if len(self.bombs) < MAX_BOMBS and self.rng.random() < chance:
            bottom = {}
            for alien in self._alive():  # only the lowest alien in a column can drop one
                if alien.x not in bottom or alien.y > bottom[alien.x].y:
                    bottom[alien.x] = alien
            alien = self.rng.choice(list(bottom.values()))
            self.bombs.append([alien.x + 1, alien.y + ALIEN_H, BOMB_EVERY])

    def _player_at(self, x: int, y: int) -> bool:
        dx = x - self.player
        return 0 <= dx < len(PLAYER[0]) and PLAYER[y - PLAYER_TOP][dx] == "#"

    def _hit(self) -> None:
        self.lives -= 1
        self.bombs = []
        self.shot = None
        self.over = self.lives == 0
        self.pause = 0 if self.over else HIT_PAUSE

    def _fly_saucer(self) -> None:
        if self.saucer is None:
            if self.rng.random() < SAUCER_CHANCE:
                heading = self.rng.choice((-1, 1))
                self.saucer = [-3 if heading > 0 else SIZE, heading]
            return
        if self.ticks % 2 == 0:
            self.saucer[0] += self.saucer[1]
            if not -3 <= self.saucer[0] <= SIZE:
                self.saucer = None

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        for i in range(self.lives - 1):  # lives still to come
            canvas.set(2 * i, 0, WHITE)
        if self.saucer:
            canvas.fill(self.saucer[0], SAUCER_ROW, 3, 1, RED)
        for alien in self._alive():
            colour = ALIEN_COLOURS[alien.row]
            canvas.bitmap(alien.x, alien.y, ALIEN_FRAMES[self.frame], {"#": colour})
        for x, y in self.shields:
            canvas.set(x, y, SHIELD_COLOUR)
        if self.shot:
            canvas.set(*self.shot, WHITE)
        for x, y, _ in self.bombs:
            canvas.set(x, y, RED)
        blink = self.pause and self.pause // 2 % 2
        colour = RED if self.over or blink else WHITE
        canvas.bitmap(self.player, PLAYER_TOP, PLAYER, {"#": colour})
        return canvas.grid()
