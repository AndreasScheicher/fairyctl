"""Departure parsing and drawing, with made-up OVapi data."""

from datetime import datetime, timedelta

import pytest

from fairyctl import render
from fairyctl.scenes import tram
from fairyctl.web import FetchError

STOP = "30001234"
NOW = datetime(2026, 1, 15, 8, 0, 0)


def ovapi(*departures):
    passes = {
        f"pass_{i}": {
            "LinePublicNumber": line,
            "DestinationName50": "Centrum",
            "ExpectedDepartureTime": time,
            "TransportType": "TRAM",
        }
        for i, (line, time) in enumerate(departures)
    }
    return {STOP: {"Passes": passes, "Stop": {"TimingPointName": "Teststraat"}}}


def test_parse_sorts_by_time():
    data = ovapi(("3", "2026-01-15T08:20:00"), ("3", "2026-01-15T08:05:30"))
    departures = tram.parse(data, STOP)
    assert [d.time for d in departures] == [
        datetime(2026, 1, 15, 8, 5, 30),
        datetime(2026, 1, 15, 8, 20, 0),
    ]
    assert departures[0].line == "3"
    assert departures[0].destination == "Centrum"


def test_parse_rejects_unexpected_data():
    with pytest.raises(FetchError):
        tram.parse({"other": {}}, STOP)


def test_minutes_round_down():
    departure = tram.Departure("3", "Centrum", NOW + timedelta(minutes=4, seconds=59))
    assert departure.minutes(NOW) == 4


def test_upcoming_skips_departed_trams():
    departures = [
        tram.Departure("3", "Centrum", NOW + timedelta(minutes=m)) for m in (-1, 0, 5, 10, 15)
    ]
    assert [d.minutes(NOW) for d in tram.upcoming(departures, NOW)] == [0, 5, 10]


def test_line_colour_is_stable():
    assert tram.line_colour("6") == tram.line_colour("6")
    assert tram.line_colour("6") != tram.line_colour("9")


@pytest.mark.parametrize(("minutes", "text"), [(0, "0'"), (12, "12'"), (99, "99'"), (100, "--")])
def test_minutes_text(minutes, text):
    assert tram.minutes_text(minutes) == text


def test_picture_layout():
    departures = [tram.Departure("3", "Centrum", NOW + timedelta(minutes=m)) for m in (4, 19, 34)]
    grid = tram.picture(departures, NOW)
    colour = tram.line_colour("3")
    assert grid[0][0] == colour  # the badge
    assert grid[1][3] == render.OFF  # the line number is cut out of it
    assert all(
        grid[y][x] in (render.OFF, render.WHITE) for y in range(9, 20) for x in range(10, 20)
    )
    assert grid[9][0] == colour  # the second departure's line number


def test_picture_without_departures():
    grid = tram.picture([], NOW)
    assert any(rgb != render.OFF for row in grid for rgb in row)


def test_picture_with_a_two_digit_line_widens_the_badge():
    grid = tram.picture([tram.Departure("17", "Centrum", NOW + timedelta(minutes=3))], NOW)
    colour = tram.line_colour("17")
    assert grid[0][8] == colour
