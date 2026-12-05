"""Where on Earth it is day and night right now: a world map lit by the real Sun.

The Sun's position comes from the Astronomical Almanac's low-precision formulas
(good to about 0.01 degrees, far finer than a pixel). Each pixel is coloured by
how high the Sun stands there: day, twilight or night. A clock shows local time,
and the home location from the config file, if any, blinks.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import earth_map

SIZE = curtain.CURTAIN_COLUMNS
MAP_ROWS = 14
NORTH, SOUTH = 75.0, -65.0  # latitudes at the top and bottom of the map
SAMPLES = 3  # per side of a pixel
TWILIGHT = (-12.0, 3.0)  # sun altitudes (degrees) shown as the band of dusk and dawn
J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)

LAND = (32, 135)  # hues of land from bare desert ("0" on the map) to dense forest ("9")
DAY = {
    ".": hue(225),
    "i": WHITE,
    "t": hue(165),  # tundra: grey-green, apart from forest and from the sea
    **{str(grade): render.ramp(*LAND, grade / 9) for grade in range(10)},
}
NIGHT_LAND = hue(265)  # land, desert and ice in the dark; the sea goes black
DUSK = (45, -80)  # twilight hues: gold as the Sun sets, through red, to violet
SUN = hue(58)
CLOCK_DAY, CLOCK_NIGHT, CLOCK = hue(55), hue(235), WHITE

Point = tuple[float, float]  # (latitude, longitude) in degrees


def sun_position(when: datetime) -> Point:
    """The point on Earth where the Sun is straight overhead at `when` (timezone-aware)."""
    n = (when - J2000).total_seconds() / 86400  # days since J2000
    mean_longitude = 280.460 + 0.9856474 * n
    anomaly = math.radians(357.528 + 0.9856003 * n)
    ecliptic = math.radians(
        mean_longitude + 1.915 * math.sin(anomaly) + 0.020 * math.sin(2 * anomaly)
    )
    tilt = math.radians(23.439 - 0.0000004 * n)
    declination = math.asin(math.sin(tilt) * math.sin(ecliptic))
    right_ascension = math.atan2(math.cos(tilt) * math.sin(ecliptic), math.cos(ecliptic))
    sidereal = 280.46061837 + 360.98564736629 * n  # Greenwich sidereal time, degrees
    longitude = (math.degrees(right_ascension) - sidereal + 180) % 360 - 180
    return math.degrees(declination), longitude


def sun_altitude(place: Point, sun: Point) -> float:
    """How many degrees the Sun stands above the horizon at `place`."""
    lat, lon = map(math.radians, place)
    sun_lat, sun_lon = map(math.radians, sun)
    sine = math.sin(lat) * math.sin(sun_lat) + math.cos(lat) * math.cos(sun_lat) * math.cos(
        lon - sun_lon
    )
    return math.degrees(math.asin(max(-1.0, min(1.0, sine))))


def pixel_of(place: Point) -> tuple[int, int] | None:
    """The map pixel (x, y) showing `place`, or None if it is off the map."""
    lat, lon = place
    y = math.floor((NORTH - lat) / (NORTH - SOUTH) * MAP_ROWS)
    x = math.floor((lon + 180) % 360 / 360 * SIZE)
    return (x, y) if 0 <= y < MAP_ROWS else None


def commonest(kinds: list[str]) -> str:
    """The surface a pixel shows from its samples' kinds: sea, ice, tundra or land,
    whichever most samples are (land wins a tie with the sea), and for land how green
    its land samples are on average."""
    counts: dict[str, int] = {}
    for kind in kinds:
        group = kind if kind in ".it" else "land"
        counts[group] = counts.get(group, 0) + 1
    group = max(counts, key=lambda k: (counts[k], k != "."))
    if group != "land":
        return group
    grades = [int(kind) for kind in kinds if kind.isdigit()]
    return str(round(sum(grades) / len(grades)))


def _surface(lat: float, lon: float) -> str:
    row = min(int((90 - lat) / earth_map.STEP), len(earth_map.MAP) - 1)
    return earth_map.MAP[row][int((lon + 180) % 360 / earth_map.STEP)]


def _pixel_surfaces() -> list[list[tuple[str, Point]]]:
    """For each map pixel, its commonest surface and the place at its centre."""
    pixels = []
    for y in range(MAP_ROWS):
        row = []
        for x in range(SIZE):
            kinds = []
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    lat = NORTH - (y + (sy + 0.5) / SAMPLES) * (NORTH - SOUTH) / MAP_ROWS
                    lon = -180 + (x + (sx + 0.5) / SAMPLES) * 360 / SIZE
                    kinds.append(_surface(lat, lon))
            kind = commonest(kinds)
            centre = (
                NORTH - (y + 0.5) * (NORTH - SOUTH) / MAP_ROWS,
                -180 + (x + 0.5) * 360 / SIZE,
            )
            row.append((kind, centre))
        pixels.append(row)
    return pixels


PIXELS = _pixel_surfaces()


def lit(kind: str, altitude: float) -> RGB:
    """A surface's colour with the Sun `altitude` degrees up: its own by day, black sea
    and violet land by night, and in between the twilight, shading from gold where
    the Sun has just set through red to the violet of the night."""
    if altitude > TWILIGHT[1]:
        return DAY[kind]
    if altitude > TWILIGHT[0]:
        return render.ramp(*DUSK, (TWILIGHT[1] - altitude) / (TWILIGHT[1] - TWILIGHT[0]))
    return OFF if kind == "." else NIGHT_LAND


def draw(when: datetime, home: Point | None = None, blink: bool = True) -> curtain.Grid:
    """The map at `when` (timezone-aware), with the clock in `when`'s own timezone."""
    sun = sun_position(when)
    canvas = render.Canvas()
    for y, row in enumerate(PIXELS):
        for x, (kind, centre) in enumerate(row):
            canvas.set(x, y, lit(kind, sun_altitude(centre, sun)))
    sun_pixel = pixel_of(sun)
    if sun_pixel:
        canvas.set(*sun_pixel, SUN)
    clock = CLOCK
    if home is not None:
        clock = CLOCK_DAY if sun_altitude(home, sun) > 0 else CLOCK_NIGHT
        home_pixel = pixel_of(home)
        if home_pixel and blink:
            canvas.set(*home_pixel, WHITE)
    text = f"{when:%H:%M}"
    canvas.text((SIZE - render.SMALL.width(text)) // 2, MAP_ROWS + 1, text, clock)
    return canvas.grid()


def frames(clock: Callable[[], datetime], home: Point | None = None) -> Iterator[curtain.Grid]:
    """One frame per call of `clock`, the home pixel blinking every other frame."""
    blink = True
    while True:
        yield draw(clock(), home, blink)
        blink = not blink


def now() -> datetime:
    return datetime.now().astimezone()


def timelapse(start: datetime, step: timedelta) -> Callable[[], datetime]:
    """A clock that moves on by `step` each time it is read."""
    moment = [start - step]

    def read() -> datetime:
        moment[0] += step
        return moment[0]

    return read
