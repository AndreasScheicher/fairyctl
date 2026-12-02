"""Daylight at home: today's arc of the Sun, and how the days lengthen through the
year (from 21 December they grow again).

The Sun's position is the almanac formula in daynight; sunrise and sunset are when
its middle is 0.833 degrees below the horizon, the usual allowance for refraction
and the Sun's size.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import WHITE, hue, ramp
from fairyctl.scenes import daynight

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Point = daynight.Point

GREENWICH = (51.48, 0.0)  # used until home is set
RISE_ALTITUDE = -0.833
ARC_HORIZON = 8  # the row of the horizon under today's arc
ARC_TOP = 1  # the row the Sun reaches at 90 degrees
HORIZON = hue(130)
CHART_TOP, CHART_BOTTOM = 10, SIZE - 1
SWITCH = 80  # frames each, the year's chart and today's hours
FPS = 4
GROWING, SHRINKING = hue(120), hue(0)


def altitude(home: Point, when: datetime) -> float:
    return daynight.sun_altitude(home, daynight.sun_position(when.astimezone(UTC)))


@functools.lru_cache(maxsize=1024)
def day_length(home: Point, day: date, zone: tzinfo) -> float:
    """Hours from sunrise to sunset on `day` at home: 0 in polar night, 24 in the
    midnight sun. Found from the Sun's altitude every 10 minutes, the crossings
    placed between samples by straight lines."""
    start = datetime.combine(day, time(), zone)
    step = timedelta(minutes=10)
    samples = [altitude(home, start + step * k) - RISE_ALTITUDE for k in range(145)]
    hours = 0.0
    for a, b in zip(samples, samples[1:], strict=False):
        if a >= 0 and b >= 0:
            hours += 1 / 6
        elif a >= 0 or b >= 0:
            hours += max(a, b) / abs(a - b) / 6  # the part above the line
    return hours


def arc_row(degrees: float) -> int:
    return round(ARC_HORIZON - degrees / 90 * (ARC_HORIZON - ARC_TOP) * 1.6)


def daylight(home: Point | None, now: Callable[[], datetime]) -> Frames:
    """Above, today's path of the Sun from midnight to midnight (a column every
    72 minutes), orange low and yellow high, and the Sun now in white; the horizon
    is green. Below, in turn: the year's day lengths as bars (short days blue,
    long ones yellow, today's top white), and today's hours of daylight with the
    minutes gained (green) or lost (red) since yesterday."""
    place = home or GREENWICH
    frame = 0
    while True:
        when = now()
        zone = when.tzinfo or UTC
        today = when.date()
        canvas = render.Canvas()
        for x in range(SIZE):
            canvas.set(x, ARC_HORIZON + 1, HORIZON)
        midnight = datetime.combine(today, time(), zone)
        for x in range(SIZE):
            moment = midnight + timedelta(minutes=72 * (x + 0.5))
            up = altitude(place, moment)
            if up > RISE_ALTITUDE:
                canvas.set(x, arc_row(max(up, 0)), ramp(15, 58, up / 40))
        hours = (when - midnight).total_seconds() / 3600
        up = altitude(place, when)
        if up > RISE_ALTITUDE:
            canvas.set(min(SIZE - 1, int(hours / 1.2)), arc_row(max(up, 0)), WHITE)
        if frame // SWITCH % 2 == 0:
            _year(canvas, place, today, zone)
        else:
            _hours(canvas, place, today, zone)
        yield canvas.grid()
        frame += 1


def _year(canvas: render.Canvas, place: Point, today: date, zone: tzinfo) -> None:
    """Bars of day length through the year, a column for every 18 or so days."""
    year = today.year
    days = [date(year, 1, 1) + timedelta(days=round(365 * (x + 0.5) / SIZE)) for x in range(SIZE)]
    lengths = [day_length(place, day, zone) for day in days]
    short, long = min(lengths), max(lengths)
    span = max(long - short, 1e-6)
    rows = CHART_BOTTOM - CHART_TOP
    now_column = min(SIZE - 1, (today.timetuple().tm_yday - 1) * SIZE // 365)
    for x, hours in enumerate(lengths):
        share = (hours - short) / span
        height = 1 + round(share * rows)
        colour = ramp(230, 55, share)
        for y in range(CHART_BOTTOM - height + 1, CHART_BOTTOM + 1):
            canvas.set(x, y, colour)
        if x == now_column:
            canvas.set(x, CHART_BOTTOM - height + 1, WHITE)


def _hours(canvas: render.Canvas, place: Point, today: date, zone: tzinfo) -> None:
    """Today's daylight as h:mm, and the minutes gained or lost since yesterday."""
    hours = day_length(place, today, zone)
    change = round((hours - day_length(place, today - timedelta(days=1), zone)) * 60)
    whole = int(hours)
    minutes = round((hours - whole) * 60)
    if minutes == 60:
        whole, minutes = whole + 1, 0
    text = f"{whole}:{minutes:02d}"
    canvas.text((SIZE - render.SMALL.width(text)) // 2 + 1, CHART_TOP, text, hue(50))
    sign = "+" if change > 0 else "-" if change < 0 else ""
    delta = f"{sign}{abs(change)}"
    colour = GROWING if change > 0 else SHRINKING if change < 0 else WHITE
    canvas.text((SIZE - render.SMALL.width(delta)) // 2 + 1, CHART_TOP + 5, delta, colour)
