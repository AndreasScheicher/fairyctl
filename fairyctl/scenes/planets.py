"""The other planets turning, as seen from the Sun, like the Earth scene: each a
globe drawn from a real map (see planet_maps.py), at any moment of one turn (see
live.smooth).

Every planet gets the same treatment: an orthographic view of a sphere (squashed
by its real flattening), its north pole leaning towards us or to the side by its
real tilt, and for Saturn and Uranus the rings in the equator's plane, in front of
the globe or hidden behind it. The colours are chosen per planet: the curtain
shows only full hues and white, so each kind of ground or cloud gets a hue near
its real colour, far enough from its neighbours to show the bands and spots.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cache

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import ambient, planet_maps

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
SAMPLES = 4  # per side of a pixel, so the edges of bands and spots move smoothly
STAR_CHANCE = 7  # in 1000, that a pixel of sky shows a star at any moment
TWINKLES = 12  # times per loop... per eighth of a turn, that the stars change


@dataclass(frozen=True)
class Ring:
    inner: float  # in planet radii
    outer: float
    colour: RGB


@dataclass(frozen=True)
class Planet:
    name: str
    colours: dict[str, RGB]  # the map's kinds of ground or cloud
    radius: float = SIZE / 2 - 0.5  # pixels, at the equator
    tilt: float = 0.0  # degrees the north pole leans towards us
    roll: float = 0.0  # degrees the north pole leans to the left on the screen
    flattening: float = 0.0  # how much shorter the pole-to-pole axis is
    backwards: bool = False  # spins east to west (Venus)
    rings: tuple[Ring, ...] = field(default=())


# Each colour is close to the planet's own, with neighbours told apart by hue.
MERCURY = Planet(
    "mercury",
    # Grey in truth: shown as dark old ground, cratered plains and the bright rays
    # of young craters.
    {"d": hue(28), "m": hue(45), "b": WHITE},
)
VENUS = Planet(
    "venus",
    {"d": hue(32), "l": hue(50)},  # the sulphuric acid clouds and their darker swirls
    backwards=True,  # it turns the other way from all the planets but Uranus
)
MARS = Planet(
    "mars",
    {"r": hue(20), "d": hue(352), "i": WHITE},  # red dust, dark rock, polar ice
    tilt=25.0,  # its axis is tipped like the Earth's: here in northern summer
)
JUPITER = Planet(
    "jupiter",
    # Pale zones, orange and brown belts, the polar haze and the Great Red Spot.
    {"z": WHITE, "o": hue(32), "b": hue(15), "p": hue(40), "s": hue(0)},
    tilt=3.0,
    flattening=0.065,
)
SATURN = Planet(
    "saturn",
    {"a": hue(30), "b": hue(38), "c": hue(46), "d": hue(54)},  # bands, dark to light
    radius=4.2,
    tilt=26.7,  # its rings as open as they get, at a solstice; edge on at an equinox
    flattening=0.098,
    rings=(  # the C ring is too faint to show
        Ring(1.53, 1.95, WHITE),  # B, the brightest, ice
        Ring(2.03, 2.27, hue(40)),  # A, outside the Cassini division
    ),
)
URANUS = Planet(
    "uranus",
    {"l": hue(178), "d": hue(190)},  # the paler polar collar
    radius=4.5,
    tilt=60.0,  # on its side, and near its solstice: the north pole faces the Sun
    roll=80.0,
    rings=(Ring(1.9, 2.15, hue(210)),),  # the epsilon ring, drawn wider than it is
)
NEPTUNE = Planet(
    "neptune",
    {"d": hue(240), "m": hue(228), "l": hue(215), "c": WHITE},  # and white clouds
    tilt=-20.0,  # its south pole turned towards us, as Voyager 2 saw it
    flattening=0.017,
)
PLANETS = {p.name: p for p in (MERCURY, VENUS, MARS, JUPITER, SATURN, URANUS, NEPTUNE)}


# A pixel's sample points: on the globe (latitude, longitude east of the middle),
# on a ring (its colour), or in space (None).
Sample = tuple[float, float] | RGB | None


@cache
def _samples(name: str) -> tuple[tuple[Sample, ...], ...]:
    """For each pixel, row by row, what each of its sample points shows. Seen from
    far away along z, with y up on the screen: the roll turns the screen, then the
    tilt leans the north pole towards us."""
    planet = PLANETS[name]
    tilt, roll = math.radians(planet.tilt), math.radians(planet.roll)
    squash = 1 - planet.flattening
    pixels = []
    for py in range(SIZE):
        for px in range(SIZE):
            samples: list[Sample] = []
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = (px + (sx + 0.5) / SAMPLES - SIZE / 2) / planet.radius
                    y = (SIZE / 2 - py - (sy + 0.5) / SAMPLES) / planet.radius
                    # Undo the roll, so the north pole points up the screen.
                    u = x * math.cos(roll) + y * math.sin(roll)
                    v = y * math.cos(roll) - x * math.sin(roll)
                    samples.append(_sample(planet, u, v / squash, tilt))
            pixels.append(tuple(samples))
    return tuple(pixels)


def _sample(planet: Planet, u: float, v: float, tilt: float) -> Sample:
    """What the line of sight through (u, v) meets first, in planet radii."""
    globe = math.sqrt(1 - u * u - v * v) if u * u + v * v < 1 else None  # its z
    for ring in planet.rings:
        if math.sin(tilt) == 0:
            break
        z = -v * math.cos(tilt) / math.sin(tilt)  # where the sight line crosses the plane
        front = z * math.cos(tilt) - v * math.sin(tilt)
        if ring.inner <= math.hypot(u, front) <= ring.outer and (globe is None or z > globe):
            return ring.colour
    if globe is None:
        return None
    north = v * math.cos(tilt) + globe * math.sin(tilt)
    front = globe * math.cos(tilt) - v * math.sin(tilt)
    return math.degrees(math.asin(north)), math.degrees(math.atan2(u, front))


def _ground(planet: Planet, lat: float, lon: float) -> RGB:
    rows = planet_maps.MAPS[planet.name]
    row = min(int((90 - lat) / planet_maps.STEP), len(rows) - 1)
    column = int((lon + 180) % 360 / planet_maps.STEP)
    return planet.colours[rows[row][column]]


def _star(pixel: int, t: float) -> bool:
    moment = int(t * TWINKLES)
    return hash((pixel, moment)) % 1000 < STAR_CHANCE


def globe(planet: Planet, t: float) -> curtain.Grid:
    """The planet at moment t of one turn, with stars in the sky around it."""
    t %= LOOP
    turn = t / LOOP * 360
    centre = turn if planet.backwards else -turn  # the longitude facing us
    frame: list[RGB] = []
    for i, samples in enumerate(_samples(planet.name)):
        counts: dict[RGB, int] = {}
        for s in samples:
            if s is None:
                continue
            colour = _ground(planet, s[0], centre + s[1]) if len(s) == 2 else s
            counts[colour] = counts.get(colour, 0) + 1  # type: ignore[index]
        if sum(counts.values()) * 2 < len(samples):  # mostly space
            frame.append(WHITE if _star(i, t) else OFF)
        else:
            frame.append(max(counts, key=lambda c: counts[c]))
    return [frame[y * SIZE : (y + 1) * SIZE] for y in range(SIZE)]


def mercury(t: float) -> curtain.Grid:
    """Mercury, cratered all over, the young craters' rays bright."""
    return globe(MERCURY, t)


def venus(t: float) -> curtain.Grid:
    """Venus's clouds of sulphuric acid, turning east to west."""
    return globe(VENUS, t)


def mars(t: float) -> curtain.Grid:
    """Mars: red dust, dark rock and the north polar cap."""
    return globe(MARS, t)


def jupiter(t: float) -> curtain.Grid:
    """Jupiter's belts and zones, and the Great Red Spot."""
    return globe(JUPITER, t)


def saturn(t: float) -> curtain.Grid:
    """Saturn and its rings, the Cassini division between them."""
    return globe(SATURN, t)


def uranus(t: float) -> curtain.Grid:
    """Uranus lying on its side, pole towards the Sun, in its ring."""
    return globe(URANUS, t)


def neptune(t: float) -> curtain.Grid:
    """Neptune's deep blue, its south pole towards us."""
    return globe(NEPTUNE, t)
