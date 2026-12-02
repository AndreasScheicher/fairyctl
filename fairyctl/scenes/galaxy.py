"""The Milky Way seen from above its north pole, as no one has ever seen it: we live
inside it, so its shape is pieced together from the distances to young stars and
gas clouds (masers measured by radio parallax, Reid et al. 2019, and Vallée's
summaries of the arms).

The model: four logarithmic spiral arms with a pitch of 13 degrees (Norma-Outer,
Scutum-Centaurus, Sagittarius-Carina and Perseus), the short Local arm the Sun is
in, a bar 10 kpc long at 27 degrees to the line from the Sun to the centre, and
the Sun 8.2 kpc out. Everything turns clockwise. The stars go round on a flat
rotation curve, all at 230 km/s, so the inner ones lap the outer ones; the arms
are waves of crowding the stars pass through, turning slower and keeping their
shape. Here the bar and arms turn together at one speed: estimates put the bar a
little faster.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import cache

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue

SIZE = curtain.CURTAIN_COLUMNS
SCALE = 1.55  # kpc per pixel: the disc of young stars reaches about 15 kpc
SAMPLES = 3  # per side of a pixel

SUN_RADIUS = 8.2  # kpc from the centre (GRAVITY, 2019)
SPEED = 230.0  # km/s, the same at every radius: the rotation curve is flat
PATTERN = 24.0  # km/s per kpc, how fast the arms and bar turn
PITCH = math.radians(13.0)
ARM_START, DISC_EDGE = 4.0, 15.5  # kpc: the arms run from the bar's ends to here
# Each arm's distance from the centre on the line from the centre through the Sun
# (kpc), and its half-width (kpc). Sagittarius-Carina passes 1.2 kpc inside the
# Sun, Perseus 1.9 kpc outside. Scutum-Centaurus and Perseus, which start at the
# ends of the bar, are the two major arms, crowded with old stars as well as young.
MAJOR, MINOR, LOCAL = "major", "minor", "local"
ARMS = (
    (3.39, 0.45, MINOR),  # Norma, which becomes the Outer arm a turn further out
    (4.87, 0.7, MAJOR),  # Scutum-Centaurus
    (7.0, 0.45, MINOR),  # Sagittarius-Carina
    (10.06, 0.7, MAJOR),  # Perseus
)
LOCAL_ARM = (8.4, math.radians(11.0), math.radians(25.0))  # kpc at the Sun, pitch, reach
LOCAL_WIDTH = 0.4
# The bar: half its length and its width (kpc), and how far its near end lies to
# the left of the line from the Sun to the centre.
BAR_LENGTH, BAR_WIDTH, BAR_ANGLE = 5.0, 2.4, math.radians(27.0)
BULGE, CENTRE = 2.2, 1.4  # kpc

MYR_PER_STEP = 0.4  # at 10 fps the Sun goes round in a minute (225 Myr)
KM_S_IN_KPC_PER_MYR = 1.0227e-3  # 1 km/s carries you this many kpc in a million years
NEBULA_CHANCE = 0.05  # that a pixel of an arm glows pink at any moment: star birth
NEBULA_STEPS = 8  # steps a glow lasts
SUN_BLINK = 5  # steps on, then off

CENTRE_COLOUR = WHITE  # Sagittarius A*, amid the crowded old stars
BULGE_COLOUR = hue(35)  # old yellow and orange stars
ARM_COLOURS = {MAJOR: hue(200), MINOR: hue(235), LOCAL: hue(235)}  # young blue stars
NEBULA = hue(320)  # hydrogen glowing round newborn stars
SUN_COLOUR = hue(60)


def _angle_at(radius: float, step: float) -> float:
    """How far (radians, clockwise) a star at `radius` kpc has gone round after `step`."""
    return SPEED / radius * KM_S_IN_KPC_PER_MYR * MYR_PER_STEP * step


def _pattern_angle(step: float) -> float:
    return PATTERN * KM_S_IN_KPC_PER_MYR * MYR_PER_STEP * step


def _wrap(angle: float) -> float:
    return (angle + math.pi) % math.tau - math.pi


def arm(radius: float, angle: float) -> str | None:
    """The kind of arm (MAJOR, MINOR or LOCAL) the point at `radius` kpc and `angle`
    (radians anticlockwise from the Sun's direction, in the arms' own turning frame)
    is in, or None between the arms."""
    if not ARM_START <= radius <= DISC_EDGE:
        return None
    for at_sun, width, kind in ARMS:
        # A log spiral, trailing: further out, it lies further anticlockwise.
        middle = math.log(radius / at_sun) / math.tan(PITCH)
        if abs(_wrap(angle - middle)) * radius * math.sin(PITCH) < width:
            return kind
    at_sun, pitch, reach = LOCAL_ARM
    middle = math.log(radius / at_sun) / math.tan(pitch)
    if abs(angle) < reach and abs(_wrap(angle - middle)) * radius * math.sin(pitch) < LOCAL_WIDTH:
        return LOCAL
    return None


def in_bar(radius: float, angle: float) -> bool:
    """Whether the point at `radius` kpc and `angle` (as for `arm`) is in the bar."""
    along = radius * math.cos(angle + BAR_ANGLE)
    across = radius * math.sin(angle + BAR_ANGLE)
    return (along / BAR_LENGTH) ** 2 + (across / (BAR_WIDTH / 2)) ** 2 <= 1


@cache
def _points() -> tuple[tuple[tuple[float, float], ...], ...]:
    """Each pixel's sample points, row by row, as (radius kpc, angle anticlockwise
    from straight down), so turning the picture only adds to the angle."""
    pixels = []
    for py in range(SIZE):
        for px in range(SIZE):
            points = []
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = (px + (sx + 0.5) / SAMPLES - SIZE / 2) * SCALE
                    y = (SIZE / 2 - py - (sy + 0.5) / SAMPLES) * SCALE
                    points.append((math.hypot(x, y), math.atan2(x, -y)))
            pixels.append(tuple(points))
    return tuple(pixels)


def kinds(turn: float) -> list[str]:
    """Each pixel's part of the galaxy, row by row, with the arms and bar turned
    `turn` radians clockwise: "c" the centre, "b" bulge and bar, an arm's kind,
    "." between the arms."""
    result = []
    for points in _points():
        votes: dict[str, int] = {}
        for radius, angle in points:
            kind = _kind(radius, angle + turn)
            votes[kind] = votes.get(kind, 0) + 1
        result.append(max(votes, key=lambda k: (votes[k], k)))
    return result


def _kind(radius: float, angle: float) -> str:
    """The part of the galaxy `radius` kpc from the centre, `angle` radians
    anticlockwise from the Sun's direction (straight down), in the arms' frame."""
    if radius < CENTRE:
        return "c"
    if radius < BULGE or in_bar(radius, angle):
        return "b"
    return arm(radius, angle) or "."


def _pixel(x: float, y: float) -> tuple[int, int]:
    """The pixel showing the point (x, y) kpc, y up."""
    return math.floor(SIZE / 2 + x / SCALE), math.floor(SIZE / 2 - y / SCALE)


def _rotated(angle: float, x: float, y: float) -> tuple[float, float]:
    """The point (x, y) turned clockwise by `angle` radians."""
    c, s = math.cos(angle), math.sin(angle)
    return x * c + y * s, y * c - x * s


def milky_way(rng: random.Random) -> Callable[[float], curtain.Grid]:
    """The galaxy's timeline: its picture at any step."""
    seed = rng.randrange(1 << 30)

    def at(step: float) -> curtain.Grid:
        parts = kinds(_pattern_angle(step))
        grid = [
            [_colour(parts[py * SIZE + px], px, py, step, seed) for px in range(SIZE)]
            for py in range(SIZE)
        ]
        sx, sy = _pixel(*_rotated(_angle_at(SUN_RADIUS, step), 0, -SUN_RADIUS))
        if int(step) // SUN_BLINK % 2 == 0:  # the Sun blinks, so you can find it
            grid[sy][sx] = SUN_COLOUR
        return grid

    return at


def _colour(kind: str, px: int, py: int, step: float, seed: int) -> RGB:
    if kind == "c":
        return CENTRE_COLOUR
    if kind == "b":
        return BULGE_COLOUR
    if kind in ARM_COLOURS:
        moment = int(step) // NEBULA_STEPS
        glowing = random.Random(hash((seed, px, py, moment))).random() < NEBULA_CHANCE
        return NEBULA if glowing else ARM_COLOURS[kind]
    return OFF
