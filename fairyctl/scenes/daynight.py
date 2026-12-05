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

# The night side as seen from space (nightside and the Earth now): an indigo sea,
# land by how green it is, and the lights of the biggest cities.
CITY_LIGHTS = WHITE  # bright against the night, and unlike any land by day
NIGHT_SEA = hue(245)  # deep indigo, apart from the day's azure
NIGHT_SHADES = (270, 310)  # hues of land at night, from forest (violet) to desert (magenta)
# Some of the world's largest metropolitan areas, (latitude, longitude), rounded.
CITIES = (
    (35.7, 139.7), (34.7, 135.5), (37.6, 127.0), (39.9, 116.4), (31.2, 121.5),
    (23.1, 113.3), (29.6, 106.5), (22.3, 114.2), (25.0, 121.5), (14.6, 121.0),
    (13.8, 100.5), (10.8, 106.7), (1.3, 103.8), (-6.2, 106.8), (23.8, 90.4),
    (22.6, 88.4), (28.6, 77.2), (19.1, 72.9), (13.1, 80.3), (24.9, 67.0),
    (31.5, 74.3), (35.7, 51.4), (33.3, 44.4), (24.7, 46.7), (25.2, 55.3),
    (41.0, 29.0), (30.0, 31.2), (6.5, 3.4), (-4.3, 15.3), (-26.2, 28.0),
    (-1.3, 36.8), (9.0, 38.7), (55.8, 37.6), (52.5, 13.4), (48.9, 2.4),
    (51.5, -0.1), (40.4, -3.7), (41.9, 12.5), (40.7, -74.0), (41.9, -87.6), (43.7, -79.4),
    (34.1, -118.2), (37.8, -122.4), (29.8, -95.4), (33.7, -84.4), (25.8, -80.2),
    (19.4, -99.1), (4.7, -74.1), (-12.0, -77.0), (-23.5, -46.6), (-22.9, -43.2),
    (-34.6, -58.4), (-33.4, -70.7), (-33.9, 151.2), (-37.8, 145.0), (-36.8, 174.8),
)  # fmt: skip


def night_colour(kind: str) -> RGB:
    """A surface on the night side: indigo sea, land by how green it is, ice violet."""
    if kind == ".":
        return NIGHT_SEA
    green = int(kind) / 9 if kind.isdigit() else 1.0  # ice and tundra as forest
    return render.ramp(*NIGHT_SHADES, 1 - green)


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
