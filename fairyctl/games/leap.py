"""Leap: run right through an endless land made up as you go. Jump the gaps,
climb the steps, catch the coins, and land on the crawlers to squash them; walk
into one or fall down a gap and the run is over. Gaps grow wider and crawlers
more common the further you get.

Units are pixels (tiles), positions are floats, and y grows downwards. The land
is solid colours on black, so scrolling only changes the pixels at its edges.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import LEFT, RIGHT, SIZE, UP, A, Input
from fairyctl.render import RGB, WHITE, YELLOW, Canvas, hue

FPS = 15
WALK = 0.34  # tiles a tick
GRAVITY = 0.08
JUMP = -0.85  # about 4.5 tiles high and 7 across
SHORT_JUMP = -0.3  # let go early and the rise stops here
MAX_FALL = 0.9
STOMP_BOUNCE = -0.6
CRAWL = 0.08
HERO_W, HERO_H = 2, 3
CAMERA_LEAD = 8  # the hero's column on screen once the land scrolls
COIN_POINTS = 10
STOMP_POINTS = 20
FAR = 600  # columns until the land is at its hardest
GROUND_TOP = (12, 17)  # highest and lowest row of the grass
START = 3  # the hero's first column

EMPTY, GRASS, DIRT, STONE = " ", "g", "d", "s"
COLOURS: dict[str, RGB] = {GRASS: hue(120), DIRT: hue(24), STONE: hue(185)}
HERO = hue(300)
CRAWLER = hue(0)


@dataclass
class Crawler:
    x: float
    y: int  # top row; crawlers are 2x2
    heading: int = -1
    alive: bool = True


class Leap:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.columns: list[str] = []
        self.coins: set[tuple[int, int]] = set()
        self.crawlers: list[Crawler] = []
        self.ground = 16
        self._flat(24)
        self.x, self.y = float(START), float(self.ground - HERO_H)
        self.furthest = START
        self.vx = self.vy = 0.0
        self.facing = 1
        self.on_ground = True
        self.camera = 0
        self.ticks = 0
        self.bonus = 0
        self.score = 0
        self.over = False

    # The land -------------------------------------------------------------------

    def _column(self, top: int, stone: tuple[int, ...] = ()) -> None:
        cells = [EMPTY] * SIZE
        for y in range(top, SIZE):
            cells[y] = GRASS if y == top else DIRT
        for y in stone:
            cells[y] = STONE
        self.columns.append("".join(cells))

    def _flat(self, width: int) -> None:
        for _ in range(width):
            self._column(self.ground)

    def _gap(self, width: int) -> None:
        for _ in range(width):
            self._column(SIZE)

    def _extend(self) -> None:
        """Add the next stretch of land: some flat ground, then a challenge."""
        hard = min(1.0, len(self.columns) / FAR)
        rng = self.rng
        start = len(self.columns)
        run = rng.randint(4, 8)
        self._flat(run)
        if rng.random() < 0.35:  # a row of coins to jump for
            self.coins |= {(start + i, self.ground - 4) for i in range(1, run - 1)}
        if run >= 6 and rng.random() < 0.15 + 0.45 * hard:
            self.crawlers.append(Crawler(start + run // 2, self.ground - 2))
        kind = rng.random()
        if kind < 0.4:
            self._gap(rng.randint(2, 3 + round(2 * hard)))
        elif kind < 0.65:
            top, bottom = GROUND_TOP
            self.ground = min(bottom, max(top, self.ground + rng.choice((-2, -1, 1, 2))))
        elif kind < 0.85:  # a wide gap with a stone ledge to cross it on
            ledge = self.ground - 3
            self._gap(2)
            x = len(self.columns)
            for _ in range(3):
                self._column(SIZE, (ledge,))
            self.coins |= {(x + i, ledge - 1) for i in range(3)}
            self._gap(2)
        else:  # a stone pillar
            height = rng.randint(1, 3)
            for _ in range(2):
                self._column(self.ground, tuple(range(self.ground - height, self.ground)))

    def tile(self, x: int, y: int) -> str:
        if x < 0:
            return STONE  # no going back past the start
        if not 0 <= y < SIZE:
            return EMPTY
        while x >= len(self.columns):
            self._extend()
        return self.columns[x][y]

    def _solid_box(self, x: float, y: float, width: int, height: int) -> bool:
        return any(
            self.tile(tx, ty) != EMPTY
            for tx in range(math.floor(x), math.ceil(x + width))
            for ty in range(math.floor(y), math.ceil(y + height))
        )

    # Playing ----------------------------------------------------------------------

    def step(self, keys: Input) -> None:
        self.ticks += 1
        self._run(keys)
        self._crawl()
        self._meet_crawlers()
        self._catch_coins()
        if self.y >= SIZE:
            self.over = True
        self.camera = max(self.camera, math.floor(self.x) - CAMERA_LEAD)
        self.furthest = max(self.furthest, math.floor(self.x))
        self.score = self.furthest - START + self.bonus

    def _run(self, keys: Input) -> None:
        sides = [b for b in (LEFT, RIGHT) if b in keys.held]
        self.vx = WALK * (1 if sides == [RIGHT] else -1 if sides == [LEFT] else 0)
        if self.vx:
            self.facing = 1 if self.vx > 0 else -1
        jump = any(b in (A, UP) for b in keys.pressed)
        if jump and self.on_ground:
            self.vy = JUMP
        elif self.vy < SHORT_JUMP and not ({A, UP} & keys.held):
            self.vy = SHORT_JUMP
        self.vy = min(self.vy + GRAVITY, MAX_FALL)

        x = max(float(self.camera), self.x + self.vx)
        if self._solid_box(x, self.y, HERO_W, HERO_H):
            x = math.floor(x + HERO_W) - HERO_W if self.vx > 0 else math.floor(x) + 1.0
        self.x = x
        y = self.y + self.vy
        self.on_ground = False
        if self._solid_box(self.x, y, HERO_W, HERO_H):
            if self.vy > 0:
                y = math.floor(y + HERO_H) - HERO_H
                self.on_ground = True
            else:
                y = math.floor(y) + 1.0
            self.vy = 0.0
        self.y = y

    def _crawl(self) -> None:
        for c in self.crawlers:
            if not c.alive or abs(c.x - self.x) > SIZE:
                continue
            x = c.x + c.heading * CRAWL
            ahead = math.floor(x) if c.heading < 0 else math.floor(x) + 2
            blocked = self.tile(ahead, c.y) != EMPTY or self.tile(ahead, c.y + 1) != EMPTY
            if blocked or self.tile(ahead, c.y + 2) == EMPTY:
                c.heading = -c.heading
            else:
                c.x = x

    def _meet_crawlers(self) -> None:
        for c in self.crawlers:
            touching = abs(c.x - self.x) < HERO_W and c.y - HERO_H < self.y < c.y + 2
            if not (c.alive and touching):
                continue
            if self.vy > 0 and self.y + HERO_H <= c.y + 1:  # landed on top
                c.alive = False
                self.vy = STOMP_BOUNCE
                self.bonus += STOMP_POINTS
            else:
                self.over = True

    def _catch_coins(self) -> None:
        left, top = math.floor(self.x), math.floor(self.y)
        caught = {
            (x, y)
            for x in range(left, math.ceil(self.x + HERO_W))
            for y in range(top, math.ceil(self.y + HERO_H))
        } & self.coins
        self.coins -= caught
        self.bonus += COIN_POINTS * len(caught)

    # Drawing --------------------------------------------------------------------------

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        for sx in range(SIZE):
            for y in range(SIZE):
                kind = self.tile(self.camera + sx, y)
                if kind != EMPTY:
                    canvas.set(sx, y, COLOURS[kind])
        for x, y in self.coins:
            canvas.set(x - self.camera, y, YELLOW)
        for c in self.crawlers:
            if c.alive:
                left = round(c.x) - self.camera
                canvas.fill(left, c.y, 2, 2, CRAWLER)
                canvas.set(left if c.heading < 0 else left + 1, c.y, WHITE)
        self._draw_hero(canvas)
        return canvas.grid()

    def _draw_hero(self, canvas: Canvas) -> None:
        left, top = round(self.x) - self.camera, round(self.y)
        colour = hue(0) if self.over else HERO
        eye = ["#o", "##"] if self.facing > 0 else ["o#", "##"]
        walking = self.on_ground and self.vx
        legs = ["#.", ".#"][self.ticks // 3 % 2] if walking else "##"
        canvas.bitmap(left, top, [*eye, legs], {"#": colour, "o": WHITE})
