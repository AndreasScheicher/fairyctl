"""currents: the ocean's surface currents."""

import itertools
import random
from datetime import UTC, datetime

import pytest

from fairyctl.render import WHITE
from fairyctl.scenes import currents, earthview
from fairyctl.scenes.knobs import Settings
from fairyctl.web import FetchError


def reply(speed=1.8, direction=270):
    """Every sea pixel flowing the same way (km/h, towards), two hours."""
    hourly = {"ocean_current_velocity": [speed, speed],
              "ocean_current_direction": [direction, direction]}  # fmt: skip
    return [{"hourly": hourly} for _ in currents.SEA]


def test_the_flow_is_averaged_and_points_where_the_water_goes():
    data = currents.parse_currents(reply())
    east, north = data.flow[currents.SEA[0]]
    assert east == pytest.approx(-0.5) and north == pytest.approx(0, abs=1e-9)
    land = next(i for i in range(len(data.flow)) if i not in currents.SEA)
    assert data.flow[land] == (0.0, 0.0)
    with pytest.raises(FetchError):
        currents.parse_currents(reply()[:3])


def test_the_land_is_green_and_particles_drift_at_sea_with_tails():
    data = currents.parse_currents(reply())
    clock = lambda: datetime(2026, 12, 3, tzinfo=UTC)  # noqa: E731
    flat = Settings(flat=1)
    grids = list(
        itertools.islice(currents.currents(None, clock, lambda: data, random.Random(1), flat), 40)
    )
    view = earthview.flat()
    for spot in view.spots:
        if spot.kind != ".":
            assert grids[-1][spot.y][spot.x] in (currents.LAND, WHITE, currents.TAIL_COLOUR)
    assert any(WHITE in row for row in grids[-1])
    assert any(currents.TAIL_COLOUR in row for row in grids[-1])


def test_faster_water_is_shaded_from_deep_blue_towards_cyan():
    shades = [currents.speed_colour(v / 100) for v in range(0, 60, 5)]
    assert shades[0] == currents.render.hue(currents.SPEED_HUES[0])
    assert shades[-1] == currents.render.hue(currents.SPEED_HUES[1])
    assert len(set(shades)) >= 8
