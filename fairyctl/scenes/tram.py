"""Next departures from OVapi (Dutch open public transport data), drawn as one picture.

Layout on the 20x20 curtain:

    rows 0-7    line badge             | minutes to the next departure, big
    rows 9-13   line of the second one | its minutes
    rows 15-19  line of the third one  | its minutes

OVapi's HTTPS certificate does not match its host name, so it is fetched over
plain HTTP. The data is public timetable information.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fairyctl import render
from fairyctl.render import BIG, OFF, SMALL, WHITE, Canvas
from fairyctl.web import FetchError, fetch_json

API_URL = "http://v0.ovapi.nl/tpc/{stop}"
BADGE_MIN_WIDTH = 8
BADGE_HEIGHT = 7  # as tall as the big digits next to it


@dataclass(frozen=True)
class Departure:
    line: str
    destination: str
    time: datetime  # local time, as published

    def minutes(self, now: datetime) -> int:
        return int((self.time - now).total_seconds() // 60)


def parse(data: dict[str, Any], stop: str) -> list[Departure]:
    """All departures for a timing point code, soonest first."""
    try:
        passes = data[stop]["Passes"].values()
        departures = [
            Departure(
                line=str(p["LinePublicNumber"]),
                destination=str(p["DestinationName50"]),
                time=datetime.fromisoformat(p["ExpectedDepartureTime"]),
            )
            for p in passes
        ]
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise FetchError(f"unexpected departure data: {exc!r}") from None
    return sorted(departures, key=lambda d: d.time)


def fetch(stop: str) -> list[Departure]:
    return parse(fetch_json(API_URL.format(stop=stop)), stop)


def upcoming(departures: list[Departure], now: datetime, count: int = 3) -> list[Departure]:
    return [d for d in departures if d.minutes(now) >= 0][:count]


# Drawing -----------------------------------------------------------------------------


def line_colour(line: str) -> render.RGB:
    """A stable colour per line number, so each line always looks the same."""
    return render.hue(zlib.crc32(line.encode()) % 360)


def minutes_text(minutes: int) -> str:
    return f"{minutes}'" if minutes < 100 else "--"


def picture(departures: list[Departure], now: datetime) -> list[list[render.RGB]]:
    canvas = Canvas()
    soon = upcoming(departures, now)
    if not soon:
        canvas.text_right(19, 0, "--", WHITE, BIG)
        return canvas.grid()

    first = soon[0]
    colour = line_colour(first.line)
    badge_width = max(BADGE_MIN_WIDTH, SMALL.width(first.line) + 2)
    canvas.fill(0, 0, badge_width, BADGE_HEIGHT, colour)
    canvas.text((badge_width - SMALL.width(first.line)) // 2, 1, first.line, OFF)
    canvas.text_right(19, 0, minutes_text(first.minutes(now)), WHITE, BIG)

    for row, departure in zip((9, 15), soon[1:], strict=False):  # up to two more
        canvas.text(0, row, departure.line, line_colour(departure.line))
        canvas.text_right(19, row, minutes_text(departure.minutes(now)), WHITE)
    return canvas.grid()
