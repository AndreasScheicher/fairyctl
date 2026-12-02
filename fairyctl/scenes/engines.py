"""Engines in cross-section, each drawn at any moment of its cycle (see live.smooth).

The parts move as the real mechanisms do: a piston follows its crank and connecting
rod (the crank-slider formula), and the Wankel's rotor turns at a third of its
shaft's speed with its tips on the housing's epitrochoid. The gas is coloured by
its temperature, from cool blue through violet and red to a yellow flame, using a
simple ideal-gas cycle: squeezed and expanded adiabatically, heated by the burn.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from functools import cache

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import ambient

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
METAL = WHITE
FLAME = hue(50)
CRANK_COLOUR = hue(200)


def _degrees(t: float, per_loop: float = 720) -> float:
    """How far through the cycle moment t is, in crank degrees."""
    return t % LOOP / LOOP * per_loop


def piston_travel(angle: float, crank: float, rod: float) -> float:
    """How far a piston is below top dead centre with the crank `angle` degrees past
    it: the crank-slider formula, for a crank of radius `crank` and a rod of length
    `rod`. The rod's swing makes the piston dwell longer at the bottom than the top."""
    a = math.radians(angle)
    pin = crank * math.cos(a) + math.sqrt(rod**2 - (crank * math.sin(a)) ** 2)
    return crank + rod - pin


# Gas temperatures ------------------------------------------------------------------

# Kelvin to hue: blue at intake, violet when squeezed, red to yellow when burning.
HEAT = ((300, 230), (600, 280), (900, 320), (1200, 350), (1600, 380), (2000, 400), (2500, 415))
INTAKE_K = 320  # the fresh charge
EXHAUST_K = 900  # gas once it has blown down out of the cylinder
SQUEEZE = 0.35  # gamma - 1 while compressing the charge
EXPAND = 0.28  # gamma - 1 for the hot burnt gas, which has a lower gamma
BLOWDOWN = 40  # degrees for the pressure to drop once the exhaust opens


def heat_colour(kelvin: float) -> RGB:
    if kelvin <= HEAT[0][0]:
        return hue(HEAT[0][1])
    for (k0, h0), (k1, h1) in zip(HEAT, HEAT[1:], strict=False):
        if kelvin <= k1:
            return hue(h0 + (h1 - h0) * (kelvin - k0) / (k1 - k0))
    return hue(HEAT[-1][1])


@dataclass(frozen=True)
class Cycle:
    """A four-stroke cycle in crank degrees: 0 is top dead centre at the start of
    intake, 180 the bottom, 360 the top again where it fires, 540 the bottom where
    the exhaust opens. `ratio` is the compression ratio, the burn starts at
    `ignition` and takes `burn` degrees, and the burnt gas peaks at `peak` kelvin."""

    ratio: float
    ignition: float
    burn: float
    peak: float

    def volume(self, share: float) -> float:
        """The gas's volume, with the piston `share` of the way down, as a multiple
        of the volume left at the top."""
        return 1 + (self.ratio - 1) * share

    def fresh(self, degrees: float, share: float) -> float:
        """The fresh charge's temperature: as drawn in, then squeezed adiabatically."""
        if degrees < 180:
            return INTAKE_K
        return INTAKE_K * (self.ratio / self.volume(share)) ** SQUEEZE

    def burnt(self, degrees: float, share: float) -> float:
        """The burnt gas's temperature: expanding adiabatically from the peak, then
        blowing down to the exhaust's once the exhaust valve opens."""
        expanded = self.peak / self.volume(share) ** EXPAND
        if degrees < 540:
            return expanded
        end = self.peak / self.ratio**EXPAND
        return end + (EXHAUST_K - end) * min((degrees - 540) / BLOWDOWN, 1)

    def burning(self, degrees: float) -> float | None:
        """How far through the burn it is (0 to 1), or None if it hasn't started.
        Burnt gas stays until the cycle starts again with intake."""
        if degrees < self.ignition:
            return None
        return min((degrees - self.ignition) / self.burn, 1)


# Four-stroke ------------------------------------------------------------------------
#
# Upright, 20 pixels tall: ports and valves at the top (intake on the left, exhaust
# on the right), the spark plug between them, the cylinder, and the crank below.

HEAD_ROW = 2
WALLS = (4, 15)  # the cylinder's walls; the bore is the columns between
BORE = range(WALLS[0] + 1, WALLS[1])
CRANK_CENTRE = (9.5, 16.0)
CRANK = 3.0  # radius: a stroke of six rows
ROD = 7.0
PISTON_TOP = 5.0  # its top row at top dead centre
WALL_END = 14  # the row below the cylinder's walls
INTAKE_VALVE, EXHAUST_VALVE = 7, 12  # stems; each head is three pixels wide
PLUG = 9.5, 2.5  # where the spark jumps, just under the head
VALVE_LIFT = 2  # rows a valve drops when fully open
INTAKE_OPEN = (-10, 210)  # crank degrees, opening a little early and closing late
EXHAUST_OPEN = (510, 730)
OTTO = Cycle(ratio=9, ignition=345, burn=40, peak=2600)
DIESEL = Cycle(ratio=18, ignition=352, burn=50, peak=2300)
FLOW_DOTS = 3  # pixels between the dots that show gas flowing in a port


def _lift(degrees: float, opening: tuple[float, float]) -> float:
    """How far open a valve is (0 to 1) at the given cycle degrees."""
    start, end = opening
    rel = (degrees - start) % 720
    if rel >= end - start:
        return 0.0
    return math.sin(math.pi * rel / (end - start))


def _flowed(degrees: float, opening: tuple[float, float], dots: int, cycle: float = 720) -> int:
    """How many pixels the gas in a port has moved since its valve opened: a whole
    number of dot spacings over the opening, so the dots line up again next cycle."""
    start, end = opening
    rel = min((degrees - start) % cycle, end - start)
    return math.floor(rel / (end - start) * dots * FLOW_DOTS)


def otto(t: float) -> curtain.Grid:
    """A four-stroke petrol engine through its cycle: suck, squeeze, bang, blow.
    The fresh charge comes in blue, heats as it's squeezed, and a spark starts a
    flame front that sweeps the cylinder; the hot gas pushes the piston down and
    cools as it expands, then the rising piston pushes it out of the exhaust."""
    return _four_stroke(t, OTTO, diesel=False)


def diesel(t: float) -> curtain.Grid:
    """A four-stroke diesel: it draws in only air and squeezes it twice as hard as a
    petrol engine, which makes the air hot enough that fuel sprayed into it (green)
    lights by itself in several places at once, with no spark."""
    return _four_stroke(t, DIESEL, diesel=True)


def _four_stroke(t: float, cycle: Cycle, diesel: bool) -> curtain.Grid:
    degrees = _degrees(t)
    canvas = render.Canvas()
    travel = piston_travel(degrees, CRANK, ROD)
    share = travel / (2 * CRANK)
    piston = round(PISTON_TOP + travel)
    intake, exhaust = _lift(degrees, INTAKE_OPEN), _lift(degrees, EXHAUST_OPEN)
    burning = cycle.burning(degrees)
    fresh = heat_colour(cycle.fresh(degrees, share))
    burnt = heat_colour(cycle.burnt(degrees, share))
    spray = _spray(degrees, cycle) if diesel else 0.0

    # The gas in the cylinder.
    for y in range(HEAD_ROW + 1, piston):
        for x in BORE:
            colour = fresh
            if burning is not None:
                done = _burnt_here(x, y, burning, diesel)
                colour = burnt if done else fresh
                if done == "front":
                    colour = WHITE if burning < 0.5 else FLAME
            elif spray and _in_spray(x, y, spray):
                colour = hue(100)
            canvas.set(x, y, colour)

    # Ports: fresh charge waiting on the left, exhaust leaving on the right.
    exhaust_gas = heat_colour(EXHAUST_K)
    leaving = burnt if exhaust and burning is not None else exhaust_gas
    in_flow = _flowed(degrees, INTAKE_OPEN, 3)
    out_flow = _flowed(degrees, EXHAUST_OPEN, 3)
    for y in range(HEAD_ROW):
        for x in range(INTAKE_VALVE + 2):
            dot = intake and (x - in_flow) % FLOW_DOTS == 0
            canvas.set(x, y, WHITE if dot else hue(230))
        for x in range(EXHAUST_VALVE - 1, SIZE):
            dot = exhaust and (x - out_flow) % FLOW_DOTS == 0
            canvas.set(x, y, WHITE if dot else exhaust_gas)
    canvas.fill(0, HEAD_ROW, SIZE, 1, METAL)

    # Valves: open, they drop into the cylinder and gas flows round them.
    for stem, lift, gas in ((INTAKE_VALVE, intake, fresh), (EXHAUST_VALVE, exhaust, leaving)):
        drop = round(lift * VALVE_LIFT)
        drop = min(drop, piston - HEAD_ROW - 1)  # never into the piston
        for y in range(HEAD_ROW, HEAD_ROW + drop):
            canvas.set(stem - 1, y, gas)
            canvas.set(stem + 1, y, gas)
        for y in range(0, HEAD_ROW + drop):
            canvas.set(stem, y, METAL)
        canvas.fill(stem - 1, HEAD_ROW + drop, 3, 1, METAL)

    # Spark plug (or the diesel's injector) between the valves.
    canvas.fill(9, 0, 2, HEAD_ROW, METAL)
    if not diesel and cycle.ignition - 6 <= degrees < cycle.ignition + 6:
        canvas.fill(9, HEAD_ROW + 1, 2, 1, WHITE)  # the spark
        canvas.fill(9, HEAD_ROW, 2, 1, hue(190))
    if diesel and spray:
        canvas.fill(9, HEAD_ROW, 2, 1, hue(100))

    # Cylinder walls, piston, rod and crank.
    for x in WALLS:
        canvas.fill(x, HEAD_ROW, 1, WALL_END - HEAD_ROW, METAL)
    canvas.fill(BORE.start, piston, len(BORE), 2, METAL)
    _crank(canvas, degrees, piston + 1)
    return canvas.grid()


def _burnt_here(x: int, y: int, burning: float, diesel: bool) -> bool | str:
    """Whether the gas at (x, y) has burnt: True, False, or "front" at the flame front.
    A spark starts one front at the plug; a diesel lights in several spots at once."""
    if burning >= 1:
        return True
    starts = DIESEL_LIGHTS if diesel else (PLUG,)
    reach = burning * (7 if diesel else 11)
    near = min(math.hypot(x - sx, y - sy) for sx, sy in starts)
    if near <= reach - 1.2:
        return True
    return "front" if near <= reach else False


DIESEL_LIGHTS = ((7, 4.5), (12, 4.5), (9.5, 5.5))  # where the spray lights first
SPRAY_START = -14  # degrees before ignition that the injector opens


def _spray(degrees: float, cycle: Cycle) -> float:
    """How far the fuel spray reaches (0 to 1) before it lights, or 0 if it isn't on."""
    rel = degrees - (cycle.ignition + SPRAY_START)
    if 0 <= rel < -SPRAY_START:
        return (rel + 1) / -SPRAY_START
    return 0.0


def _in_spray(x: int, y: int, spray: float) -> bool:
    """A cone of fuel from the injector at the top of the cylinder."""
    down = y - HEAD_ROW
    across = abs(x - PLUG[0])
    return down <= 1 + spray * 3 and across <= 0.5 + down * 0.9 and (x + y) % 2 == 0


def _crank(canvas: render.Canvas, degrees: float, wrist_row: int) -> None:
    """The crank turning clockwise, drawn as the circle its pin runs round, and the
    connecting rod from the piston down to the pin."""
    cx, cy = CRANK_CENTRE
    canvas.ring(cx, cy, CRANK, CRANK_COLOUR)
    a = math.radians(degrees)
    px, py = cx + CRANK * math.sin(a), cy - CRANK * math.cos(a)
    _line(canvas, (cx, wrist_row), (px, py), METAL, wide=True)


def _line(
    canvas: render.Canvas,
    start: tuple[float, float],
    end: tuple[float, float],
    colour: RGB,
    wide: bool = False,
) -> None:
    """A straight line between two points, two pixels wide (either side of the
    points' x) if `wide`."""
    if not wide:
        canvas.line(start, end, colour)
        return
    for side in (-0.5, 0.5):
        canvas.line((start[0] + side, start[1]), (end[0] + side, end[1]), colour)


# Two-stroke ---------------------------------------------------------------------------
#
# No valves: the piston uncovers ports in the cylinder wall near the bottom. Fresh
# charge drawn into the crankcase under the piston is pushed up the transfer channel
# on the left, and sweeps the burnt gas out of the exhaust on the right.

EXHAUST_PORT = (8, 9)  # rows of the gap in the right wall
TRANSFER_PORT = (9, 10)  # rows of the gap in the left wall, lower, so it opens later
TRANSFER_COLUMNS = range(1, WALLS[0])  # the channel up the left side
CRANKCASE_TOP = WALL_END
INTAKE_ROWS = (16, 17)  # the intake pipe into the crankcase, on the right
TWO_STROKE = Cycle(ratio=7, ignition=345, burn=40, peak=2400)
REED_OPEN = (250, 380)  # the crankcase draws in fresh charge while the piston rises
SCAVENGE_LOSS = 25  # degrees after the bottom that fresh charge still escapes


def _opening_angle(port_top: int) -> float:
    """The crank degrees past top dead centre at which the piston's top passes the
    top of a port, uncovering it (found by bisection on the crank-slider formula)."""
    low, high = 0.0, 180.0
    for _ in range(40):
        mid = (low + high) / 2
        if PISTON_TOP + piston_travel(mid, CRANK, ROD) > port_top:
            high = mid
        else:
            low = mid
    return high


def two_stroke(t: float) -> curtain.Grid:
    """A two-stroke engine fires every turn of the crank, not every other. Going
    down, the burnt gas pushes the piston, which uncovers the exhaust and then the
    transfer port, so fresh charge from the crankcase (blue) sweeps the cylinder
    and a little escapes with the exhaust. Going up, it squeezes the charge while
    the crankcase beneath sucks in more."""
    degrees = _degrees(t, 360)
    canvas = render.Canvas()
    travel = piston_travel(degrees, CRANK, ROD)
    share = travel / (2 * CRANK)
    piston = round(PISTON_TOP + travel)
    exhaust_open = _opening_angle(EXHAUST_PORT[0])
    transfer_open = _opening_angle(TRANSFER_PORT[0])
    exhaust_span = (exhaust_open, 360 - exhaust_open)
    transfer_span = (transfer_open, 360 - transfer_open)
    # The same gas cycle as a four-stroke's, with intake and exhaust squeezed into
    # the bottom of the stroke: the four-stroke moment that matches this one.
    four = degrees + 360 if degrees < 180 else degrees
    if exhaust_open <= degrees < 180:
        four = 540 + degrees - exhaust_open  # blowing down from when the port opens
    fresh = heat_colour(TWO_STROKE.fresh(four if four < 540 else 0, share))
    burnt = heat_colour(TWO_STROKE.burnt(four, share))
    burning = TWO_STROKE.burning(four)
    charge = hue(230)

    # The cylinder's gas: burnt gas after the spark, swept out from the left by the
    # fresh charge once the transfer port opens.
    sweep = None
    if transfer_open <= degrees < 360 - transfer_open:
        sweep = min((degrees - transfer_open) / (180 - transfer_open), 1)
    for y in range(HEAD_ROW + 1, piston):
        for x in BORE:
            if sweep is not None:
                colour = charge if x < BORE.start + sweep * len(BORE) else burnt
            elif burning is None:
                colour = fresh
            else:
                done = _burnt_here(x, y, burning, diesel=False)
                colour = burnt if done is True else (WHITE if done else fresh)
            canvas.set(x, y, colour)

    # Crankcase, transfer channel and intake, full of fresh charge.
    # Outside the cylinder it's drawn as a haze, every other pixel, to stay light.
    for y in range(SIZE):
        for x in range(SIZE):
            inside = (
                (y >= CRANKCASE_TOP and 0 < x < WALLS[1])
                or (y >= piston + 2 and x in BORE)
                or (y >= TRANSFER_PORT[0] and x in TRANSFER_COLUMNS)
            )
            clear = math.hypot(x - CRANK_CENTRE[0], y - CRANK_CENTRE[1]) < CRANK + 0.5
            if inside and not clear and (x + y) % 2 == 0:
                canvas.set(x, y, charge)
    canvas.fill(0, TRANSFER_PORT[0] - 1, WALLS[0] + 1, 1, METAL)
    canvas.fill(0, TRANSFER_PORT[0] - 1, 1, SIZE, METAL)
    canvas.fill(WALLS[1], CRANKCASE_TOP, 1, INTAKE_ROWS[0] - CRANKCASE_TOP, METAL)
    canvas.fill(WALLS[1], INTAKE_ROWS[1] + 1, 1, SIZE, METAL)
    for x in range(WALLS[1] + 1, SIZE):
        canvas.set(x, INTAKE_ROWS[0] - 1, METAL)
        canvas.set(x, INTAKE_ROWS[1] + 1, METAL)
    sucked = _flowed(degrees, REED_OPEN, 2, 360)
    reed = _lift(degrees, REED_OPEN) > 0
    for y in INTAKE_ROWS:
        for x in range(WALLS[1] + 1, SIZE):
            if reed and (sucked - x) % FLOW_DOTS == 0:
                canvas.set(x, y, WHITE)
            elif (x + y) % 2 == 0:
                canvas.set(x, y, charge)
        if not reed:
            canvas.set(WALLS[1], y, CRANK_COLOUR)  # the reed valve, shut
    pushed = _flowed(degrees, transfer_span, 3, 360)
    if transfer_open <= degrees < 360 - transfer_open:
        for y in range(TRANSFER_PORT[0], SIZE):
            if (y + pushed) % FLOW_DOTS == 0:
                canvas.set(2, y, WHITE)

    # Exhaust pipe: burnt gas, and at the end of the sweep some fresh charge too.
    canvas.fill(WALLS[1] + 1, EXHAUST_PORT[0] - 1, SIZE, 1, METAL)
    canvas.fill(WALLS[1] + 1, EXHAUST_PORT[1] + 1, SIZE, 1, METAL)
    out = _flowed(degrees, exhaust_span, 3, 360)
    blowing = exhaust_open <= degrees < 360 - exhaust_open
    lost = 180 - SCAVENGE_LOSS < degrees < 180 + SCAVENGE_LOSS
    for y in EXHAUST_PORT:
        for x in range(WALLS[1] + 1, SIZE):
            dot = blowing and (x - out) % FLOW_DOTS == 0
            colour = heat_colour(EXHAUST_K)
            if dot:
                colour = charge if lost else WHITE
            canvas.set(x, y, colour)

    # Walls with their ports, which the piston covers until it passes them.
    canvas.fill(WALLS[0], HEAD_ROW, WALLS[1] - WALLS[0] + 1, 1, METAL)
    canvas.fill(9, 0, 2, HEAD_ROW, METAL)
    if abs(degrees - TWO_STROKE.ignition) < 6:
        canvas.fill(9, HEAD_ROW + 1, 2, 1, WHITE)
    for wall, port in ((WALLS[0], TRANSFER_PORT), (WALLS[1], EXHAUST_PORT)):
        for y in range(HEAD_ROW, CRANKCASE_TOP):
            if not (port[0] <= y <= port[1] and y < piston):
                canvas.set(wall, y, METAL)
    canvas.fill(BORE.start, piston, len(BORE), 2, METAL)
    _crank(canvas, degrees, piston + 1)
    return canvas.grid()


# Wankel -----------------------------------------------------------------------------
#
# A triangular rotor in a housing shaped like a fat figure eight (an epitrochoid).
# The rotor's centre runs round the shaft's eccentric at radius ECCENTRIC while the
# rotor turns a third as fast, which keeps all three tips on the housing. Each face
# carries its own pocket of gas through all four strokes in one turn of the rotor:
# in at the top right, squeezed at the bottom where the plugs fire, burnt down the
# left, out at the top left.

WANKEL_CENTRE = (9.5, 10.0)
GENERATOR = 8.0  # the rotor's tips are this far from its centre
ECCENTRIC = 1.2
FLANK = 0.9  # how far each face bulges out beyond a straight line
WANKEL = Cycle(ratio=9, ignition=345, burn=60, peak=2500)
WANKEL_PLUGS = ((8.0, 16.5), (11.0, 16.5))  # leading and trailing, at the bottom waist
WANKEL_EXHAUST = (5, 6)  # columns of the port pipes at the top
WANKEL_INTAKE = (13, 14)


def housing_point(alpha: float) -> tuple[float, float]:
    """A point on the housing's epitrochoid, `alpha` radians round."""
    cx, cy = WANKEL_CENTRE
    return (
        cx + ECCENTRIC * math.cos(3 * alpha) + GENERATOR * math.cos(alpha),
        cy + ECCENTRIC * math.sin(3 * alpha) + GENERATOR * math.sin(alpha),
    )


@cache
def _housing() -> frozenset[tuple[int, int]]:
    """The pixels inside the housing."""
    outline = [housing_point(math.tau * i / 720) for i in range(720)]
    inside = set()
    for y in range(SIZE):
        for x in range(SIZE):
            crossings = 0
            for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1], strict=True):
                if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                    crossings += 1
            if crossings % 2:
                inside.add((x, y))
    return frozenset(inside)


def rotor_centre(turn: float) -> tuple[float, float]:
    """Where the rotor's centre is with the rotor `turn` degrees round: on the
    shaft's eccentric, which has turned three times as far."""
    cx, cy = WANKEL_CENTRE
    shaft = math.radians(3 * turn)
    return cx + ECCENTRIC * math.cos(shaft), cy + ECCENTRIC * math.sin(shaft)


def rotor_tips(turn: float) -> list[tuple[float, float]]:
    """The rotor's three tips with the rotor `turn` degrees round."""
    phi = math.radians(turn)
    ox, oy = rotor_centre(turn)
    return [
        (
            ox + GENERATOR * math.cos(phi + k * math.tau / 3),
            oy + GENERATOR * math.sin(phi + k * math.tau / 3),
        )
        for k in range(3)
    ]


def wankel(t: float) -> curtain.Grid:
    """A Wankel rotary engine: the triangular rotor's three faces each carry a pocket
    of gas through intake, compression, a spark from two plugs, and exhaust, so it
    fires three times for each turn of the rotor, once per turn of the shaft. Each
    loop is one turn of the shaft: a third of the rotor's, which brings the next face
    to where the last one was."""
    turn = _degrees(t, 120)
    phi = math.radians(turn)
    cx, cy = WANKEL_CENTRE
    ox, oy = rotor_centre(turn)
    canvas = render.Canvas()
    inside = _housing()
    half = GENERATOR * math.sqrt(3) / 2  # half a face's length
    rotor: set[tuple[int, int]] = set()
    faces = []
    for k in range(3):
        normal = phi + k * math.tau / 3 + math.pi / 3
        # Where this face's pocket is in its cycle: just past the top at the start of
        # intake, at the bottom when it fires (angles grow clockwise, y down).
        cycle = 2 * ((math.degrees(normal) - 270) % 360)
        share = (1 - math.cos(math.radians(cycle))) / 2
        faces.append((math.cos(normal), math.sin(normal), cycle, share))
    for x, y in inside:
        dx, dy = x - ox, y - oy
        reach = [dx * nx + dy * ny for nx, ny, _, _ in faces]
        k = max(range(3), key=reach.__getitem__)
        nx, ny, cycle, share = faces[k]
        along = -dx * ny + dy * nx
        flank = GENERATOR / 2 + FLANK * max(0.0, 1 - (along / half) ** 2)
        if all(r <= GENERATOR / 2 + FLANK for r in reach) and reach[k] <= flank:
            rotor.add((x, y))
            continue
        canvas.set(x, y, _wankel_gas(x, y, cycle, share))
    for x, y in rotor:  # the rotor's outline
        if any(n not in rotor for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
            canvas.set(x, y, METAL)
    for x, y in inside:
        for nx_, ny_ in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx_, ny_) not in inside:
                canvas.set(nx_, ny_, METAL)
    # The rotor's internal gear round its centre, meshing with the shaft's gear.
    canvas.ring(ox, oy, 2.0, CRANK_COLOUR)
    canvas.fill(math.floor(cx), math.floor(cy), 2, 1, CRANK_COLOUR)
    # Ports at the top: exhaust on the left, intake on the right, gas flowing.
    flow = math.floor(turn / 120 * 3 * FLOW_DOTS)
    top = min(y for x, y in inside if x in WANKEL_EXHAUST)
    for columns, gas, way in (
        (WANKEL_EXHAUST, heat_colour(EXHAUST_K), 1),
        (WANKEL_INTAKE, hue(230), -1),
    ):
        for y in range(0, top):
            for x in columns:
                dot = (y * way + flow) % FLOW_DOTS == 0
                canvas.set(x, y, WHITE if dot else gas)
            canvas.set(columns[0] - 1, y, METAL)
            canvas.set(columns[-1] + 1, y, METAL)
    for px, py in WANKEL_PLUGS:
        canvas.fill(math.floor(px), math.ceil(py) + 1, 1, SIZE, METAL)
    return canvas.grid()


def _wankel_gas(x: int, y: int, cycle: float, share: float) -> RGB:
    """The colour of the gas at (x, y) in a pocket `cycle` degrees through its own
    four strokes, with its volume `share` of the way from smallest to largest."""
    burning = WANKEL.burning(cycle)
    if burning is None:
        return heat_colour(WANKEL.fresh(cycle, share))
    if cycle - WANKEL.ignition < 8:
        near = min(math.hypot(x - px, y - py) for px, py in WANKEL_PLUGS)
        if near < 1.5:
            return WHITE  # the spark
    if burning < 1:
        near = min(math.hypot(x - px, y - py) for px, py in WANKEL_PLUGS)
        reach = burning * 12
        if near > reach:
            return heat_colour(WANKEL.fresh(cycle, share))
        if near > reach - 1.2:
            return FLAME
    return heat_colour(WANKEL.burnt(cycle, share))


# Inline four ------------------------------------------------------------------------
#
# Four small cylinders side by side on one crankshaft, seen from the side, so the
# crank pins only rise and fall. They fire in the order 1-3-4-2, half a turn apart.

INLINE_WALLS = (1, 5, 9, 13, 17)
FIRING_ORDER = (1, 3, 4, 2)
INLINE_SHAFT = 16  # the crankshaft's row


def inline_four(t: float) -> curtain.Grid:
    """A four-cylinder engine firing 1-3-4-2: each cylinder runs the same cycle a
    quarter of the cycle (half a turn of the crank) after the one before it in the
    firing order, so one of them is always pushing. The outer two move together and
    so do the inner two, which balances the engine."""
    degrees = _degrees(t)
    canvas = render.Canvas()
    canvas.fill(
        INLINE_WALLS[0], INLINE_SHAFT, INLINE_WALLS[-1] - INLINE_WALLS[0] + 1, 1, CRANK_COLOUR
    )
    for number, cycle in enumerate(inline_cycles(degrees), start=1):
        _small_cylinder(canvas, INLINE_WALLS[number - 1] + 1, cycle)
    for x in INLINE_WALLS:
        canvas.fill(x, HEAD_ROW, 1, WALL_END - HEAD_ROW, METAL)
    canvas.fill(INLINE_WALLS[0], HEAD_ROW, INLINE_WALLS[-1] - INLINE_WALLS[0] + 1, 1, METAL)
    return canvas.grid()


def inline_cycles(degrees: float) -> list[float]:
    """How far through its own cycle each cylinder is, numbered from the front, when
    the first is `degrees` through: each is half a turn behind the one before it in
    the firing order."""
    return [(degrees - 180 * FIRING_ORDER.index(number)) % 720 for number in range(1, 5)]


def _small_cylinder(canvas: render.Canvas, left: int, cycle: float) -> None:
    """One cylinder three pixels wide, `cycle` degrees through its four strokes:
    intake valve on the left of its head, spark plug in the middle, exhaust valve on
    the right; piston, rod and crank pin below."""
    travel = piston_travel(cycle, CRANK, ROD)
    share = travel / (2 * CRANK)
    piston = round(PISTON_TOP + travel)
    burning = OTTO.burning(cycle)
    if burning is None:
        gas = heat_colour(OTTO.fresh(cycle, share))
    elif burning < 1:
        gas = FLAME if burning > 0.15 else WHITE
    else:
        gas = heat_colour(OTTO.burnt(cycle, share))
    canvas.fill(left, HEAD_ROW + 1, 3, piston - HEAD_ROW - 1, gas)
    canvas.fill(left, piston, 3, 2, METAL)
    pin = round(INLINE_SHAFT - CRANK * math.cos(math.radians(cycle)))
    canvas.fill(left + 1, piston + 2, 1, max(pin - piston - 2, 0), CRANK_COLOUR)
    canvas.fill(left + 1, min(pin, INLINE_SHAFT), 1, abs(pin - INLINE_SHAFT) + 1, CRANK_COLOUR)
    canvas.set(left + 1, pin, METAL)
    # Above the head: the ports open over their valve, and the plug.
    if _lift(cycle, INTAKE_OPEN) > 0.2:
        canvas.fill(left, 0, 1, HEAD_ROW, hue(230))
    if _lift(cycle, EXHAUST_OPEN) > 0.2:
        canvas.fill(left + 2, 0, 1, HEAD_ROW, heat_colour(EXHAUST_K))
    sparking = abs(cycle - OTTO.ignition) < 10
    canvas.fill(left + 1, 0, 1, HEAD_ROW, WHITE if sparking else CRANK_COLOUR)


# Radial -----------------------------------------------------------------------------
#
# Seven cylinders round one crank pin, as on old aeroplanes. With an odd number,
# firing every other cylinder gives an even beat: 1-3-5-7-2-4-6.

RADIAL_CYLINDERS = 7
RADIAL_CENTRE = (9.5, 9.5)
RADIAL_CRANK = 1.5
RADIAL_ROD = 4.5
RADIAL_HEAD = 9.3  # how far out the cylinder heads are


def radial_cycles(turned: float) -> list[float]:
    """How far through its own cycle each cylinder is, clockwise from the top, with
    the crank `turned` degrees from the top. A cylinder's piston is at the top when
    the crank points at it; the odd-numbered ones (counting from 1) fire on the first
    of the two turns, the even ones on the second."""
    cycles = []
    for k in range(RADIAL_CYLINDERS):
        fires = 360 * k / RADIAL_CYLINDERS + 360 * (k % 2)
        cycles.append((turned - fires + 360) % 720)
    return cycles


def radial(t: float) -> curtain.Grid:
    """A seven-cylinder radial engine: every piston is linked to the same crank pin,
    which goes round in the middle, so the pistons rise one after another round the
    star. Each fires on every other turn, and with seven of them, firing every other
    cylinder (1-3-5-7-2-4-6) spaces the bangs evenly over two turns."""
    turned = _degrees(t)  # two turns of the crank per cycle
    cx, cy = RADIAL_CENTRE
    canvas = render.Canvas()
    a = math.radians(turned)
    pin = (cx + RADIAL_CRANK * math.sin(a), cy - RADIAL_CRANK * math.cos(a))
    for k, cycle in enumerate(radial_cycles(turned)):
        at = 360 * k / RADIAL_CYLINDERS  # clockwise from the top
        travel = piston_travel(cycle, RADIAL_CRANK, RADIAL_ROD)
        share = travel / (2 * RADIAL_CRANK)
        out = (math.sin(math.radians(at)), -math.cos(math.radians(at)))
        face = RADIAL_CRANK + RADIAL_ROD - travel  # the piston's distance out
        burning = OTTO.burning(cycle)
        if burning is None:
            gas = heat_colour(OTTO.fresh(cycle, share))
        elif burning < 1:
            gas = WHITE
        else:
            gas = heat_colour(OTTO.burnt(cycle, share))
        _line(canvas, pin, (cx + out[0] * (face - 0.5), cy + out[1] * (face - 0.5)), CRANK_COLOUR)
        _line(
            canvas,
            (cx + out[0] * (face + 1), cy + out[1] * (face + 1)),
            (cx + out[0] * (RADIAL_HEAD - 1), cy + out[1] * (RADIAL_HEAD - 1)),
            gas,
        )
        canvas.set(round(cx + out[0] * face), round(cy + out[1] * face), METAL)
        canvas.set(round(cx + out[0] * RADIAL_HEAD), round(cy + out[1] * RADIAL_HEAD), METAL)
    canvas.set(round(pin[0]), round(pin[1]), METAL)
    return canvas.grid()


# Jet engine ---------------------------------------------------------------------------
#
# A turbojet from the side, air flowing left to right through the ring between the
# casing and the shaft. Each piece of the duct gives, at its start and at its end,
# the casing's and the hub's half heights, the air's speed and its temperature in
# kelvin, changing smoothly in between. The air is squeezed by the compressor
# (slower, denser, hotter), heated by burning fuel, drives the turbine that turns
# the compressor, and leaves the nozzle fast: the Brayton cycle.

JET_AXIS = 9.5
JET = (  # from column, to column, (casing, hub, speed, kelvin) at each end
    (0, 3, (9.0, 0.0, 1.0, 290), (9.0, 1.0, 1.0, 290)),  # intake, round the spinner
    (3, 9, (9.0, 1.0, 1.0, 290), (7.5, 2.5, 0.5, 750)),  # compressor
    (9, 13, (8.0, 2.5, 0.5, 900), (8.0, 2.5, 0.6, 1900)),  # combustor
    (13, 16, (7.0, 2.5, 0.6, 1700), (6.5, 2.0, 1.0, 1100)),  # turbine
    (16, 20, (6.5, 2.0, 1.0, 1100), (5.0, 0.5, 2.0, 850)),  # nozzle
)
COMPRESSOR_BLADES = (4, 7)
TURBINE_BLADES = (14,)
BURNERS = (10,)  # where fuel is sprayed in and burns
JET_LANES = (0.2, 0.5, 0.8)  # across the ring, from the hub out
JET_SPACING = 3.0  # time between pieces of air in a lane
JET_SPIN = 4  # turns of the blades' pattern per loop


def _duct(x: float) -> tuple[float, float, float, float]:
    """The casing's and hub's half heights, the air's speed and its temperature at x."""
    for x0, x1, start, end in JET:
        if x < x1:
            f = max(0.0, (x - x0) / (x1 - x0))
            casing, hub, speed, kelvin = (a + (b - a) * f for a, b in zip(start, end, strict=True))
            return casing, hub, speed, kelvin
    return JET[-1][3]


@cache
def _jet_times() -> tuple[float, ...]:
    """How long the air takes to get from the intake to each tenth of a column."""
    times = [0.0]
    for i in range(SIZE * 10):
        times.append(times[-1] + 0.1 / _duct(i / 10 + 0.05)[2])
    return tuple(times)


def _jet_x(time: float) -> float:
    """Where air that came in `time` ago is."""
    return bisect.bisect_left(_jet_times(), time) / 10


def jet(t: float) -> curtain.Grid:
    """A jet engine: the compressor's blades squeeze the air (it slows, crowds and
    warms), fuel burns in it, and the hot gas spins the turbine, which drives the
    compressor through the shaft, before rushing out of the nozzle."""
    loop = t % LOOP / LOOP
    canvas = render.Canvas()
    for x in range(SIZE):
        casing, hub, _, _ = _duct(x)
        for side in (-1, 1):
            canvas.set(x, round(JET_AXIS + side * (casing + 0.5)), METAL)
        if hub >= 0.5:
            canvas.fill(x, math.floor(JET_AXIS), 1, 2, CRANK_COLOUR)  # the shaft
    spin = math.floor(loop * JET_SPIN * 3)
    for x in COMPRESSOR_BLADES + TURBINE_BLADES:
        casing, hub, _, _ = _duct(x)
        for side in (-1, 1):
            for r in range(round(hub), round(casing)):
                if (r + spin * side) % 3:
                    canvas.set(x, round(JET_AXIS + side * (r + 0.5)), CRANK_COLOUR)
    for i, x in enumerate(BURNERS):
        casing, hub, _, _ = _duct(x)
        for side in (-1, 1):
            for r in range(round(hub) + 1, round(casing) - 1):
                flicker = (r * 7 + i * 3 + math.floor(loop * 24) * 5) % 4
                colour = WHITE if flicker == 0 else FLAME if flicker < 3 else hue(30)
                canvas.set(x, round(JET_AXIS + side * (r + 0.5)), colour)
    # The air, as pieces in lanes, each lane offset so they don't line up.
    total = _jet_times()[-1]
    pieces = math.ceil(total / JET_SPACING)
    period = pieces * JET_SPACING
    for lane, share in enumerate(JET_LANES):
        for side in (-1, 1):
            offset = (lane * 2 + (side + 1) // 2) * JET_SPACING / 6
            for k in range(pieces):
                time = (loop * period + offset + k * JET_SPACING) % period
                if time >= total:
                    continue
                x = _jet_x(time)
                casing, hub, _, kelvin = _duct(x)
                y = JET_AXIS + side * (hub + share * (casing - hub))
                canvas.set(math.floor(x), round(y), heat_colour(kelvin))
    return canvas.grid()


# Stirling ---------------------------------------------------------------------------
#
# An alpha Stirling engine, upside down: two cylinders hang from one crankshaft, a
# quarter turn apart. A flame heats the left one's head and fins cool the right one's,
# and the same gas shuttles between them through a regenerator (a mesh that stores
# heat). Mostly hot, it expands and drives the pistons; mostly cold, it's easy to
# squeeze back. Nothing burns inside it.

STIRLING_SHAFT = 3  # the crankshaft's row
STIRLING_HEAD = 15  # the cylinders' heads, at the bottom
STIRLING_WALLS = ((2, 7), (12, 17))  # hot and cold
STIRLING_CRANK = 2.0
STIRLING_ROD = 6.0
STIRLING_FACE = 12  # the piston's face row at its closest to the head
PIPE_ROWS = (13, 14)
HOT_K, COLD_K = 1300, 300


def stirling(t: float) -> curtain.Grid:
    """A Stirling engine runs on heat from outside: the gas inside is pushed back and
    forth between a hot cylinder (left, over a flame) and a cold one (right, with
    fins), the hot piston a quarter turn ahead, so the gas expands while mostly hot
    and is squeezed while mostly cold. The difference turns the crankshaft."""
    turned = _degrees(t, 360)
    canvas = render.Canvas()
    travels = []
    for (left, right), lead in zip(STIRLING_WALLS, (0, -90), strict=True):
        angle = turned + lead
        travel = piston_travel(angle, STIRLING_CRANK, STIRLING_ROD)
        travels.append(travel)
        face = round(STIRLING_FACE - travel)
        centre = math.floor((left + right) / 2)
        pin = round(STIRLING_SHAFT + STIRLING_CRANK * math.cos(math.radians(angle)))
        canvas.fill(left + 1, face - 1, right - left - 1, 2, METAL)
        canvas.fill(centre, pin, 2, face - 1 - pin, CRANK_COLOUR)
        canvas.fill(
            centre, min(pin, STIRLING_SHAFT), 2, abs(pin - STIRLING_SHAFT) + 1, CRANK_COLOUR
        )
        canvas.fill(centre, pin, 2, 1, METAL)
        canvas.fill(left, STIRLING_HEAD, right - left + 1, 1, METAL)
        canvas.fill(left, STIRLING_SHAFT + 3, 1, STIRLING_HEAD - STIRLING_SHAFT - 3, METAL)
        canvas.fill(right, STIRLING_SHAFT + 3, 1, STIRLING_HEAD - STIRLING_SHAFT - 3, METAL)
    # The gas: hot on the left, cold on the right, warming and cooling through the
    # regenerator, and a little hotter all round when it's squeezed into less room.
    squeeze = (4 * STIRLING_CRANK + 2) / (sum(travels) + 2)
    for (left, right), travel, kelvin in zip(STIRLING_WALLS, travels, (HOT_K, COLD_K), strict=True):
        face = round(STIRLING_FACE - travel)
        gas = heat_colour(kelvin * squeeze**SQUEEZE)
        canvas.fill(left + 1, face + 1, right - left - 1, STIRLING_HEAD - face - 1, gas)
    inner = range(STIRLING_WALLS[0][1], STIRLING_WALLS[1][0] + 1)
    flow = math.floor(turned / 360 * 3 * FLOW_DOTS)
    to_cold = math.sin(math.radians(turned)) > 0  # the hot piston is pushing gas out
    for x in inner:
        share = (x - inner.start) / (len(inner) - 1)
        gas = heat_colour((HOT_K + (COLD_K - HOT_K) * share) * squeeze**SQUEEZE)
        for y in PIPE_ROWS:
            moving = y == PIPE_ROWS[0] and (x - flow if to_cold else x + flow) % FLOW_DOTS == 0
            mesh = x in (inner.start + 2, inner.stop - 3) and (x + y) % 2 == 0
            canvas.set(x, y, WHITE if mesh or moving else gas)
        canvas.set(x, PIPE_ROWS[0] - 1, METAL)
    # The flame under the hot head, fins on the cold one, and the flywheel.
    left, right = STIRLING_WALLS[0]
    flicker_step = math.floor(turned / 360 * 16)
    for x in range(left + 1, right):
        height = 1 + (x * 5 + flicker_step * 7) % 3
        for y in range(SIZE - height, SIZE):
            canvas.set(x, y, FLAME if y > SIZE - height else hue(25))
    for x in range(STIRLING_WALLS[1][0] + 1, STIRLING_WALLS[1][1], 2):
        canvas.fill(x, STIRLING_HEAD + 1, 1, SIZE, hue(185))
    canvas.fill(STIRLING_WALLS[0][0], STIRLING_SHAFT, STIRLING_WALLS[1][1] - 1, 1, CRANK_COLOUR)
    wheel = (9.5, STIRLING_SHAFT)
    canvas.ring(*wheel, 2.5, METAL)
    a = math.radians(turned)
    spoke = (wheel[0] + 2.5 * math.sin(a), wheel[1] - 2.5 * math.cos(a))
    _line(canvas, wheel, spoke, CRANK_COLOUR)
    return canvas.grid()


# Steam engine -------------------------------------------------------------------------
#
# A double-acting steam engine on its side: steam pushes the piston both ways in
# turn. A slide valve in the steam chest above, driven a quarter turn ahead of the
# crank, lets live steam into one end of the cylinder while it opens the other end
# to the exhaust. It shuts off the steam partway through the stroke (the cut-off),
# and the steam does the rest of the work expanding.

STEAM_ROWS = (6, 11)  # the cylinder's inside, top and bottom
STEAM_ENDS = (0, 10)  # its end covers
STEAM_CRANK = 2.5
STEAM_ROD = 4.0  # the connecting rod, crosshead to crank pin
PISTON_ROD = 8.0  # piston to crosshead
FLYWHEEL = (17.0, 8.5)
CUT_OFF = 110  # crank degrees after dead centre that the valve shuts off the steam
RELEASE = 170  # when it opens that end to the exhaust
LIVE_STEAM, EXHAUST_STEAM = hue(15), hue(215)
VALVE_TRAVEL = 1.6
STEAM_DROP = 3  # rows the whole engine is moved down, to sit in the middle


def _steam_end(angle: float) -> RGB:
    """The colour of the steam in one end of the cylinder, `angle` crank degrees after
    the piston was at that end: live steam coming in, expanding (cooling through
    magenta) after the cut-off, then exhaust."""
    angle %= 360
    if angle < CUT_OFF:
        return LIVE_STEAM
    if angle < RELEASE:
        return hue(15 - 45 * (angle - CUT_OFF) / (RELEASE - CUT_OFF))
    return EXHAUST_STEAM


def steam(t: float) -> curtain.Grid:
    """A double-acting steam engine: live steam (orange) from the chest above pushes
    the piston one way and then the other. The slide valve, a quarter turn ahead of
    the crank, lets steam into one end while the other end's spent steam (blue)
    escapes; it shuts the steam off early and the steam expands for the rest of the
    stroke, cooling as it gives up its energy."""
    angle = _degrees(t, 360)
    a = math.radians(angle)
    canvas = render.Canvas()
    cx, cy = FLYWHEEL
    reach = STEAM_CRANK * math.cos(a) + math.sqrt(STEAM_ROD**2 - (STEAM_CRANK * math.sin(a)) ** 2)
    crosshead = cx - reach
    piston = round(crosshead - PISTON_ROD)
    top, bottom = STEAM_ROWS
    left, right = STEAM_ENDS
    canvas.fill(left + 1, top, piston - left - 1, bottom - top + 1, _steam_end(angle))
    canvas.fill(piston + 1, top, right - piston - 1, bottom - top + 1, _steam_end(angle + 180))
    canvas.fill(piston, top, 1, bottom - top + 1, METAL)
    for y in (top - 1, bottom + 1):
        canvas.fill(left, y, right - left + 1, 1, METAL)
    canvas.fill(left, top, 1, bottom - top + 1, METAL)
    canvas.fill(right, top, 1, bottom - top + 1, METAL)
    # Piston rod through the gland, the crosshead on its guides, rod and crank.
    canvas.fill(piston + 1, 8, round(crosshead) - piston - 1, 2, CRANK_COLOUR)
    canvas.fill(round(crosshead) - 1, 8, 2, 2, METAL)
    for x in range(right + 1, 16):
        canvas.set(x, 7, hue(230))
        canvas.set(x, 10, hue(230))
    canvas.ring(cx, cy, STEAM_CRANK, METAL)
    pin = (cx - STEAM_CRANK * math.cos(a), cy - STEAM_CRANK * math.sin(a))
    canvas.line((crosshead, cy), pin, CRANK_COLOUR)
    canvas.line((cx, cy), pin, METAL)
    # The steam chest: live steam all round the valve, which covers the port face
    # and links one port to the exhaust under its hollow middle.
    canvas.fill(left + 1, 1, right - left - 1, top - 2, LIVE_STEAM)
    canvas.fill(left, 0, right - left + 1, 1, METAL)
    canvas.fill(left, 0, 1, top - 1, METAL)
    canvas.fill(right, 0, 1, top - 1, METAL)
    valve = 5 + VALVE_TRAVEL * math.sin(a + math.radians(30))  # ahead of the crank
    v = round(valve)
    canvas.fill(v - 2, 2, 5, 3, METAL)
    canvas.set(v, 3, EXHAUST_STEAM)
    canvas.set(v, 4, EXHAUST_STEAM)
    for port, end_angle in ((2, angle), (8, angle + 180)):
        if not v - 2 <= port <= v + 2:
            canvas.set(port, top - 1, _steam_end(end_angle))  # open
    canvas.fill(v, 0, 1, 2, EXHAUST_STEAM)  # the exhaust pipe out of the valve
    grid = canvas.grid()
    return [[OFF] * SIZE for _ in range(STEAM_DROP)] + grid[: SIZE - STEAM_DROP]


# Rocket --------------------------------------------------------------------------------
#
# A rocket engine's nozzle (de Laval's): the hot gas from the combustion chamber
# speeds up as the nozzle narrows, reaches the speed of sound exactly at the throat,
# and then, unlike in a garden hose, speeds up further as the nozzle widens again,
# cooling as it goes. Leaving it, the jet shows bright shock diamonds.

NOZZLE = (  # (row, half width) down the engine; straight between them
    (0, 5.5), (7, 5.5), (11, 1.2), (12, 1.2), (16, 4.8),
)  # fmt: skip
NOZZLE_SPEED = ((0, 0.25), (7, 0.35), (11.5, 1.0), (16, 2.2), (20, 2.6))  # Mach number by row
NOZZLE_HEAT = ((0, 3300), (7, 3200), (11.5, 2900), (16, 1600), (20, 1500))  # kelvin by row
NOZZLE_LANES = (-0.7, -0.25, 0.25, 0.7)  # across the nozzle, as shares of its half width
NOZZLE_SPACING = 2.5
ROCKET_AXIS = 9.5


def _along(table: tuple[tuple[float, float], ...], row: float) -> float:
    """A value from a (row, value) table, straight between the rows given."""
    for (r0, v0), (r1, v1) in zip(table, table[1:], strict=False):
        if row <= r1:
            return v0 + (v1 - v0) * max(row - r0, 0) / (r1 - r0)
    return table[-1][1]


@cache
def _rocket_times() -> tuple[float, ...]:
    """How long the gas takes from the injectors to each tenth of a row."""
    times = [0.0]
    for i in range(SIZE * 10):
        times.append(times[-1] + 0.1 / _along(NOZZLE_SPEED, i / 10 + 0.05))
    return tuple(times)


def rocket(t: float) -> curtain.Grid:
    """A rocket engine: hot gas from the combustion chamber (top) speeds up through
    the narrowing nozzle to the speed of sound at the throat, then, unlike water in a
    hose, faster still as the nozzle widens, cooling as it expands. The jet leaving
    it shows bright shock diamonds."""
    share = t % LOOP / LOOP
    canvas = render.Canvas()
    exit_row = NOZZLE[-1][0]
    # The chamber burning.
    flicker = math.floor(share * 48)
    for y in range(1, NOZZLE[1][0] + 1):
        for x in range(round(ROCKET_AXIS - 5), round(ROCKET_AXIS + 5)):
            if hash((x, y, flicker)) % 13 < 3:  # scattered (ints hash the same every run)
                canvas.set(x, y, FLAME if (x + y + flicker) % 2 else WHITE)
    # The gas, in lanes, coloured by its temperature.
    times = _rocket_times()
    total = times[-1]
    pieces = math.ceil(total / NOZZLE_SPACING)
    period = pieces * NOZZLE_SPACING
    for lane, across in enumerate(NOZZLE_LANES):
        offset = lane * NOZZLE_SPACING / len(NOZZLE_LANES)
        for k in range(pieces):
            time = (share * period + offset + k * NOZZLE_SPACING) % period
            if time >= total:
                continue
            row = bisect.bisect_left(times, time) / 10
            if not NOZZLE[1][0] <= row <= exit_row + 1:
                continue  # in the chamber the slow gas would crowd into solid lines
            width = _along(NOZZLE, min(row, exit_row))
            x = ROCKET_AXIS + across * width
            canvas.set(round(x), math.floor(row), heat_colour(_along(NOZZLE_HEAT, row)))
    # Shock diamonds in the jet: bright knots that shimmer.
    for i, y in enumerate((exit_row + 1, exit_row + 3)):
        if y < SIZE:
            shimmer = (flicker + i) % 3
            colour = WHITE if shimmer else FLAME
            canvas.fill(round(ROCKET_AXIS) - 1, y, 2, 1, colour)
            canvas.set(round(ROCKET_AXIS) - 2 + i, y + 1, heat_colour(1800))
            canvas.set(round(ROCKET_AXIS) + 1 - i, y + 1, heat_colour(1800))
    # The walls, and the injector plate on top.
    canvas.fill(round(ROCKET_AXIS - 6), 0, 12, 1, METAL)
    for y in range(exit_row + 1):
        width = _along(NOZZLE, y)
        canvas.set(math.floor(ROCKET_AXIS - width - 0.5), y, METAL)
        canvas.set(math.ceil(ROCKET_AXIS + width + 0.5), y, METAL)
    return canvas.grid()


# Twins ---------------------------------------------------------------------------------
#
# Two cylinders, two ways. A boxer lays them flat, opposite each other, on crank pins
# half a turn apart: the pistons punch out and in together, so their shakes cancel,
# and they fire evenly, once every turn. A V-twin puts them in a narrow V on one
# shared pin: compact, but with a 45 degree V the bangs come 405 and then 315 degrees
# apart, the uneven beat of a big motorbike. A strip along the edge shows the beat.


@dataclass(frozen=True)
class Twin:
    cylinders: tuple[tuple[float, float], ...]  # each one's (axis, crank pin) in
    # degrees clockwise from straight up
    centre: tuple[float, float]  # the crank's
    rod: float
    head: float  # how far the cylinder heads are from the crank's centre
    bore: float  # half the cylinders' width
    beat_row: int  # the top row of the strip that shows the beat


BOXER = Twin(((270.0, 0.0), (90.0, 180.0)), (9.5, 8.5), 3.5, 9.0, 2.6, 17)
V_TWIN = Twin(((-22.5, 0.0), (22.5, 0.0)), (9.5, 16.5), 7.0, 14.5, 1.6, 0)
TWIN_CRANK = 2.0
BEAT_SPAN = 1440  # crank degrees across the strip: two cycles
BEAT_COLOURS = (hue(55), hue(320))  # a bang of the first cylinder, then the second


def twin_cycles(engine: Twin, degrees: float) -> list[float]:
    """How far through its cycle each cylinder is with the crank turned `degrees`
    clockwise from straight up. Each cylinder's piston follows the crank's angle
    from its own axis; the second fires on the first top dead centre it reaches
    a turn or more after the first fired."""
    (axis0, pin0), *rest = engine.cylinders
    first = degrees + pin0 - axis0
    cycles = [first % 720]
    for axis, pin in rest:
        behind = (first - (degrees + pin - axis)) % 360  # degrees behind the first
        cycles.append((first - behind - 360) % 720)
    return cycles


def _bangs(engine: Twin, degrees: float) -> list[tuple[float, int]]:
    """Each bang in the last BEAT_SPAN degrees: (degrees ago, cylinder)."""
    bangs = []
    for k, cycle in enumerate(twin_cycles(engine, degrees)):
        ago = (cycle - OTTO.ignition) % 720
        while ago < BEAT_SPAN:
            bangs.append((ago, k))
            ago += 720
    return bangs


def _slab(
    canvas: render.Canvas,
    origin: tuple[float, float],
    axis: float,
    span: tuple[float, float],
    half_width: float,
    colour: RGB,
) -> None:
    """Fill the pixels whose centres lie within `half_width` of the line from
    `origin` at `axis` degrees clockwise from up, `span` (near, far) along it."""
    dx, dy = math.sin(math.radians(axis)), -math.cos(math.radians(axis))
    for y in range(SIZE):
        for x in range(SIZE):
            along = (x - origin[0]) * dx + (y - origin[1]) * dy
            across = (x - origin[0]) * dy - (y - origin[1]) * dx
            if span[0] <= along <= span[1] and abs(across) <= half_width:
                canvas.set(x, y, colour)


def _twin(t: float, engine: Twin) -> curtain.Grid:
    degrees = _degrees(t)
    cx, cy = engine.centre
    canvas = render.Canvas()
    for ago, k in _bangs(engine, degrees):
        x = math.floor(SIZE - 1 - ago / BEAT_SPAN * SIZE)
        canvas.fill(x, engine.beat_row, 1, 2, BEAT_COLOURS[k])
    canvas.ring(cx, cy, TWIN_CRANK, CRANK_COLOUR)
    lowest = engine.rod - TWIN_CRANK  # the wrist pin's distance out at the bottom
    for (axis, pin), cycle in zip(engine.cylinders, twin_cycles(engine, degrees), strict=True):
        travel = piston_travel(cycle, TWIN_CRANK, engine.rod)
        share = travel / (2 * TWIN_CRANK)
        wrist = TWIN_CRANK + engine.rod - travel
        burning = OTTO.burning(cycle)
        if burning is None:
            gas = heat_colour(OTTO.fresh(cycle, share))
        elif burning < 1:
            gas = FLAME if burning > 0.15 else WHITE
        else:
            gas = heat_colour(OTTO.burnt(cycle, share))
        inside = engine.bore - 0.6
        _slab(canvas, (cx, cy), axis, (wrist + 1.5, engine.head - 1), inside, gas)
        _slab(canvas, (cx, cy), axis, (wrist - 0.5, wrist + 1.4), inside, METAL)
        _slab(canvas, (cx, cy), axis, (engine.head - 1, engine.head), engine.bore, METAL)
        a = math.radians(axis)
        out, side = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
        for s in (-engine.bore, engine.bore):  # the walls, from above the piston's lowest
            ends = [
                (cx + d * out[0] + s * side[0], cy + d * out[1] + s * side[1])
                for d in (lowest + 1.5, engine.head)
            ]
            canvas.line(ends[0], ends[1], METAL)
        p = math.radians(degrees + pin)
        crank_pin = (cx + TWIN_CRANK * math.sin(p), cy - TWIN_CRANK * math.cos(p))
        canvas.line(crank_pin, (cx + wrist * out[0], cy + wrist * out[1]), CRANK_COLOUR)
    return canvas.grid()


def boxer(t: float) -> curtain.Grid:
    """A boxer twin seen along its crankshaft: two cylinders lying flat, opposite
    each other, on crank pins half a turn apart. The pistons move out and in
    together, so their shaking cancels, and they fire evenly, a turn apart: the
    strip at the bottom shows the beat."""
    return _twin(t, BOXER)


def v_twin(t: float) -> curtain.Grid:
    """A 45 degree V-twin: two cylinders in a narrow V sharing one crank pin. The
    second reaches the top 45 degrees after the first, so the bangs come 405 and
    then 315 degrees apart: the uneven beat shown in the strip along the top."""
    return _twin(t, V_TWIN)
