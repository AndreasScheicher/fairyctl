"""Mechanisms that turn one motion into another, each drawn at any moment of its
loop (see live.smooth): planetary gears, a clock's escapement, a Geneva drive,
Peaucellier's straight-line linkage, Jansen's walking leg and an AC generator.

The positions come from the real geometry: gear ratios from tooth counts, linkage
joints found where two circles meet, the Geneva wheel turned by the pin in its slot.
"""

from __future__ import annotations

import math

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import ambient

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
CENTRE = (SIZE - 1) / 2
BRASS = hue(45)
STEEL = hue(195)

Point = tuple[float, float]


def _share(t: float) -> float:
    """How far through its loop moment t is, from 0 to 1."""
    return t % LOOP / LOOP


def _polar(centre: Point, radius: float, degrees: float) -> Point:
    """The point `radius` from `centre` at `degrees` clockwise from the right (y down)."""
    a = math.radians(degrees)
    return centre[0] + radius * math.cos(a), centre[1] + radius * math.sin(a)


def circles_meet(c0: Point, r0: float, c1: Point, r1: float) -> tuple[Point, Point]:
    """The two points where two circles cross: a joint linked to two others by bars
    of lengths r0 and r1. Left of the line from c0 to c1 first (y up), then right."""
    dx, dy = c1[0] - c0[0], c1[1] - c0[1]
    gap = math.hypot(dx, dy)
    along = (r0**2 - r1**2 + gap**2) / (2 * gap)
    across = math.sqrt(max(r0**2 - along**2, 0.0))
    mx, my = c0[0] + along * dx / gap, c0[1] + along * dy / gap
    return (mx - across * dy / gap, my + across * dx / gap), (
        mx + across * dy / gap,
        my - across * dx / gap,
    )


def _gear(
    canvas: render.Canvas,
    centre: Point,
    radius: float,
    teeth: int,
    turned: float,
    colour: RGB,
    internal: bool = False,
) -> None:
    """A gear: a solid body with teeth round its pitch circle (`radius`) and a dark
    spoke that shows it turning (`turned` degrees). An internal gear (a ring) has
    its body outside and its teeth pointing in."""
    cx, cy = centre
    reach = radius + 2
    for y in range(math.floor(cy - reach), math.ceil(cy + reach) + 1):
        for x in range(math.floor(cx - reach), math.ceil(cx + reach) + 1):
            distance = math.hypot(x - cx, y - cy)
            angle = math.degrees(math.atan2(y - cy, x - cx)) - turned
            tooth = math.cos(math.radians(angle * teeth)) > 0
            if internal:
                inside = radius + 0.3 < distance < radius + 1.3 or (
                    tooth and radius - 0.6 < distance <= radius + 0.3
                )
            else:
                inside = distance <= radius - 0.4 or (tooth and distance <= radius + 0.5)
            if inside:
                canvas.set(x, y, colour)
    if not internal:
        canvas.line(centre, _polar(centre, radius - 0.6, turned), OFF)


# Planetary gears ------------------------------------------------------------------
#
# A sun gear in the middle, three planets round it, and a ring with teeth inside
# round them all. Here the ring is held still and the sun drives: the planets roll
# round inside the ring and carry the carrier (the white triangle) round with them,
# geared down by sun / (sun + ring), as in the first gear of an automatic gearbox.

SUN_TEETH, PLANET_TEETH = 6, 6
RING_TEETH = SUN_TEETH + 2 * PLANET_TEETH  # so the planets fit between the two
TOOTH = 0.43  # pitch radius per tooth, in pixels
PLANETS = 3


def planet_angles(carrier: float) -> tuple[float, float]:
    """How far the sun and each planet have turned (degrees) when the carrier has
    turned `carrier` degrees, with the ring held still. Where a planet meets the
    ring it rolls without slipping, and so it does where it meets the sun."""
    sun = carrier * (SUN_TEETH + RING_TEETH) / SUN_TEETH
    planet = carrier - (sun - carrier) * SUN_TEETH / PLANET_TEETH
    return sun, planet


def gears(t: float) -> curtain.Grid:
    """A planetary gearbox: the sun (yellow) drives, the ring (white) is held, and
    the planets (blue) roll round between them, carrying the carrier round a quarter
    as fast as the sun. Each loop is a third of a turn of the carrier, which brings
    each planet to where the next one was."""
    carrier = _share(t) * 360 / PLANETS
    sun, planet = planet_angles(carrier)
    canvas = render.Canvas()
    centre = (CENTRE, CENTRE)
    sun_r, planet_r = SUN_TEETH * TOOTH, PLANET_TEETH * TOOTH
    _gear(canvas, centre, RING_TEETH * TOOTH, RING_TEETH, 0, WHITE, internal=True)
    for k in range(PLANETS):
        c = _polar(centre, sun_r + planet_r, carrier + 120 * k - 90)
        _gear(canvas, c, planet_r, PLANET_TEETH, planet, STEEL)
        canvas.set(round(c[0]), round(c[1]), WHITE)  # its pin in the carrier
    _gear(canvas, centre, sun_r, SUN_TEETH, sun, BRASS)
    return canvas.grid()


# Escapement -----------------------------------------------------------------------
#
# The heart of a pendulum clock. The escape wheel is pushed round by the clock's
# weight, but an anchor rocking with the pendulum lets it go only half a tooth at a
# time, one tick each swing, and each time a tooth slips past a pallet it gives the
# pendulum a little push to keep it swinging.

PIVOT = (CENTRE, 1.0)
PENDULUM = 17.5
SWING = 11.0  # degrees either side
WHEEL = (CENTRE, 9.5)
WHEEL_TEETH = 12
WHEEL_RADIUS = 5.6
PALLET_SPREAD = 42.0  # degrees either side of the top where the pallets sit
DROP = 0.12  # the share of a swing the wheel takes to slip forward
TICK = 0.08  # how long a pallet glows after a tooth lands on it
ANCHOR_COLOUR = hue(0)


def escapement(t: float) -> curtain.Grid:
    """A pendulum clock's anchor escapement: the pendulum swings, the anchor on its
    pivot rocks with it, and the escape wheel jumps forward half a tooth on each
    tick, the pallet (red) it lands on flashing white."""
    share = _share(t)
    swing = SWING * math.sin(math.tau * share)
    # The wheel slips forward as the pendulum passes through the middle: half a
    # tooth at each, two per loop, so one tooth a loop.
    half = 360 / WHEEL_TEETH / 2
    steps = 0.0
    for middle in (0.0, 0.5, 1.0):
        steps += min(max((share - middle + DROP / 2) / DROP, 0), 1)
    turned = half * (steps - 0.5)
    canvas = render.Canvas()
    bob = _polar(PIVOT, PENDULUM, 90 - swing)
    canvas.line(PIVOT, bob, BRASS)  # behind the wheel
    canvas.disc(*bob, 1.2, BRASS)
    canvas.disc(*WHEEL, WHEEL_RADIUS - 0.6, OFF)
    canvas.ring(*WHEEL, WHEEL_RADIUS - 1.8, STEEL)
    for k in range(WHEEL_TEETH):
        base = -90 + turned + 360 * k / WHEEL_TEETH
        root = _polar(WHEEL, WHEEL_RADIUS - 1.6, base)
        canvas.line(root, _polar(WHEEL, WHEEL_RADIUS, base + 12), WHITE)
    canvas.line(_polar(WHEEL, 2.4, turned), _polar(WHEEL, 2.4, turned + 180), STEEL)
    # The anchor, rocking with the pendulum: an arch with a pallet at each end.
    landed = (share - DROP / 2) % 0.5 < TICK  # a tooth has just landed on a pallet
    for side in (-1, 1):
        pallet = _polar(WHEEL, WHEEL_RADIUS + 0.3, -90 + side * PALLET_SPREAD + swing)
        canvas.line(_polar(PIVOT, 1.5, 90 - swing), pallet, ANCHOR_COLOUR)
        engaged = (side < 0) == (share % 1 < 0.5)
        canvas.set(
            round(pallet[0]), round(pallet[1]), WHITE if landed and engaged else ANCHOR_COLOUR
        )
    return canvas.grid()


# Geneva drive ----------------------------------------------------------------------
#
# A wheel turning steadily, with a pin that drops into one of four slots in a second
# wheel and turns it a quarter turn, then lets it rest while it goes round again:
# steady turning made into steps, as in film projectors and old watches.

SLOTS = 4
PIN_RADIUS = 5.0
DRIVE = (4.5, CENTRE)
GENEVA_GAP = PIN_RADIUS / math.sin(math.pi / SLOTS)  # so the pin meets each slot square on
GENEVA = (DRIVE[0] + GENEVA_GAP, CENTRE)
GENEVA_RADIUS = GENEVA_GAP * math.cos(math.pi / SLOTS) + 0.4
ENGAGED = 90 - 180 / SLOTS  # the pin is in a slot this many degrees either side


def geneva_angle(turns: float) -> float:
    """Which way the Geneva wheel's first slot points (degrees, y down) after the
    drive has turned `turns` times. Each turn starts with the pin furthest from the
    Geneva wheel; while it's in a slot, the slot points at it."""
    done = math.floor(turns)
    pin = (turns - done) * 360 - 180  # 0 when the pin points at the Geneva wheel
    base = -180 + ENGAGED - 360 / SLOTS * done
    if pin < -ENGAGED:
        return base
    if pin > ENGAGED:
        return base - 360 / SLOTS
    x, y = _polar((0.0, 0.0), PIN_RADIUS, pin)
    slot = math.degrees(math.atan2(y, x - GENEVA_GAP))
    if slot > 0:
        slot -= 360
    return slot + 180 - ENGAGED + base


def geneva(t: float) -> curtain.Grid:
    """A Geneva drive: the drive wheel (left) turns steadily; once a turn its pin
    slides into a slot of the Geneva wheel and turns it a quarter turn, and a curved
    lock holds it still the rest of the time. One quarter is marked, so you can count
    the steps: four turns of the drive, one of the wheel."""
    turns = _share(t) * SLOTS
    pin_angle = (turns % 1) * 360 - 180
    slots = geneva_angle(turns)
    canvas = render.Canvas()
    gx, gy = GENEVA
    for y in range(SIZE):
        for x in range(SIZE):
            distance = math.hypot(x - gx, y - gy)
            if distance > GENEVA_RADIUS:
                continue
            angle = (math.degrees(math.atan2(y - gy, x - gx)) - slots) % 360
            near_slot = min(angle % 90, 90 - angle % 90)
            if distance > 1.5 and near_slot * math.radians(1) * distance < 0.6:
                continue  # a slot
            canvas.set(x, y, BRASS if angle < 360 / SLOTS - 1 else hue(25))
    canvas.disc(*GENEVA, 0.8, WHITE)
    # The drive: its lock (a disc with a notch where the pin is) and the pin.
    for y in range(SIZE):
        for x in range(SIZE):
            distance = math.hypot(x - DRIVE[0], y - DRIVE[1])
            if distance <= 2.6:
                angle = math.degrees(math.atan2(y - DRIVE[1], x - DRIVE[0]))
                if abs((angle - pin_angle + 180) % 360 - 180) > 40 or distance < 1:
                    canvas.set(x, y, STEEL)
    pin = _polar(DRIVE, PIN_RADIUS, pin_angle)
    canvas.line(DRIVE, pin, STEEL)
    canvas.set(round(pin[0]), round(pin[1]), WHITE)
    return canvas.grid()


# Peaucellier's linkage -------------------------------------------------------------
#
# The first linkage to draw an exact straight line with only bars and pins (1864).
# Two long bars from a fixed pivot hold a rhombus of four short ones; the rhombus's
# far corner P is always at the inverse of its near corner D in a circle round the
# pivot. Moving D round a circle through the pivot moves P along a straight line.

ANCHOR = (1.0, CENTRE)  # the fixed pivot
CRANK = 2.5  # D swings round a circle of this radius through the anchor
LONG, SHORT = 12.0, 8.0  # the two long bars and the rhombus's sides
CRANK_SWING = 50.0  # degrees either side


def peaucellier_joints(swing: float) -> dict[str, Point]:
    """The linkage's joints with the crank `swing` degrees from straight."""
    crank = (ANCHOR[0] + CRANK, ANCHOR[1])
    d = _polar(crank, CRANK, 180 + swing)
    d = (2 * crank[0] - d[0], d[1])  # mirrored, so D starts at the crank's far end
    a, b = circles_meet(ANCHOR, LONG, d, SHORT)
    dx, dy = d[0] - ANCHOR[0], d[1] - ANCHOR[1]
    inverse = (LONG**2 - SHORT**2) / (dx**2 + dy**2)
    p = (ANCHOR[0] + dx * inverse, ANCHOR[1] + dy * inverse)
    return {"crank": crank, "d": d, "a": a, "b": b, "p": p}


def peaucellier(t: float) -> curtain.Grid:
    """Peaucellier's linkage: the crank (yellow) swings D round a circle, and the
    rhombus (blue) turns that into a perfectly straight line at P (green): no guide,
    only bars and pins, by inversion in a circle."""
    joints = peaucellier_joints(CRANK_SWING * math.sin(math.tau * _share(t)))
    top = peaucellier_joints(CRANK_SWING)["p"]
    canvas = render.Canvas()
    canvas.line(top, (top[0], 2 * CENTRE - top[1]), hue(120))
    canvas.line(ANCHOR, joints["a"], WHITE)
    canvas.line(ANCHOR, joints["b"], WHITE)
    for end in ("a", "b"):
        canvas.line(joints[end], joints["d"], STEEL)
        canvas.line(joints[end], joints["p"], STEEL)
    canvas.line(joints["crank"], joints["d"], BRASS)
    for name in ("a", "b", "d"):
        canvas.set(round(joints[name][0]), round(joints[name][1]), WHITE)
    canvas.set(round(ANCHOR[0]), round(ANCHOR[1]), hue(0))
    canvas.set(round(joints["crank"][0]), round(joints["crank"][1]), hue(0))
    canvas.set(round(joints["p"][0]), round(joints["p"][1]), WHITE)
    return canvas.grid()


# Jansen's leg ----------------------------------------------------------------------
#
# Theo Jansen's Strandbeest walks on legs of eleven bars driven by one crank. His
# "holy numbers" for their lengths (found by a genetic algorithm) make the foot go
# along the ground in a flat line, then lift and swing back through the air.

HOLY = {  # Jansen's lengths, in his units
    "a": 38.0, "b": 41.5, "c": 39.3, "d": 40.1, "e": 55.8, "f": 39.4,
    "g": 36.7, "h": 65.7, "i": 49.0, "j": 50.0, "k": 61.9, "l": 7.8, "m": 15.0,
}  # fmt: skip
JANSEN_SCALE = 0.152  # pixels per unit
JANSEN_AXLE = (17.3, 5.2)  # where the crank turns, in pixels


def jansen_joints(crank: float) -> dict[str, Point]:
    """The leg's joints in Jansen's units (y up, the crank's axle at the origin) with
    the crank `crank` degrees round."""
    n = HOLY
    a = math.radians(crank)
    axle, pivot = (0.0, 0.0), (-n["a"], -n["l"])
    tip = (n["m"] * math.cos(a), n["m"] * math.sin(a))
    # Each joint is where two bars meet; of the two places, the one the leg is
    # built with (circles_meet gives the left of the line between the centres first).
    upper = circles_meet(tip, n["j"], pivot, n["b"])[1]
    lower = circles_meet(tip, n["k"], pivot, n["c"])[0]
    back = circles_meet(upper, n["e"], pivot, n["d"])[1]
    knee = circles_meet(back, n["f"], lower, n["g"])[1]
    foot = min(circles_meet(knee, n["h"], lower, n["i"]), key=lambda p: p[1])
    return {
        "axle": axle, "pivot": pivot, "tip": tip, "upper": upper, "lower": lower,
        "back": back, "knee": knee, "foot": foot,
    }  # fmt: skip


JANSEN_BARS = (
    ("tip", "upper"), ("tip", "lower"), ("pivot", "upper"), ("pivot", "lower"),
    ("upper", "back"), ("pivot", "back"), ("back", "knee"), ("lower", "knee"),
    ("knee", "foot"), ("lower", "foot"),
)  # fmt: skip


def _jansen_pixel(p: Point) -> Point:
    return JANSEN_AXLE[0] + p[0] * JANSEN_SCALE, JANSEN_AXLE[1] - p[1] * JANSEN_SCALE


def jansen(t: float) -> curtain.Grid:
    """One leg of Theo Jansen's Strandbeest: a crank (yellow) and eleven bars of his
    holy lengths. The foot (white) runs along the ground in a nearly flat line,
    which carries the beast forward smoothly, then lifts and swings back (green: the
    foot's whole path)."""
    joints = jansen_joints(-360 * _share(t))
    canvas = render.Canvas()
    for step in range(120):
        foot = jansen_joints(step * 3)["foot"]
        canvas.set(*(round(v) for v in _jansen_pixel(foot)), hue(120))
    for start, end in JANSEN_BARS:
        canvas.line(_jansen_pixel(joints[start]), _jansen_pixel(joints[end]), STEEL)
    canvas.line(_jansen_pixel(joints["axle"]), _jansen_pixel(joints["tip"]), BRASS)
    for name in ("axle", "pivot"):
        canvas.set(*(round(v) for v in _jansen_pixel(joints[name])), hue(0))
    canvas.set(*(round(v) for v in _jansen_pixel(joints["foot"])), WHITE)
    return canvas.grid()


# AC generator ---------------------------------------------------------------------
#
# A coil turning between the poles of a magnet, seen end on along its axle: the two
# sides of the coil cut through the field, fastest when the coil lies flat across
# it, so the voltage rises and falls as a sine wave and changes direction each half
# turn: alternating current. Below, the voltage over the last turn.

COIL_CENTRE = (CENTRE, 7.0)
COIL_RADIUS = 4.0
GRAPH_MIDDLE = 16  # the graph's zero line
GRAPH_HEIGHT = 3.0


def generator(t: float) -> curtain.Grid:
    """An AC generator: a coil turning between a magnet's north (red) and south (blue)
    poles. The voltage is biggest when the coil's sides cut across the field lines,
    nothing when they run along them, and changes sign each half turn. The wires'
    colours show which way the current flows; the graph shows the voltage."""
    turn = _share(t)
    canvas = render.Canvas()
    canvas.fill(0, 2, 2, 11, hue(0))
    canvas.fill(SIZE - 2, 2, 2, 11, hue(230))
    for y in (3, 7, 11):
        for x in range(3, SIZE - 3):
            if (x + y) % 3 == 0:
                canvas.set(x, y, hue(130))  # field lines, north to south
    angle = 360 * turn
    ends = [_polar(COIL_CENTRE, COIL_RADIUS, angle + side) for side in (90, 270)]
    voltage = math.sin(math.radians(angle))
    canvas.line(ends[0], ends[1], STEEL)
    canvas.set(round(COIL_CENTRE[0]), round(COIL_CENTRE[1]), WHITE)
    for end, sign in zip(ends, (1, -1), strict=True):
        flow = voltage * sign
        colour = WHITE if abs(flow) < 0.25 else (BRASS if flow > 0 else hue(290))
        canvas.disc(*end, 0.7, colour)
    for x in range(SIZE):
        if x % 2 == 0:
            canvas.set(x, GRAPH_MIDDLE, hue(230))
        then = angle - (SIZE - 1 - x) * 360 / SIZE
        canvas.set(x, round(GRAPH_MIDDLE - GRAPH_HEIGHT * math.sin(math.radians(then))), BRASS)
    canvas.set(SIZE - 1, round(GRAPH_MIDDLE - GRAPH_HEIGHT * voltage), WHITE)
    return canvas.grid()


# DC motor ---------------------------------------------------------------------------
#
# The generator run backwards: feed current through the coil and the field pushes
# its two sides opposite ways, turning it. On its own the coil would stop across
# the field, as past that the push turns it back; a split ring on the axle (the
# commutator) swaps the coil's ends between the brushes every half turn, so the
# current in whichever side is on the left always flows the same way.


def dc_motor(t: float) -> curtain.Grid:
    """A DC motor: current through a coil between a magnet's north (red) and south
    (blue) poles. The field pushes the side on the left up and the one on the right
    down. Every half turn, when the coil stands upright, the commutator swaps its
    ends over (white), so the push never turns against it. The graph shows the
    turning force: humps that never go below zero."""
    turn = _share(t)
    canvas = render.Canvas()
    canvas.fill(0, 2, 2, 11, hue(0))
    canvas.fill(SIZE - 2, 2, 2, 11, hue(230))
    for y in (3, 7, 11):
        for x in range(3, SIZE - 3):
            if (x + y) % 3 == 0:
                canvas.set(x, y, hue(130))
    angle = -360 * turn  # anticlockwise on the screen
    ends = [_polar(COIL_CENTRE, COIL_RADIUS, angle + side) for side in (90, 270)]
    torque = abs(math.sin(math.radians(angle)))
    canvas.line(ends[0], ends[1], STEEL)
    canvas.set(round(COIL_CENTRE[0]), round(COIL_CENTRE[1]), WHITE)
    for end in ends:
        # White while the brushes cross the commutator's gaps.
        colour = WHITE if torque < 0.25 else BRASS if end[0] < COIL_CENTRE[0] else hue(290)
        canvas.disc(*end, 0.7, colour)
    for x in range(SIZE):
        if x % 2 == 0:
            canvas.set(x, GRAPH_MIDDLE + 2, hue(230))
        then = angle + (SIZE - 1 - x) * 360 / SIZE
        height = abs(math.sin(math.radians(then)))
        canvas.set(x, round(GRAPH_MIDDLE + 2 - 2 * GRAPH_HEIGHT * height * 0.7), BRASS)
    canvas.set(SIZE - 1, round(GRAPH_MIDDLE + 2 - 2 * GRAPH_HEIGHT * torque * 0.7), WHITE)
    return canvas.grid()


# Differential -----------------------------------------------------------------------
#
# A car from above, weaving left and right. Going round a bend the outer wheel has
# further to go than the inner one, so it must turn faster. The differential lets
# it: the engine turns the carrier, and the little spider gears inside it stand
# still while both wheels turn alike, but spin as soon as one wheel goes faster,
# adding to that wheel exactly what they take from the other. Each wheel's tread
# shows its speed; the dot on the spider gear shows its spin.

TRACK = (2, 17)  # the left and right wheels' middle columns
FRONT_AXLE, REAR_AXLE = 4.5, 14.5  # rows
WHEEL_LENGTH = 5
STEER = 30.0  # degrees the front wheels turn at most
SPREAD = 0.4  # the outer wheel's speed at full lock, over the middle's, less one
DISTANCE = 24  # tread stripes each wheel rolls past per loop
TREAD_GAP = 3  # rows from one tread stripe to the next
TYRE, TREAD = hue(230), WHITE
SPIDER_TURNS = 3.0  # spider gear turns per full difference of a stripe a wheel


def _wheel_stripes(share: float) -> tuple[float, float]:
    """How far the left and right wheels have rolled, in tread stripes, `share` of
    the way through the loop. The car weaves, steer = sin(2 pi share) (left
    positive), so the right wheel gains on the left in left bends and loses it all
    again in the right ones."""
    middle = DISTANCE * share
    gained = DISTANCE * SPREAD * (1 - math.cos(math.tau * share)) / (2 * math.pi)
    return middle - gained, middle + gained


def differential(t: float) -> curtain.Grid:
    """A car's differential, seen from above as the car weaves: in a left bend the
    right (outer) wheel turns faster than the left, in a right bend the other way.
    The spider gear between them (its dot) stands still on the straight and spins
    in the bends, giving one wheel what it takes from the other."""
    share = _share(t)
    steer = math.sin(math.tau * share)
    left, right = _wheel_stripes(share)
    canvas = render.Canvas()
    centre_x = CENTRE
    # The driveshaft from the engine at the front, and the axles.
    canvas.fill(9, round(FRONT_AXLE) + 2, 2, round(REAR_AXLE) - round(FRONT_AXLE) - 3, STEEL)
    canvas.fill(TRACK[0] + 2, round(REAR_AXLE), TRACK[1] - TRACK[0] - 3, 1, STEEL)
    canvas.fill(TRACK[0] + 2, round(FRONT_AXLE), TRACK[1] - TRACK[0] - 3, 1, STEEL)
    # Rear wheels, their treads rolling at their own speeds.
    for column, rolled in zip(TRACK, (left, right), strict=True):
        top = round(REAR_AXLE) - WHEEL_LENGTH // 2
        for y in range(top, top + WHEEL_LENGTH):
            # The tread runs backwards under the car as it drives up the picture.
            stripe = (y - rolled * TREAD_GAP) % TREAD_GAP < 1
            canvas.fill(column - 1, y, 3, 1, TREAD if stripe else TYRE)
    # Front wheels, steering: the pixels near each wheel's turned middle line.
    a = math.radians(-STEER * steer)
    along_x, along_y = math.sin(a), -math.cos(a)
    for column in TRACK:
        for y in range(round(FRONT_AXLE) - 4, round(FRONT_AXLE) + 5):
            for x in range(column - 3, column + 4):
                dx, dy = x - column, y - FRONT_AXLE
                along = dx * along_x + dy * along_y
                across = dx * along_y - dy * along_x
                if abs(along) <= WHEEL_LENGTH / 2 and abs(across) <= 0.75:
                    canvas.set(x, y, TYRE)
    # The differential: its housing, and the spider gear's dot.
    cy = REAR_AXLE
    canvas.ring(centre_x, cy, 1.6, BRASS)
    spin = (right - left) / 2 * SPIDER_TURNS * math.tau
    dot = (centre_x + 1.6 * math.sin(spin), cy - 1.6 * math.cos(spin))
    canvas.set(round(dot[0] - 0.01), round(dot[1] - 0.01), WHITE)
    return canvas.grid()
