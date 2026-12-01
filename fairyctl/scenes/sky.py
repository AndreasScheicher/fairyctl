"""The sky, live: the Moon tonight, and the International Space Station overhead.

The Moon's place comes from the Astronomical Almanac's low-precision formulas (good
to about a degree), its phase from the time since a known new moon. The station's
positions come from wheretheiss.at, which computes them from NORAD's orbital
elements; between them it follows its orbit, which is a great circle.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue
from fairyctl.scenes import daynight, weather
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
Point = daynight.Point
Frames = Iterator[curtain.Grid]
J2000 = daynight.J2000


# The Moon ----------------------------------------------------------------------------

MOON_SIZE = 12
MOON_LEFT, MOON_TOP = 4, 0
HORIZON_ROW = 19  # the strip below the Moon: the sky from east through south to west
SKY_ROWS = (13, 18)  # rows for altitudes from 90 (top) down to 0
LIT, SHADOW = render.hue(50), render.hue(245)
GROUND = hue(120)


def moon_position(when: datetime) -> Point:
    """The point on Earth where the Moon is straight overhead at `when`: its
    declination and the longitude below it."""
    days = (when - J2000).total_seconds() / 86400
    mean = math.radians(218.316 + 13.176396 * days)
    anomaly = math.radians(134.963 + 13.064993 * days)
    node = math.radians(93.272 + 13.229350 * days)
    longitude = mean + math.radians(6.289) * math.sin(anomaly)
    latitude = math.radians(5.128) * math.sin(node)
    tilt = math.radians(23.439)
    declination = math.asin(
        math.sin(latitude) * math.cos(tilt)
        + math.cos(latitude) * math.sin(tilt) * math.sin(longitude)
    )
    right_ascension = math.atan2(
        math.sin(longitude) * math.cos(tilt) - math.tan(latitude) * math.sin(tilt),
        math.cos(longitude),
    )
    sidereal = 280.46061837 + 360.98564736629 * days
    below = (math.degrees(right_ascension) - sidereal + 180) % 360 - 180
    return math.degrees(declination), below


def altitude_azimuth(place: Point, overhead: Point) -> tuple[float, float]:
    """(altitude, azimuth) in degrees of a body overhead at `overhead`, seen from
    `place`. Azimuth runs from north (0) through east (90)."""
    lat, lon = map(math.radians, place)
    dec, sub_lon = map(math.radians, overhead)
    hour = lon - sub_lon
    sine = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(hour)
    altitude = math.asin(max(-1.0, min(1.0, sine)))
    azimuth = math.atan2(
        -math.cos(dec) * math.sin(hour),
        math.sin(dec) * math.cos(lat) - math.cos(dec) * math.sin(lat) * math.cos(hour),
    )
    return math.degrees(altitude), math.degrees(azimuth) % 360


def moon_disc(phase: float, size: int = MOON_SIZE, southern: bool = False) -> dict:
    """The Moon's disc as {(x, y): lit}, like weather.moon_pixels but any size."""
    middle = (size - 1) / 2
    radius = size / 2
    edge = math.cos(2 * math.pi * phase)
    pixels = {}
    for y in range(size):
        for x in range(size):
            u, v = (x - middle) / radius, (y - middle) / radius
            if u * u + v * v > 1:
                continue
            half = math.sqrt(1 - v * v)
            if southern:
                u = -u
            pixels[x, y] = u > edge * half if phase < 0.5 else u < -edge * half
    return pixels


def sky_column(azimuth: float) -> int:
    """The strip shows the sky round from north-east (left) through south to
    north-west (right), where the Moon is in the northern hemisphere's evenings."""
    return min(max(round((azimuth - 45) / 270 * (SIZE - 1)), 0), SIZE - 1)


def moon(home: Point | None, now: Callable[[], datetime]) -> Frames:
    """Tonight's Moon: big, in its real phase, with stars twinkling round it. Below,
    a strip of sky from north-east through south to north-west over the green
    horizon, with the Moon where it stands from home: higher up the higher it is,
    and the strip's edge dark while it is below the horizon."""
    rng = random.Random()
    stars: dict[tuple[int, int], int] = {}
    while True:
        when = now()
        phase = weather.moon_phase(when.astimezone(UTC))
        southern = home is not None and home[0] < 0
        canvas = render.Canvas()
        for spot, left in list(stars.items()):
            canvas.set(*spot, WHITE)
            stars[spot] = left - 1
            if left <= 1:
                del stars[spot]
        if rng.random() < 0.2:
            stars[(rng.choice((0, 1, 2, 17, 18, 19)), rng.randrange(0, 12))] = rng.randint(5, 20)
        for (x, y), lit in moon_disc(phase, southern=southern).items():
            canvas.set(MOON_LEFT + x, MOON_TOP + y, LIT if lit else SHADOW)
        for x in range(SIZE):
            canvas.set(x, HORIZON_ROW, GROUND)
        if home is not None:
            altitude, azimuth = altitude_azimuth(home, moon_position(when.astimezone(UTC)))
            if altitude > 0:
                top, bottom = SKY_ROWS
                row = round(bottom - altitude / 90 * (bottom - top))
                canvas.set(sky_column(azimuth), row, LIT)
            else:
                canvas.set(sky_column(azimuth), HORIZON_ROW, SHADOW)  # below the horizon
        yield canvas.grid()


# The space station -----------------------------------------------------------------

ISS_URL = "https://api.wheretheiss.at/v1/satellites/25544/positions"
ISS_STEP = timedelta(minutes=10)  # between the positions asked for
ISS_POINTS = 10  # the most the service gives at once: 90 minutes, about an orbit
ISS_REFRESH = 30 * 60  # seconds
NEAR = 2000  # km from home within which the station is above the horizon, roughly
EARTH_RADIUS = 6371.0
STATION = WHITE  # blinking, so it stands out from the home pixel and the map
TRACK = hue(170)


@dataclass(frozen=True)
class Track:
    """The station's positions at known times (seconds since 1970), in order."""

    times: tuple[float, ...]
    points: tuple[Point, ...]

    def at(self, when: float) -> Point | None:
        """Where it is at `when`, between two known positions along the great
        circle through them, or None outside the times known."""
        for (t0, p0), (t1, p1) in zip(
            zip(self.times, self.points, strict=True),
            zip(self.times[1:], self.points[1:], strict=True),
            strict=False,
        ):
            if t0 <= when <= t1:
                return _between(p0, p1, (when - t0) / (t1 - t0))
        return None


def iss_query(now: float) -> dict[str, str]:
    start = math.floor(now)
    step = ISS_STEP.total_seconds()
    times = ",".join(str(int(start + i * step)) for i in range(ISS_POINTS))
    return {"timestamps": times, "units": "kilometers"}


def parse_track(data: Any) -> Track:
    try:
        rows = sorted(data, key=lambda row: row["timestamp"])
        return Track(
            tuple(float(row["timestamp"]) for row in rows),
            tuple((float(row["latitude"]), float(row["longitude"])) for row in rows),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected station data: {exc!r}") from None


def _vector(point: Point) -> tuple[float, float, float]:
    lat, lon = map(math.radians, point)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def _between(a: Point, b: Point, share: float) -> Point:
    """The point `share` of the way from a to b along the great circle."""
    va, vb = _vector(a), _vector(b)
    dot = max(-1.0, min(1.0, sum(x * y for x, y in zip(va, vb, strict=True))))
    angle = math.acos(dot)
    if angle < 1e-9:
        return a
    wa, wb = (
        math.sin((1 - share) * angle) / math.sin(angle),
        math.sin(share * angle) / math.sin(angle),
    )
    x, y, z = (wa * p + wb * q for p, q in zip(va, vb, strict=True))
    return math.degrees(math.atan2(z, math.hypot(x, y))), math.degrees(math.atan2(y, x))


def distance(a: Point, b: Point) -> float:
    """Kilometres along the ground."""
    dot = sum(x * y for x, y in zip(_vector(a), _vector(b), strict=True))
    return EARTH_RADIUS * math.acos(max(-1.0, min(1.0, dot)))


def iss(
    home: Point | None,
    now: Callable[[], datetime],
    track: Callable[[], Track | None],
) -> Frames:
    """The space station over the day-and-night map: where it is now (blinking
    white, with its path for the next hour and a half dotted teal), moving smoothly.
    When it passes within reach of home, so it is above the horizon there, the
    clock turns white."""
    blink = True
    while True:
        when = now()
        known = track()
        grid = daynight.draw(when, home, blink)
        position = known.at(when.timestamp()) if known else None
        if known and position:
            seconds = when.timestamp()
            for minute in range(4, 90, 4):
                ahead = known.at(seconds + minute * 60)
                spot = ahead and daynight.pixel_of(ahead)
                if spot:
                    grid[spot[1]][spot[0]] = TRACK
            near = home is not None and distance(home, position) < NEAR
            spot = daynight.pixel_of(position)
            if spot and blink:
                grid[spot[1]][spot[0]] = STATION
            if near:  # the clock lights up white
                for row in grid[daynight.MAP_ROWS + 1 :]:
                    row[:] = [WHITE if p != OFF else p for p in row]
        yield grid
        blink = not blink
