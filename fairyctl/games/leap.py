"""Leap: run right through an endless land made up as you go. Jump the gaps,
climb the steps, catch the coins, and land on the crawlers to squash them; walk
into one or fall down a gap and the run is over. Gaps grow wider and crawlers
more common the further you get.

Daylight, in colours a platform fan will know: blue sky, white clouds, brick
ground, green pipes, gold coins, a hero in a red cap and blue overalls.

Units are pixels (tiles) and y grows downwards. Positions are floats, but the hero
collides in the two columns he is drawn in, so he stands exactly while a leg you
can see is on the ground. The sky is one solid colour, so scrolling only changes
the pixels at the edges of things.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games.engine import LEFT, RIGHT, SIZE, UP, A, Input
from fairyctl.render import RGB, WHITE, Canvas, hue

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
GROUND_TOP = (12, 17)  # highest and lowest row of the ground's top
START = 3  # the hero's first column

EMPTY, GROUND, BRICK, PIPE = " ", "g", "b", "p"
COLOURS: dict[str, RGB] = {GROUND: hue(14), BRICK: hue(14), PIPE: hue(120)}
SKY = hue(200)
CLOUD = [".##.", "####"]
CAP, FACE, OVERALLS = hue(0), hue(30), hue(240)
CRAWLER = hue(36)
COIN = hue(54)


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
        self.clouds: list[tuple[int, int]] = [(12, 3)]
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

    def _column(self, top: int, blocks: tuple[int, ...] = (), kind: str = BRICK) -> None:
        cells = [EMPTY] * SIZE
        for y in range(top, SIZE):
            cells[y] = GROUND
        for y in blocks:
            cells[y] = kind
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
        if rng.random() < 0.6:
            self.clouds.append((start + rng.randrange(run), rng.randint(1, 5)))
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
        elif kind < 0.85:  # a wide gap with a ledge of bricks to cross it on
            ledge = self.ground - 3
            self._gap(2)
            x = len(self.columns)
            for _ in range(3):
                self._column(SIZE, (ledge,))
            self.coins |= {(x + i, ledge - 1) for i in range(3)}
            self._gap(2)
        else:  # a pipe
            height = rng.randint(2, 3)
            pipe = tuple(range(self.ground - height, self.ground))
            for _ in range(2):
                self._column(self.ground, pipe, PIPE)

    def tile(self, x: int, y: int) -> str:
        if x < 0:
            return GROUND  # no going back past the start
        if not 0 <= y < SIZE:
            return EMPTY
        while x >= len(self.columns):
            self._extend()
        return self.columns[x][y]

    def _solid_box(self, left: int, y: float, width: int, height: int) -> bool:
        return any(
            self.tile(tx, ty) != EMPTY
            for tx in range(left, left + width)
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
        sides = [b for b in (LEFT, RIGHT) if b in keys.held or b in keys.pressed]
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
        if self._solid_box(column(x), self.y, HERO_W, HERO_H):
            x = float(column(self.x))  # against the wall
        self.x = x
        y = self.y + self.vy
        self.on_ground = False
        if self._solid_box(column(self.x), y, HERO_W, HERO_H):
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
            beside = abs(column(c.x) - column(self.x)) < HERO_W
            touching = beside and c.y - HERO_H < self.y < c.y + 2
            if not (c.alive and touching):
                continue
            if self.vy > 0 and self.y + HERO_H <= c.y + 1:  # landed on top
                c.alive = False
                self.vy = STOMP_BOUNCE
                self.bonus += STOMP_POINTS
            else:
                self.over = True

    def _catch_coins(self) -> None:
        left, top = column(self.x), math.floor(self.y)
        caught = {
            (x, y)
            for x in range(left, left + HERO_W)
            for y in range(top, math.ceil(self.y + HERO_H))
        } & self.coins
        self.coins -= caught
        self.bonus += COIN_POINTS * len(caught)

    # Drawing --------------------------------------------------------------------------

    def draw(self) -> curtain.Grid:
        canvas = Canvas()
        canvas.fill(0, 0, SIZE, SIZE, SKY)
        for x, y in self.clouds:
            canvas.bitmap(x - self.camera, y, CLOUD, {"#": WHITE})
        for sx in range(SIZE):
            for y in range(SIZE):
                kind = self.tile(self.camera + sx, y)
                if kind != EMPTY:
                    canvas.set(sx, y, COLOURS[kind])
        for x, y in self.coins:
            canvas.set(x - self.camera, y, COIN)
        for c in self.crawlers:
            if c.alive:
                left = column(c.x) - self.camera
                canvas.fill(left, c.y, 2, 2, CRAWLER)
                canvas.set(left if c.heading < 0 else left + 1, c.y, WHITE)
        self._draw_hero(canvas)
        return canvas.grid()

    def _draw_hero(self, canvas: Canvas) -> None:
        left, top = column(self.x) - self.camera, round(self.y)
        face = "fo" if self.facing > 0 else "of"
        walking = self.on_ground and self.vx
        legs = ["l.", ".l"][self.ticks // 3 % 2] if walking else "ll"
        palette = {"c": CAP, "f": FACE, "o": WHITE, "l": OVERALLS}
        if self.over:
            palette = dict.fromkeys(palette, WHITE)
        canvas.bitmap(left, top, ["cc", face, legs], palette)


def column(x: float) -> int:
    """The column a position is drawn in (rounding halves up)."""
    return math.floor(x + 0.5)
