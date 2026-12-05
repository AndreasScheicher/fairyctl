"""The Earth now: one big globe turning east, lit by the Sun where it is now, with
the live layers in turn: the cities' lights, the clouds, rain and snow, the winds
and the space station with its path.

The globe keeps turning through every change of layer, so it never jumps: a new
layer sweeps in from west to east, the way the Earth turns. A small icon in the
top-left corner, out in space, says which layer is showing. Layers whose data
hasn't come yet are left out of the round. The `layer` knob holds one.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from datetime import datetime

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RED, WHITE, hue
from fairyctl.scenes import daynight, earthview, globe, satellites
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]
Point = daynight.Point

FPS = 10
HOLD = 150  # frames each layer shows: 15 s
WIPE = 12  # frames a new layer takes to sweep across the globe
STATION_TIME = satellites.SPEED  # seconds of orbit a frame: once round in 18 s

# Each layer: its icon (3 x 3, in the top-left corner) and the icon's colour.
ICONS = {
    "lights": (("yy.", "y..", "yy."), hue(50)),  # the Moon: night
    "clouds": ((".ww", "www", "..."), WHITE),
    "rain": (("c.c", "...", ".c."), globe.RAIN),
    "wind": (("ttt", "...", "tt."), globe.WIND),
    "iss": (("r.r", "rrr", "r.r"), RED),  # the station: solar panels either side
}
LAYERS = tuple(ICONS)
WEATHER_LAYERS = {"clouds", "rain", "wind"}  # from the world's weather
KNOBS = (
    Knob(
        "layer",
        "Layer",
        0,
        len(LAYERS) - 1,
        1,
        hint="Hold one: 0 city lights, 1 clouds, 2 rain and snow, 3 winds, 4 the space station.",
        auto="takes each in turn",
    ),
    *earthview.VIEW_KNOBS,
)


def lit(view: earthview.View, sun: Point) -> curtain.Grid:
    """The Earth in its day colours where the Sun is up, its night ones elsewhere."""
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for spot in view.spots:
        day = daynight.sun_altitude((spot.lat, spot.lon), sun) > 0
        grid[spot.y][spot.x] = daynight.DAY[spot.kind] if day else daynight.night_colour(spot.kind)
    return grid


def draw(
    layer: str,
    view: earthview.View,
    when: float,
    sun: Point,
    world: globe.Globe | None,
    orbits: tuple[satellites.Orbit, ...],
    wind: earthview.Drift,
    frame: int,
) -> curtain.Grid:
    """One layer over the lit Earth, `frame` frames into it (the station moves on
    from where it was at `when`)."""
    grid = lit(view, sun)
    if layer == "lights":
        for city in daynight.CITIES:
            spot = view.pixel(*city)
            if spot and daynight.sun_altitude(city, sun) < 0:
                grid[spot[1]][spot[0]] = daynight.CITY_LIGHTS
    elif layer == "iss":
        found = satellites.station(orbits)
        if found:
            moment = when + frame * STATION_TIME
            for point in satellites.path(found, moment):
                spot = view.above(point)
                if spot:
                    grid[spot[1]][spot[0]] = WHITE
            spot = view.above(satellites.position(found, moment))
            if spot and frame % 6 < 3:
                grid[spot[1]][spot[0]] = RED
    elif world is not None:
        sample = earthview.sample
        cloud = globe.smoothed(world.field("cloud", when))
        rain = world.field("rain", when)
        temperature = world.field("temperature", when)  # rain or snow
        for spot in view.spots:
            lat, lon = spot.lat, spot.lon
            colour = None
            if layer == "clouds":
                colour = globe.cloud_colour(sample(cloud, lat, lon))
            elif layer == "rain" and sample(rain, lat, lon) >= globe.WET:
                cold = sample(temperature, lat, lon) <= 0
                colour = globe.SNOW if cold else globe.RAIN
            if colour is not None:
                grid[spot.y][spot.x] = colour
        if layer == "wind":
            wind.step(world.flow("wind", when))
            wind.draw(grid, view, globe.WIND)
    return grid


def icon(grid: curtain.Grid, layer: str) -> None:
    """The layer's icon in the top-left corner, which is space beside the big globe."""
    rows, colour = ICONS[layer]
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            grid[y][x] = colour if c != "." else OFF


def earth_now(
    home: Point | None,
    now: Callable[[], datetime],
    world_weather: Callable[[], globe.Globe | None],
    orbits: Callable[[], tuple[satellites.Orbit, ...] | None],
    rng: random.Random,
    knobs: Settings,
) -> Frames:
    """The Earth now with its live layers in turn, on a globe that never stops
    turning east (see the module's notes)."""
    turning = earthview.Turning(home[1] if home else 0.0, earthview.LARGE)
    wind = earthview.Drift(globe.WIND_PARTICLES, globe.WIND_TIME, rng)
    layer, previous = LAYERS[0], None
    shown = wiped = 0  # frames the layer has shown, and since it began to sweep in
    started = now().timestamp()  # when the layer began
    while True:
        clock = now()
        when = clock.timestamp()
        world, known = world_weather(), orbits() or ()
        ready = [
            name
            for name in LAYERS
            if (name not in WEATHER_LAYERS or world is not None)
            and (name != "iss" or satellites.station(known))
        ]
        held = knobs("layer", LAYERS.index(layer))
        if "layer" in knobs.chosen:
            wanted = LAYERS[int(held)]
        elif shown >= HOLD:
            wanted = ready[(ready.index(layer) + 1) % len(ready)] if layer in ready else ready[0]
        else:
            wanted = layer if layer in ready else ready[0]
        if wanted != layer:
            layer, previous, shown, wiped = wanted, layer, 0, 0
            started = when
        view = turning.view(knobs)
        sun = daynight.sun_position(clock)
        start = started if layer == "iss" else when
        grid = draw(layer, view, start, sun, world, known, wind, shown)
        if previous is not None and wiped < WIPE:
            # The new layer sweeps in from the west: the columns it hasn't reached yet
            # still show the old one, on the same globe.
            old = draw(previous, view, when, sun, world, known, wind, shown)
            edge = (wiped + 1) / WIPE * SIZE
            for y in range(SIZE):
                for x in range(SIZE):
                    if x >= edge:
                        grid[y][x] = old[y][x]
            wiped += 1
        icon(grid, layer)
        shown += 1
        yield grid
