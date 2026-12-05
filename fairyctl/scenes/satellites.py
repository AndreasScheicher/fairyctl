"""Satellites round the Earth: Starlink's shells, the space stations and the GPS
constellation, where they really are, sped up 300 times.

Orbits come from CelesTrak's current elements (from US Space Force tracking).
Between fetches each satellite follows its ellipse, with the slow turning of its
orbit that the Earth's bulge causes (J2), which is good to a few tens of km over a
day or two, far finer than a pixel. Near, the globe fills the curtain and the
Starlink shells, 550 km up, wrap it in dots; far, it shrinks so that GPS, 20,200
km up, fits round it.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RED, WHITE, hue
from fairyctl.scenes import daynight, earthview
from fairyctl.scenes.knobs import Knob, Settings, toggle
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Point = daynight.Point

GROUPS = ("stations", "starlink", "gps-ops")
SATELLITES_URL = "https://celestrak.org/NORAD/elements/gp.php"
SATELLITES_REFRESH = 12 * 3600  # seconds; CelesTrak asks for no more than every two hours
FPS = 10
SPEED = 30.0  # seconds of orbit a frame: 300 times faster than life at 10 fps
ISS = "ISS (ZARYA)"
STATIONS = (ISS, "CSS (TIANHE)")  # the crewed stations, by their names
PATH = 92 * 60  # seconds of a station's path ahead to draw: an orbit
PATH_STEP = 20.0  # seconds between the points drawn along it
NEAR = (10.0, 10.0, 8.4)  # the globe filling the curtain, the shells just round it
FAR = (10.0, 10.0, 2.2)  # small enough for GPS's orbits round it
# Satellites shine only in sunlight: lit ones white (GPS yellow, to tell them apart
# when far), and in the Earth's shadow a dim indigo, so they wink out at night.
STARLINK, GPS, SHADOWED = WHITE, hue(55), hue(250)

MU = 398_600.4418  # km³/s², the Earth's gravity
EARTH_RADIUS = 6378.137  # km at the equator
J2 = 1.08263e-3  # how much the Earth bulges at the equator, in its gravity

KNOBS = (
    toggle("far", "Far", "Zoom out to see the GPS satellites, 20,200 km up."),
    Knob(
        "count",
        "Starlinks",
        0,
        2000,
        50,
        hint="How many of Starlink's thousands to show: too many fill the sky.",
    ),
    *earthview.VIEW_KNOBS,
)
COUNT = 80  # more change so many pixels a frame that streams stutter


@dataclass(frozen=True)
class Orbit:
    """A satellite's mean orbital elements at its epoch (seconds since 1970); angles
    in radians, the mean motion in radians a second, the size in Earth radii."""

    name: str
    group: str
    epoch: float
    motion: float
    eccentricity: float
    inclination: float
    node: float  # right ascension of the ascending node
    perigee: float  # argument of perigee
    anomaly: float  # mean anomaly
    size: float  # semi-major axis
    node_rate: float  # radians a second, from J2
    perigee_rate: float


def orbit(element: dict, group: str) -> Orbit:
    """An Orbit from one CelesTrak element set (their JSON, the OMM fields)."""
    motion = float(element["MEAN_MOTION"]) * 2 * math.pi / 86400
    eccentricity = float(element["ECCENTRICITY"])
    inclination = math.radians(float(element["INCLINATION"]))
    size_km = (MU / motion**2) ** (1 / 3)
    p = size_km * (1 - eccentricity**2) / EARTH_RADIUS
    factor = J2 * motion / p**2
    epoch = datetime.fromisoformat(element["EPOCH"]).replace(tzinfo=UTC).timestamp()
    return Orbit(
        name=str(element["OBJECT_NAME"]),
        group=group,
        epoch=epoch,
        motion=motion,
        eccentricity=eccentricity,
        inclination=inclination,
        node=math.radians(float(element["RA_OF_ASC_NODE"])),
        perigee=math.radians(float(element["ARG_OF_PERICENTER"])),
        anomaly=math.radians(float(element["MEAN_ANOMALY"])),
        size=size_km / EARTH_RADIUS,
        node_rate=-1.5 * factor * math.cos(inclination),
        perigee_rate=0.75 * factor * (5 * math.cos(inclination) ** 2 - 1),
    )


def satellites_query(group: str) -> dict[str, str]:
    return {"GROUP": group, "FORMAT": "json"}


def parse_orbits(data: Any, group: str) -> tuple[Orbit, ...]:
    try:
        return tuple(orbit(element, group) for element in data)
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected orbit data for {group}: {exc!r}") from None


def position(o: Orbit, when: float) -> earthview.Vector:
    """Where a satellite is at `when` (seconds since 1970), Earth-fixed, in Earth radii."""
    dt = when - o.epoch
    mean = o.anomaly + o.motion * dt
    e = o.eccentricity
    eccentric = mean
    for _ in range(5):  # Kepler's equation, by Newton's method
        eccentric -= (eccentric - e * math.sin(eccentric) - mean) / (1 - e * math.cos(eccentric))
    px = o.size * (math.cos(eccentric) - e)
    py = o.size * math.sqrt(1 - e * e) * math.sin(eccentric)
    node, perigee, tilt = o.node + o.node_rate * dt, o.perigee + o.perigee_rate * dt, o.inclination
    cn, sn, cp, sp, ci, si = (
        math.cos(node),
        math.sin(node),
        math.cos(perigee),
        math.sin(perigee),
        math.cos(tilt),
        math.sin(tilt),
    )
    x = px * (cn * cp - sn * sp * ci) - py * (cn * sp + sn * cp * ci)
    y = px * (sn * cp + cn * sp * ci) + py * (cn * cp * ci - sn * sp)
    z = px * sp * si + py * cp * si
    turn = math.radians(sidereal(when))  # the Earth's turn under the stars
    return x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn), z


def draw(
    grid: curtain.Grid,
    view: earthview.View,
    orbits: tuple[Orbit, ...],
    when: float,
    sun: Point,
    frame: int,
    count: int = COUNT,
    far: bool = False,
) -> None:
    """The satellites at `when` over a view: `count` of the Starlinks, GPS if `far`,
    the crewed stations blinking (by `frame`), lit or in the Earth's shadow."""
    starlinks = [o for o in orbits if o.group == "starlink"]
    step = max(len(starlinks) / count, 1.0) if count else 0
    shown = [starlinks[int(i * step)] for i in range(min(count, len(starlinks)))]
    if far:
        shown += [o for o in orbits if o.group == "gps-ops"]
    shown += [o for o in orbits if o.name in STATIONS]
    towards_sun = earthview.vector(*sun)
    for o in shown:
        point = position(o, when)
        spot = view.above(point)
        if not spot:
            continue
        if o.name in STATIONS:
            colour = WHITE if frame % 4 < 2 else RED
        elif in_shadow(point, towards_sun):
            colour = SHADOWED
        else:
            colour = GPS if o.group == "gps-ops" else STARLINK
        grid[spot[1]][spot[0]] = colour


def station(orbits: tuple[Orbit, ...], name: str = ISS) -> Orbit | None:
    """A satellite's orbit by its name, or None if it isn't among them."""
    return next((o for o in orbits if o.name == name), None)


def path(o: Orbit, when: float, ahead: float = PATH, step: float = PATH_STEP) -> list:
    """Where a satellite will be from `when` on (Earth-fixed points, in Earth radii),
    `ahead` seconds of it: as the Earth turns beneath, its ground track."""
    return [position(o, when + i * step) for i in range(int(ahead / step) + 1)]


def in_shadow(point: earthview.Vector, towards_sun: earthview.Vector) -> bool:
    """Whether a point (in Earth radii) is in the Earth's shadow: behind it as seen
    from the Sun, within its radius of the line through the Sun and the centre."""
    along = sum(a * b for a, b in zip(point, towards_sun, strict=True))
    if along >= 0:
        return False
    off = sum((a - along * b) ** 2 for a, b in zip(point, towards_sun, strict=True))
    return off < 1


def sidereal(when: float) -> float:
    """Greenwich sidereal time in degrees: how far the Earth has turned."""
    days = (when - daynight.J2000.timestamp()) / 86400
    return (280.46061837 + 360.98564736629 * days) % 360


def satellites(
    home: Point | None,
    now: Callable[[], datetime],
    feed: Callable[[], tuple[Orbit, ...] | None],
    rng: random.Random,
    knobs: Settings,
) -> Frames:
    """The Earth lit by the Sun, sunlit Starlinks white and GPS yellow (far), those
    in the Earth's shadow dim indigo, and the crewed stations blinking red and
    white, all moving 300 times faster than life."""
    near = earthview.Turning(home[1] if home else 0.0, NEAR)
    far = earthview.Turning(home[1] if home else 0.0, FAR)
    start = now().timestamp()
    for frame in range(10**12):
        when = start + frame * SPEED
        is_far = knobs.on("far", False)
        count = int(knobs("count", COUNT))
        view = (far if is_far else near).view(knobs)
        sun = daynight.sun_position(datetime.fromtimestamp(when, UTC))
        grid = [[OFF] * SIZE for _ in range(SIZE)]
        for spot in view.spots:
            grid[spot.y][spot.x] = earthview.lit(spot, sun)
        draw(grid, view, feed() or (), when, sun, frame, count, is_far)
        yield grid
