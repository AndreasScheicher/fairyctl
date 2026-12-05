"""Where each pixel looks at the Earth: the flat world map (daynight's) or a globe,
turned to any longitude and tilted towards the viewer, so the same overlays (the
weather, earthquakes, satellites) can go on either.

A scene with a view takes the knobs in VIEW_KNOBS: a flat-map toggle, the
longitude facing the viewer (on auto the globe keeps spinning, whatever the scene's
own clock does) and the tilt.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache, lru_cache
from typing import NamedTuple

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import daynight, earth_map
from fairyctl.scenes.knobs import Knob, Settings, toggle

SIZE = curtain.CURTAIN_COLUMNS
MAP_ROWS = daynight.MAP_ROWS
SPIN = 1.0  # degrees a frame the globe turns on auto: once round in 36 s at 10 fps
TILT = 20.0  # degrees the north pole leans towards the viewer on auto
SAMPLES = 2  # per side of a pixel, to find its commonest surface

# Where the globe sits: under the map's rows when a scene has a clock below, or
# filling the curtain.
SMALL = (10.0, 7.0, 7.0)  # centre x, centre y, radius in pixels
LARGE = (10.0, 10.0, 9.7)  # touching the top and bottom rows

VIEW_KNOBS = (
    toggle("flat", "Flat map", "The whole world at once, instead of the globe."),
    Knob(
        "turn",
        "Turn",
        -180,
        180,
        5,
        unit="°",
        hint="The longitude facing you: 0 is Greenwich, 120 East Asia.",
        auto="spins",
    ),
    Knob("tilt", "Tilt", -60, 60, 5, unit="°", hint="Positive shows more of the north."),
)

Point = tuple[float, float]  # (latitude, longitude) in degrees
Vector = tuple[float, float, float]  # Earth-fixed, in Earth radii: x to 0°E, z to the north


class Spot(NamedTuple):
    """A pixel showing the Earth: where, the place at its centre, and its surface
    (the map's: "." sea, "i" ice, "t" tundra, "0" to "9" land from desert to forest)."""

    x: int
    y: int
    lat: float
    lon: float
    kind: str


def surface(lat: float, lon: float) -> str:
    row = min(int((90 - lat) / earth_map.STEP), len(earth_map.MAP) - 1)
    return earth_map.MAP[row][int((lon + 180) % 360 / earth_map.STEP)]


def vector(lat: float, lon: float, radius: float = 1.0) -> Vector:
    la, lo = math.radians(lat), math.radians(lon)
    return (
        radius * math.cos(la) * math.cos(lo),
        radius * math.cos(la) * math.sin(lo),
        radius * math.sin(la),
    )


class View:
    """The pixels showing the Earth (`spots`), and `pixel` for any place on it or
    any point above it."""

    flat = False
    spots: tuple[Spot, ...]

    def pixel(self, lat: float, lon: float) -> tuple[int, int] | None:
        """The pixel showing a place on the ground, or None if it can't be seen."""
        return self.above(vector(lat, lon))

    def above(self, point: Vector) -> tuple[int, int] | None:
        """The pixel showing a point (in Earth radii from the centre), or None if
        the Earth hides it or it is out of the picture."""
        raise NotImplementedError


class Flat(View):
    flat = True

    def __init__(self) -> None:
        self.spots = tuple(
            Spot(x, y, centre[0], centre[1], kind)
            for y, row in enumerate(daynight.PIXELS)
            for x, (kind, centre) in enumerate(row)
        )

    def above(self, point: Vector) -> tuple[int, int] | None:
        x, y, z = point
        lat = math.degrees(math.atan2(z, math.hypot(x, y)))
        return daynight.pixel_of((lat, math.degrees(math.atan2(y, x))))


class Globe(View):
    """The Earth as seen from far away (an orthographic projection), the longitude
    `turn` facing the viewer and the north pole tipped `tilt` degrees towards them."""

    def __init__(self, turn: float, tilt: float, place: tuple[float, float, float]) -> None:
        self.cx, self.cy, self.radius = place
        lo, la = math.radians(turn), math.radians(tilt)
        # The viewer's axes in Earth-fixed coordinates: right, up and towards them.
        self.right = (-math.sin(lo), math.cos(lo), 0.0)
        self.up = (-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la))
        self.out = (math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la))
        self.spots = tuple(self._spots())

    def _spots(self):
        (rx, ry, rz), (px, py, pz), (ox, oy, oz) = self.right, self.up, self.out
        for x, y, points in _disc(self.cx, self.cy, self.radius):
            places = []
            for u, v, w in points:  # the centre first, then the samples on the disc
                gx, gy, gz = (
                    u * rx + v * px + w * ox,
                    u * ry + v * py + w * oy,
                    u * rz + v * pz + w * oz,
                )
                places.append((math.degrees(math.asin(max(-1.0, min(1.0, gz)))),
                               math.degrees(math.atan2(gy, gx))))  # fmt: skip
            kind = daynight.commonest([surface(lat, lon) for lat, lon in places[1:]])
            yield Spot(x, y, places[0][0], places[0][1], kind)

    def above(self, point: Vector) -> tuple[int, int] | None:
        u = sum(a * b for a, b in zip(point, self.right, strict=True))
        v = sum(a * b for a, b in zip(point, self.up, strict=True))
        w = sum(a * b for a, b in zip(point, self.out, strict=True))
        if w < 0 and u * u + v * v < 1:
            return None  # behind the Earth
        x, y = math.floor(self.cx + u * self.radius), math.floor(self.cy - v * self.radius)
        return (x, y) if 0 <= x < SIZE and 0 <= y < SIZE else None


@cache
def _disc(cx: float, cy: float, radius: float) -> tuple:
    """For each pixel on the disc: (x, y, view-space points), its centre first and
    then its samples, each (right, up, towards the viewer) on the unit sphere."""
    pixels = []
    for y in range(SIZE):
        for x in range(SIZE):
            points = []
            for fx, fy in [(0.5, 0.5)] + [
                ((sx + 0.5) / SAMPLES, (sy + 0.5) / SAMPLES)
                for sy in range(SAMPLES)
                for sx in range(SAMPLES)
            ]:
                u, v = (x + fx - cx) / radius, (cy - y - fy) / radius
                if u * u + v * v <= 1:
                    points.append((u, v, math.sqrt(1 - u * u - v * v)))
                elif not points:
                    break  # the centre is off the disc: so is the pixel
            if len(points) > 1:
                pixels.append((x, y, tuple(points)))
    return tuple(pixels)


@lru_cache(maxsize=512)
def globe(turn: float, tilt: float, place: tuple[float, float, float]) -> Globe:
    """A globe view, kept for when the same one comes round again."""
    return Globe(turn, tilt, place)


def place_of(point: Vector) -> Point:
    """The place under a point: its latitude and longitude."""
    x, y, z = point
    return math.degrees(math.asin(max(-1.0, min(1.0, z)))), math.degrees(math.atan2(y, x))


@cache
def flat() -> Flat:
    return Flat()


class Turning:
    """The view a scene shows each frame, from its knobs: the flat map, or the globe
    spinning on its own (from `start`) unless the viewer has turned it."""

    def __init__(self, start: float = 0.0, place: tuple[float, float, float] = SMALL) -> None:
        self.turn = start
        self.place = place

    def view(self, knobs: Settings) -> View:
        is_flat = knobs.on("flat", False)
        turn = knobs("turn", round((self.turn + 180) % 360 - 180, 1))
        tilt = knobs("tilt", TILT)
        if "turn" in knobs.chosen:
            self.turn = turn  # auto spins on from wherever the viewer left it
        else:
            self.turn -= SPIN  # the ground turns east, so the longitude facing us falls
        return flat() if is_flat else globe(round(turn % 360, 1), tilt, self.place)


def sample(field: tuple[float, ...], lat: float, lon: float) -> float:
    """A value from a field on the map's pixels (row by row), between the pixel
    centres around a place: east and west wrap round, the poles take the nearest row."""
    fx = (lon + 180) % 360 / 360 * SIZE - 0.5
    fy = (daynight.NORTH - lat) / (daynight.NORTH - daynight.SOUTH) * MAP_ROWS - 0.5
    fy = min(max(fy, 0.0), MAP_ROWS - 1.0)
    x0, y0 = math.floor(fx), min(math.floor(fy), MAP_ROWS - 2)
    sx, sy = fx - x0, fy - y0
    total = 0.0
    for dy, wy in ((0, 1 - sy), (1, sy)):
        for dx, wx in ((0, 1 - sx), (1, sx)):
            if wx * wy:
                total += field[(y0 + dy) * SIZE + (x0 + dx) % SIZE] * wx * wy
    return total


def lit(spot: Spot, sun: Point) -> RGB:
    """A spot's colour lit by the Sun overhead at `sun`, as on the day-night map."""
    return daynight.lit(spot.kind, daynight.sun_altitude((spot.lat, spot.lon), sun))


# Particles riding a flow (winds, currents) ---------------------------------------------

Flow = tuple[tuple[float, float], ...]  # (east, north) m/s per map pixel, row by row
METRES_PER_DEGREE = 111_320.0
LIFE = (25, 60)  # frames a particle lives before it starts again elsewhere


@dataclass
class Particle:
    lat: float
    lon: float
    life: int


class Drift:
    """Particles carried along by a flow, `seconds` of it each frame, starting again
    somewhere new when they grow old or leave the places `allowed` (all by default)."""

    def __init__(
        self,
        count: int,
        seconds: float,
        rng: random.Random,
        allowed: Callable[[float, float], bool] = lambda lat, lon: True,
    ) -> None:
        self.count, self.seconds, self.rng, self.allowed = count, seconds, rng, allowed
        self.particles: list[Particle] = []

    def _spawn(self) -> Particle:
        for _ in range(100):
            lat = self.rng.uniform(daynight.SOUTH, daynight.NORTH)
            lon = self.rng.uniform(-180, 180)
            if self.allowed(lat, lon):
                break
        return Particle(lat, lon, self.rng.randint(*LIFE))

    def step(self, flow: Flow) -> None:
        east_field = tuple(e for e, _ in flow)
        north_field = tuple(n for _, n in flow)
        while len(self.particles) < self.count:
            self.particles.append(self._spawn())
        for i, p in enumerate(self.particles):
            east, north = sample(east_field, p.lat, p.lon), sample(north_field, p.lat, p.lon)
            p.lat += north * self.seconds / METRES_PER_DEGREE
            shrink = max(math.cos(math.radians(p.lat)), 0.2)
            p.lon = (p.lon + east * self.seconds / (METRES_PER_DEGREE * shrink) + 180) % 360 - 180
            p.life -= 1
            inside = daynight.SOUTH < p.lat < daynight.NORTH and self.allowed(p.lat, p.lon)
            if p.life <= 0 or not inside:
                self.particles[i] = self._spawn()

    def draw(self, grid: curtain.Grid, view: View, colour: RGB) -> None:
        for p in self.particles:
            spot = view.pixel(p.lat, p.lon)
            if spot:
                grid[spot[1]][spot[0]] = colour


# Events on a plain Earth (earthquakes, explosions, warming, wars) -------------------

DARK_LAND = hue(265)  # land in the dark: purple, and the sea black
PLAIN_LAND, PLAIN_SEA = hue(120), hue(225)  # green land, blue sea: events in other hues


def dark(view: View, land: RGB = DARK_LAND) -> curtain.Grid:
    """The Earth in the dark: land one colour, the sea and space black."""
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for spot in view.spots:
        if spot.kind != ".":
            grid[spot.y][spot.x] = land
    return grid


def plain(view: View, land: RGB = PLAIN_LAND, sea: RGB = PLAIN_SEA) -> curtain.Grid:
    """The Earth plain: all land one colour, all sea another, space black."""
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for spot in view.spots:
        grid[spot.y][spot.x] = sea if spot.kind == "." else land
    return grid


def ring(grid: curtain.Grid, view: View, cx: int, cy: int, radius: int, colour: RGB) -> None:
    """A round ring about a pixel (the pixels whose centres lie within 0.4 of a pixel
    of the circle), within the Earth's rows (round the back on the map)."""
    for dy in range(-radius - 1, radius + 2):
        for dx in range(-radius - 1, radius + 2):
            x, y = cx + dx, cy + dy
            if view.flat:
                x %= SIZE
            on = abs(math.hypot(dx, dy) - radius) < 0.4  # radius 1: a plus, not a square
            if on and 0 <= y < MAP_ROWS and 0 <= x < SIZE:
                grid[y][x] = colour


def caption(grid: curtain.Grid, text: str, colour: RGB = WHITE) -> None:
    """Text centred in the rows below the map (a date, a year)."""
    canvas = render.Canvas()
    canvas.text((SIZE - render.SMALL.width(text)) // 2, MAP_ROWS + 1, text, colour)
    for y in range(MAP_ROWS + 1, SIZE):
        grid[y] = canvas.grid()[y]


def bar(grid: curtain.Grid, share: float, colour: RGB) -> None:
    """The row under the map lit from the left, `share` (0 to 1) of the way."""
    for x in range(min(int(share * SIZE), SIZE)):
        grid[MAP_ROWS][x] = colour
