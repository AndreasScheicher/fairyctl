"""The sky, live: the Moon tonight, and the International Space Station overhead.

The Moon's place comes from the Astronomical Almanac's low-precision formulas (good
to about a degree), its phase from the time since a known new moon. The station
follows its orbit from CelesTrak's elements (see satellites.py), which stay good for
days, so its path for the next orbit is known at once.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RED, WHITE, hue
from fairyctl.scenes import daynight, earthview, satellites, weather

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

NEAR = 2000  # km from home within which the station is above the horizon, roughly
EARTH_RADIUS = 6371.0
STATION = RED  # blinking, so it stands out from the home pixel and the map
TRACK = WHITE  # its path for the next orbit
TRACK_STEP = 60.0  # seconds between the points of the path: about a pixel apart


def _vector(point: Point) -> tuple[float, float, float]:
    lat, lon = map(math.radians, point)
    return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)


def distance(a: Point, b: Point) -> float:
    """Kilometres along the ground."""
    dot = sum(x * y for x, y in zip(_vector(a), _vector(b), strict=True))
    return EARTH_RADIUS * math.acos(max(-1.0, min(1.0, dot)))


def iss(
    home: Point | None,
    now: Callable[[], datetime],
    orbits: Callable[[], tuple[satellites.Orbit, ...] | None],
) -> Frames:
    """The space station over the day-and-night map: where it is now (blinking
    red), with a white line along its path for the next orbit, from CelesTrak's
    elements for the stations. When it passes within reach of home, so it is
    above the horizon there, the clock turns white."""
    blink = True
    while True:
        when = now()
        grid = daynight.draw(when, home, blink)
        found = satellites.station(orbits() or ())
        if found:
            seconds = when.timestamp()
            for point in satellites.path(found, seconds, step=TRACK_STEP)[1:]:
                spot = daynight.pixel_of(earthview.place_of(point))
                if spot:
                    grid[spot[1]][spot[0]] = TRACK
            position = earthview.place_of(satellites.position(found, seconds))
            spot = daynight.pixel_of(position)
            if spot and blink:
                grid[spot[1]][spot[0]] = STATION
            if home is not None and distance(home, position) < NEAR:  # the clock lights up
                for row in grid[daynight.MAP_ROWS + 1 :]:
                    row[:] = [WHITE if p != OFF else p for p in row]
        yield grid
        blink = not blink
