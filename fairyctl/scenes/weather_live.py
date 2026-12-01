"""The weather, live: the same layout as the weather loop (weather.py), but streamed,
so nothing has to repeat every eight frames and everything can move finely.

- Clouds are separate puffs that drift at the real wind's pace and direction, a
  fraction of a pixel per frame, more and bigger ones the cloudier it is.
- The sun's rays turn slowly. At night stars twinkle at random round the moon,
  and on a clear night a shooting star crosses now and then.
- Rain and snow fall in each hour's column of the timeline, drop by drop, more
  often the likelier they are; snowflakes sway as they fall. A thunderstorm
  throws lightning, and in a gale streaks of wind fly past.
- With no rain ahead, a light runs along the temperature curve from now to later.

The weather comes from a function that returns the latest (or None while it is
still being fetched), so a stream can run for hours with fresh data.
"""

from __future__ import annotations

import math
import random
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from fairyctl import flags, render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import BLUE, OFF, WHITE, YELLOW, Canvas
from fairyctl.scenes import weather
from fairyctl.scenes.weather import (
    CLOUD_BOTTOM,
    FLAG_LEFT,
    FORECAST_HOURS,
    HOUR_WIDTH,
    SNOW_CODES,
    THUNDER_CODES,
    TIMELINE_BOTTOM,
    TIMELINE_TOP,
    WIDTH,
    Weather,
)

FPS = 10
REFRESH = 15 * 60  # seconds between fetches of fresh weather
DRIFT_PER_MS = 0.015  # pixels per frame that clouds drift for each m/s of wind
SUN_TURN = 0.6  # degrees per frame that the rays turn
CLOUDS = [(15, 1, (4, 6)), (40, 2, (5, 7)), (65, 3, (6, 9)), (85, 4, (8, 11))]  # cover %
RAIN_SPEED = 0.8  # rows per frame
SNOW_SPEED = 0.25
LIGHTNING_CHANCE = 0.012  # per frame in a thunderstorm: one every 8 s or so
SHOOTING_STAR_CHANCE = 0.004  # per frame on a clear night
GALE_FORCE = 6  # Beaufort from which streaks of wind fly past
THICK = 65  # cloud cover % that hides the sun, the moon and the stars
PULSE_SPEED = 0.4  # columns per frame for the light running along the temperatures


@dataclass
class _Puff:
    x: float
    width: int
    height: int
    shape: tuple[int, ...]  # for each column, how many rows up from the bottom


def _puff(rng: random.Random, x: float, widths: tuple[int, int]) -> _Puff:
    """A cloud: rounded on top, flat underneath, a little lumpy."""
    width = rng.randint(*widths)
    height = min(1 + width // 3, CLOUD_BOTTOM + 1)
    shape = []
    for column in range(width):
        middle = (column + 0.5) / width * 2 - 1  # -1 at the left edge to 1 at the right
        rows = height * math.sqrt(max(1 - middle * middle, 0)) + rng.uniform(-0.4, 0.6)
        shape.append(max(1, min(round(rows), height)))
    return _Puff(x, width, height, tuple(shape))


def cloud_count(cover: int) -> tuple[int, tuple[int, int]]:
    """(how many puffs, their widths) for a cloud cover in %."""
    chosen = (0, (0, 0))
    for threshold, count, widths in CLOUDS:
        if cover >= threshold:
            chosen = (count, widths)
    return chosen


def drift(wind: Weather) -> float:
    """Pixels per frame the clouds move right (negative: left). The wind's direction
    is where it comes from, so a westerly (270) blows them east, to the right."""
    east = -math.sin(math.radians(wind.wind_direction))
    return wind.wind_speed * DRIFT_PER_MS * east


class _Sky:
    """Everything that moves, kept from frame to frame. A new forecast keeps the
    clouds where they are, only adding or removing some."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.puffs: list[_Puff] = []
        self.drops: list[list[float]] = []  # [column, row]
        self.stars: dict[tuple[int, int], int] = {}
        self.shooting: list[float] | None = None  # [x, y]
        self.streaks: list[list[float]] = []  # [x, row, speed]
        self.flash = 0
        self.pulse = 0.0
        self.t = 0

    def clouds(self, now: Weather) -> None:
        cover = now.cloud_cover
        if now.code in weather.PRECIPITATION_CODES:
            cover = max(cover, 40)
        count, widths = cloud_count(cover)
        while len(self.puffs) < count:
            spread = WIDTH + 8
            x = (len(self.puffs) * spread / max(count, 1) + self.rng.uniform(0, 4)) % spread
            self.puffs.append(_puff(self.rng, x - 4, widths))
        del self.puffs[count:]
        speed = drift(now)
        for puff in self.puffs:
            puff.x += speed
            if puff.x > WIDTH + 1 or puff.x + puff.width < -1:  # gone: a new one comes in
                fresh = _puff(self.rng, 0, widths)
                fresh.x = -fresh.width if speed > 0 else WIDTH
                self.puffs[self.puffs.index(puff)] = fresh


def frames(
    current: Callable[[], Weather | None],
    rng: random.Random | None = None,
    flag: str | None = None,
) -> Iterator[curtain.Grid]:
    """Endless frames of the weather that `current()` returns at each frame."""
    sky = _Sky(rng or random.Random())
    bitmap = flags.flag(flag) if flag else None
    while True:
        now = current()
        sky.t += 1
        yield waiting(sky.t) if now is None else _frame(now, sky, bitmap)


def waiting(t: int) -> curtain.Grid:
    """While the first forecast is on its way: three dots taking turns."""
    canvas = Canvas()
    for i in range(3):
        canvas.set(7 + 3 * i, 9, WHITE if t // 4 % 3 == i else render.hue(220))
    return canvas.grid()


def _frame(now: Weather, sky: _Sky, flag: tuple[str, ...] | None) -> curtain.Grid:
    canvas = Canvas()
    sky.clouds(now)
    thick = now.cloud_cover >= THICK or now.code in weather.PRECIPITATION_CODES
    if now.code in weather.FOG_CODES:
        _fog(canvas, sky.t)
    else:
        if not thick:
            if now.is_day:
                _sun(canvas, sky.t)
            else:
                _night(canvas, now, sky)
        for puff in sky.puffs:
            _draw_puff(canvas, puff)
    if flag:
        weather.draw_flag(canvas, flag)
    if now.rain_ahead:
        _precipitation(canvas, now, sky)
    elif now.temperature_hours:
        _temperatures(canvas, now, sky)
    if now.beaufort >= GALE_FORCE:
        _streaks(canvas, now, sky)
    if now.code in THUNDER_CODES:
        _lightning(canvas, sky)
    weather.draw_numbers(canvas, now)
    return canvas.grid()


def _draw_puff(canvas: Canvas, puff: _Puff) -> None:
    left = round(puff.x)
    for column, rows in enumerate(puff.shape):
        for up in range(rows):
            canvas.set(left + column, CLOUD_BOTTOM - up, WHITE)


def _sun(canvas: Canvas, t: int) -> None:
    """A quarter of the sun in the corner, its eight rays turning slowly."""
    for x, y in weather.SUN_DISC:
        canvas.set(x, y, YELLOW)
    turn = t * SUN_TURN
    for ray in range(8):
        angle = math.radians(turn + ray * 45)
        for distance in (4.6, 5.6):
            x, y = round(distance * math.cos(angle)), round(distance * math.sin(angle))
            if x >= 0 and y >= 0:
                canvas.set(x, y, YELLOW)


def _night(canvas: Canvas, now: Weather, sky: _Sky) -> None:
    rng = sky.rng
    if rng.random() < 0.25:  # a star lights up for a moment
        spot = (rng.randrange(weather.MOON_LEFT + weather.MOON_SIZE + 1, FLAG_LEFT - 1),
                rng.randrange(0, CLOUD_BOTTOM + 1))  # fmt: skip
        sky.stars[spot] = rng.randint(4, 15)
    for spot, left in list(sky.stars.items()):
        canvas.set(*spot, WHITE)
        sky.stars[spot] = left - 1
        if left <= 1:
            del sky.stars[spot]
    for (x, y), lit in weather.moon_pixels(now.moon_phase, now.southern).items():
        canvas.set(weather.MOON_LEFT + x, y, YELLOW if lit else weather.MOON_SHADOW)
    if sky.shooting is None and now.cloud_cover < 15 and rng.random() < SHOOTING_STAR_CHANCE:
        sky.shooting = [rng.uniform(10, 16), 0.0]
    if sky.shooting is not None:
        x, y = sky.shooting
        canvas.set(round(x), round(y), WHITE)
        canvas.set(round(x) + 1, round(y) - 1, render.hue(50))
        sky.shooting = [x - 0.8, y + 0.5]
        if y > CLOUD_BOTTOM:
            sky.shooting = None


def _fog(canvas: Canvas, t: int) -> None:
    """Bands of mist drifting at their own pace, the lower ones slower."""
    for band, row in enumerate(range(0, CLOUD_BOTTOM + 1, 2)):
        offset = t * (0.15 - 0.03 * band)
        for x in range(WIDTH):
            if (x - offset + band * 5) % 9 < 6:
                canvas.set(x, row, WHITE)


def _precipitation(canvas: Canvas, now: Weather, sky: _Sky) -> None:
    """Drops falling through the timeline, each hour in its own column, a new one
    starting more often the likelier rain is that hour. Snow drifts down slowly,
    swaying from side to side."""
    snow = now.code in SNOW_CODES
    speed = SNOW_SPEED if snow else RAIN_SPEED
    for hour, chance in enumerate(now.rain_hours[:FORECAST_HOURS]):
        if sky.rng.random() < chance / 100 * speed * 0.35:
            sky.drops.append([hour * HOUR_WIDTH, TIMELINE_TOP - 1.0])
    for drop in sky.drops:
        drop[1] += speed
        column, row = drop
        if snow:
            canvas.set(round(column + 0.6 * math.sin(row * 2)), round(row), WHITE)
        else:
            canvas.set(round(column), round(row), BLUE)
            canvas.set(round(column), round(row) - 1, BLUE)
    sky.drops = [d for d in sky.drops if d[1] < TIMELINE_BOTTOM + 0.5]


def _temperatures(canvas: Canvas, now: Weather, sky: _Sky) -> None:
    """The temperature curve for the hours ahead, with a light running along it from
    now to later and starting again."""
    sky.pulse = (sky.pulse + PULSE_SPEED) % (WIDTH + 10)
    previous = None
    for x, (y, celsius) in enumerate(weather.snake_rows(now.temperature_hours)):
        rows = [y]
        if previous is not None and abs(y - previous) > 1:
            towards = 1 if y > previous else -1
            rows = list(range(previous + towards, y + towards, towards))
        colour = WHITE if abs(x - sky.pulse) < 1 else weather.temperature_colour(celsius)
        for row in rows:
            canvas.set(x, row, colour)
        previous = y


def _streaks(canvas: Canvas, now: Weather, sky: _Sky) -> None:
    """Streaks of wind racing across the gap between sky and timeline, and below it."""
    right = drift(now) >= 0
    if sky.rng.random() < 0.08:
        start = -3.0 if right else WIDTH + 2.0
        sky.streaks.append([start, sky.rng.choice((6, 12)), sky.rng.uniform(1.2, 2.0)])
    for streak in sky.streaks:
        streak[0] += streak[2] if right else -streak[2]
        for back in range(3):
            canvas.set(round(streak[0]) - (back if right else -back), int(streak[1]), WHITE)
    sky.streaks = [s for s in sky.streaks if -4 < s[0] < WIDTH + 4]


def _lightning(canvas: Canvas, sky: _Sky) -> None:
    if sky.flash == 0 and sky.rng.random() < LIGHTNING_CHANCE:
        sky.flash = 3
    if sky.flash:
        sky.flash -= 1
        left = 3 + (sky.t * 7) % 12  # somewhere new each time
        canvas.fill(left - 1, TIMELINE_TOP, 5, TIMELINE_BOTTOM - TIMELINE_TOP + 1, OFF)
        canvas.bitmap(left, TIMELINE_TOP - 1, ("y..", ".y.", "yyy", ".y.", "y..", "y.."),
                      weather.SKY_PALETTE)  # fmt: skip


class Refreshing:
    """The latest weather from `fetch`, fetched again in the background every
    REFRESH seconds. None until the first fetch has come back. A failed fetch keeps
    the weather it had and tries again later."""

    def __init__(
        self,
        fetch: Callable[[], Weather],
        every: float = REFRESH,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._every = every
        self._clock = clock
        self._next = clock()
        self._busy = False
        self.latest: Weather | None = None
        self.error: Exception | None = None

    def __call__(self) -> Weather | None:
        if not self._busy and self._clock() >= self._next:
            self._busy = True
            self._next = self._clock() + self._every
            threading.Thread(target=self._run, daemon=True).start()
        return self.latest

    def _run(self) -> None:
        try:
            self.latest = self._fetch()
            self.error = None
        except Exception as exc:  # noqa: BLE001
            self.error = exc  # keep the old weather and try again later
        finally:
            self._busy = False
