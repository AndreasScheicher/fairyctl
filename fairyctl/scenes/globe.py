"""The whole Earth's weather from yesterday to tomorrow, on the day-and-night map,
with layers to switch on and off: clouds, rain and snow, temperature, the winds at
the ground and the jet stream.

Open-Meteo answers for many places in one request: here the centre of every map
pixel, 280 places, hourly from 24 hours ago to 24 hours ahead (models' analyses
behind, forecasts ahead). A request counts as 280 calls against its free limits,
so the scene fetches every few hours and plays the 48 hours from what it has.

By default the scene is a timelapse, 10 minutes a frame, with a clock and a bar
below the map: yesterday on the left, tomorrow on the right, now in yellow. The
`hour` knob holds it at a moment instead: 0 is the weather now, following the clock.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import daynight, earthview, weather
from fairyctl.scenes.knobs import Knob, Settings, toggle
from fairyctl.web import FetchError

SIZE = curtain.CURTAIN_COLUMNS
MAP_ROWS = daynight.MAP_ROWS
BAR_ROW = MAP_ROWS  # the 48 hours, under the map
Frames = Iterator[curtain.Grid]
Point = daynight.Point

GLOBE_URL = "https://api.open-meteo.com/v1/forecast"
GLOBE_REFRESH = 3 * 3600  # seconds; each fetch covers 48 hours
HOURS = 24  # fetched before now, and after
FPS = 10
LAPSE = timedelta(minutes=10)  # per frame in the timelapse: 48 hours in 29 s
HOLD = 20  # frames the timelapse waits at the end before starting again

CLOUDY = 90  # % cloud cover, averaged with the pixels around, from which a pixel is white
THIN = 75  # % from which a pixel shows thin cloud, pale azure deepening to cyan
THIN_HUES = (195, 172)  # free hues: the sea is 225, land 32 to 135
CENTRE_WEIGHT = 4  # a pixel's own cloud against each of the eight around it
WET = 0.2  # mm an hour of rain or snow from which a pixel shows it
CLOUD = WHITE
RAIN, SNOW = hue(195), hue(290)
WIND, JET = hue(160), hue(55)  # the particles riding the winds near the ground and up high
NOW_MARK, PASSED = hue(55), hue(230)

# Wind particles: how many, and how many seconds of real flow each frame shows. The
# jet stream blows about five times faster, so it gets less time to stay readable.
WIND_PARTICLES, JET_PARTICLES = 30, 24
WIND_TIME, JET_TIME = 30_000.0, 9_000.0

LAYERS = (
    toggle("night", "Night", "The night side dark, the sea black, land purple."),
    toggle(
        "clouds",
        "Clouds",
        f"Thin cloud ({THIN}% of the sky) pale azure, deepening to cyan, white from {CLOUDY}%.",
    ),
    toggle("rain", "Rain and snow", "Blue where it rains, violet where it snows."),
    toggle("temperature", "Temperature", "The Earth coloured by the air temperature at 2 m."),
    toggle("wind", "Wind", "Particles riding the winds 10 m above the ground."),
    toggle("jet", "Jet stream", "Particles riding the winds 10 km up, at 250 hPa."),
)
HOUR = Knob(
    "hour",
    "Hour",
    -HOURS,
    HOURS,
    1,
    unit=" h",
    hint="Hours from now: 0 holds the weather now, -12 shows twelve hours ago.",
    auto="plays yesterday to tomorrow",
)
KNOBS = (*LAYERS, *earthview.VIEW_KNOBS, HOUR)
CLOUD_KNOBS = (LAYERS[2], *earthview.VIEW_KNOBS)  # the clouds now: rain may go on top
DEFAULTS = {"night": True, "clouds": True, "rain": True}  # the other layers start off

# The place at the centre of each map pixel, row by row: what is fetched.
POINTS: tuple[Point, ...] = tuple(centre for row in daynight.PIXELS for _, centre in row)
_VARIABLES = (
    "cloud_cover",
    "precipitation",
    "temperature_2m",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_speed_250hPa",
    "wind_direction_250hPa",
)

Field = tuple[float, ...]  # one value per map pixel, row by row
Wind = tuple[tuple[float, float], ...]  # (east, north) m/s per map pixel


@dataclass(frozen=True)
class Globe:
    """Hourly fields over the map: times (seconds since 1970), and for each hour
    cloud cover (%), rain and snow (mm), temperature (°C) and the winds."""

    times: tuple[float, ...]
    cloud: tuple[Field, ...]
    rain: tuple[Field, ...]
    temperature: tuple[Field, ...]
    wind: tuple[Wind, ...]
    jet: tuple[Wind, ...]

    def _between(self, when: float) -> tuple[int, float]:
        """The hour at or before `when` and how far it is to the next (0 to 1),
        held at the first and last hours outside them."""
        times = self.times
        if when <= times[0]:
            return 0, 0.0
        if when >= times[-1]:
            return len(times) - 1, 0.0
        k = max(i for i, t in enumerate(times) if t <= when)
        return k, (when - times[k]) / (times[k + 1] - times[k])

    def field(self, name: str, when: float) -> Field:
        """A field at any moment, between the hours."""
        hours = getattr(self, name)
        k, share = self._between(when)
        if share == 0:
            return hours[k]
        return tuple(a + (b - a) * share for a, b in zip(hours[k], hours[k + 1], strict=True))

    def flow(self, name: str, when: float) -> Wind:
        hours = getattr(self, name)
        k, share = self._between(when)
        if share == 0:
            return hours[k]
        return tuple(
            (ae + (be - ae) * share, an + (bn - an) * share)
            for (ae, an), (be, bn) in zip(hours[k], hours[k + 1], strict=True)
        )


def globe_query() -> dict[str, Any]:
    return {
        "latitude": ",".join(f"{lat:.1f}" for lat, _ in POINTS),
        "longitude": ",".join(f"{lon:.1f}" for _, lon in POINTS),
        "hourly": ",".join(_VARIABLES),
        "past_hours": HOURS,
        "forecast_hours": HOURS + 1,
        "wind_speed_unit": "ms",
        "timeformat": "unixtime",
        "timezone": "GMT",
    }


def _wind(speeds: list, directions: list) -> list[tuple[float, float]]:
    """(east, north) from speed and the direction the wind comes from."""
    vectors = []
    for speed, direction in zip(speeds, directions, strict=True):
        if speed is None or direction is None:
            vectors.append((0.0, 0.0))
            continue
        angle = math.radians(direction)
        vectors.append((-speed * math.sin(angle), -speed * math.cos(angle)))
    return vectors


def parse_globe(data: Any) -> Globe:
    """Open-Meteo's reply for POINTS (a list, one entry per place, in order)."""
    try:
        if not isinstance(data, list) or len(data) != len(POINTS):
            raise ValueError(f"expected {len(POINTS)} places")
        times = tuple(float(t) for t in data[0]["hourly"]["time"])
        columns: dict[str, list[list[float]]] = {}
        for place in data:
            hourly = place["hourly"]
            if len(hourly["time"]) != len(times):
                raise ValueError("places with different hours")
            for name in ("cloud_cover", "precipitation", "temperature_2m"):
                columns.setdefault(name, []).append(_filled(hourly[name]))
            columns.setdefault("wind", []).append(
                _wind(hourly["wind_speed_10m"], hourly["wind_direction_10m"])
            )
            columns.setdefault("jet", []).append(
                _wind(hourly["wind_speed_250hPa"], hourly["wind_direction_250hPa"])
            )
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise FetchError(f"unexpected weather data: {exc!r}") from None
    if len(times) < 2:
        raise FetchError("too few hours of weather")

    def by_hour(name: str) -> tuple:
        return tuple(zip(*columns[name], strict=True))  # [place][hour] to [hour][place]

    return Globe(
        times,
        by_hour("cloud_cover"),
        by_hour("precipitation"),
        by_hour("temperature_2m"),
        by_hour("wind"),
        by_hour("jet"),
    )


def _filled(values: list) -> list[float]:
    """Numbers for every hour: a missing one repeats the one before (or is 0)."""
    filled: list[float] = []
    for value in values:
        filled.append(float(value) if value is not None else filled[-1] if filled else 0.0)
    return filled


# Drawing -------------------------------------------------------------------------------


def smoothed(field: Field) -> Field:
    """Each pixel averaged with the eight around it (round the back, east and west),
    its own value counting CENTRE_WEIGHT times: a single place is a noisy sample of
    its pixel, and the average shows the shapes weather has, such as storm tracks
    and the clear subtropics, while keeping clouds a pixel or two across."""
    out = []
    for y in range(MAP_ROWS):
        rows = range(max(y - 1, 0), min(y + 2, MAP_ROWS))
        for x in range(SIZE):
            values = [field[r * SIZE + (x + dx) % SIZE] for r in rows for dx in (-1, 0, 1)]
            own = field[y * SIZE + x] * (CENTRE_WEIGHT - 1)
            out.append((sum(values) + own) / (len(values) + CENTRE_WEIGHT - 1))
    return tuple(out)


def cloud_colour(cover: float) -> RGB | None:
    """A pixel's cloud for its cover (%), or None where the sky is mostly clear."""
    if cover >= CLOUDY:
        return CLOUD
    if cover >= THIN:
        return render.ramp(*THIN_HUES, (cover - THIN) / (CLOUDY - THIN))
    return None


def draw(
    data: Globe,
    when: float,
    sun: Point,
    layers: dict[str, bool],
    view: earthview.View | None = None,
) -> curtain.Grid:
    """The Earth at `when` (seconds since 1970) with the layers that are on, on the
    flat map or a globe."""
    view = view or earthview.flat()
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    cloud = smoothed(data.field("cloud", when)) if layers.get("clouds") else None
    rain = data.field("rain", when) if layers.get("rain") else None
    temperature = data.field("temperature", when)
    sample = earthview.sample
    for spot in view.spots:
        lat, lon = spot.lat, spot.lon
        if layers.get("temperature"):
            colour = weather.temperature_colour(sample(temperature, lat, lon))
        elif layers.get("night"):
            colour = earthview.lit(spot, sun)
        else:
            colour = daynight.DAY[spot.kind]
        if cloud is not None:
            colour = cloud_colour(sample(cloud, lat, lon)) or colour
        if rain is not None and sample(rain, lat, lon) >= WET:
            colour = SNOW if sample(temperature, lat, lon) <= 0 else RAIN
        grid[spot.y][spot.x] = colour
    return grid


def _bar(grid: curtain.Grid, data: Globe, when: float, now: float) -> None:
    """The fetched hours across the width: those passed lit, the one shown white,
    now yellow."""
    start, end = data.times[0], data.times[-1]

    def column(moment: float) -> int:
        return min(max(int((moment - start) / (end - start) * SIZE), 0), SIZE - 1)

    shown = column(when)
    for x in range(shown):
        grid[BAR_ROW][x] = PASSED
    grid[BAR_ROW][column(now)] = NOW_MARK
    grid[BAR_ROW][shown] = WHITE


def clock(grid: curtain.Grid, when: datetime, home: Point | None, sun: Point) -> None:
    """The time below the map, coloured for day or night at home if there is one."""
    colour = daynight.CLOCK
    if home is not None:
        day = daynight.sun_altitude(home, sun) > 0
        colour = daynight.CLOCK_DAY if day else daynight.CLOCK_NIGHT
    canvas = render.Canvas()
    text = f"{when:%H:%M}"
    canvas.text((SIZE - render.SMALL.width(text)) // 2, BAR_ROW + 1, text, colour)
    for y in range(BAR_ROW + 1, SIZE):
        grid[y] = canvas.grid()[y]


def _mark_home(grid: curtain.Grid, view: earthview.View, home: Point | None, blink: bool) -> None:
    if home is not None and blink:
        spot = view.pixel(*home)
        if spot:
            grid[spot[1]][spot[0]] = WHITE


def _waiting(clock_now: datetime, home: Point | None, view: earthview.View, blink: bool):
    """Until the first fetch comes back: the Earth lit by the Sun, no weather."""
    if view.flat:
        return daynight.draw(clock_now, home, blink)
    sun = daynight.sun_position(clock_now)
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    for spot in view.spots:
        grid[spot.y][spot.x] = earthview.lit(spot, sun)
    _mark_home(grid, view, home, blink)
    return grid


def _start(home: Point | None) -> float:
    """The longitude a spinning globe starts at: home's, if there is one."""
    return home[1] if home else 0.0


def frames(
    home: Point | None,
    now: Callable[[], datetime],
    feed: Callable[[], Globe | None],
    rng: random.Random,
    knobs: Settings,
) -> Frames:
    """The Earth with its layers, a timelapse of the 48 hours fetched unless the hour
    knob holds it. The globe spins on while the timelapse starts again."""
    turning = earthview.Turning(_start(home))
    wind = earthview.Drift(WIND_PARTICLES, WIND_TIME, rng)
    jet = earthview.Drift(JET_PARTICLES, JET_TIME, rng)
    lapse: float | None = None  # seconds since 1970 the timelapse has reached
    held = 0
    blink = True
    while True:
        blink = not blink
        clock_now = now()
        data = feed()
        layers = {k.name: knobs.on(k.name, DEFAULTS.get(k.name, False)) for k in LAYERS}
        view = turning.view(knobs)
        if data is None:
            knobs("hour", 0)
            yield _waiting(clock_now, home, view, blink)
            continue
        if lapse is None or lapse < data.times[0]:
            lapse = data.times[0]
        offset = knobs("hour", round((lapse - clock_now.timestamp()) / 3600))
        if "hour" in knobs.chosen:
            when = clock_now + timedelta(hours=offset)
        else:
            when = datetime.fromtimestamp(lapse, clock_now.tzinfo)
        moment = when.timestamp()
        sun = daynight.sun_position(when)
        grid = draw(data, moment, sun, layers, view)
        if layers["wind"]:
            wind.step(data.flow("wind", moment))
            wind.draw(grid, view, WIND)
        if layers["jet"]:
            jet.step(data.flow("jet", moment))
            jet.draw(grid, view, JET)
        _mark_home(grid, view, home, blink)
        _bar(grid, data, moment, clock_now.timestamp())
        clock(grid, when, home, sun)
        yield grid
        if lapse >= data.times[-1]:
            held += 1
            if held > HOLD:
                lapse, held = data.times[0], 0
        else:
            lapse = min(lapse + LAPSE.total_seconds(), data.times[-1])


def clouds(
    home: Point | None,
    now: Callable[[], datetime],
    feed: Callable[[], Globe | None],
    rng: random.Random,
    knobs: Settings,
) -> Frames:
    """The clouds over the Earth right now, on a big globe spinning slowly (or the
    flat map, with the time below): thin cloud pale azure deepening to cyan, white
    where the sky is mostly cloud, over the Earth lit by the Sun."""
    turning = earthview.Turning(_start(home), earthview.LARGE)
    blink = True
    while True:
        blink = not blink
        clock_now = now()
        data = feed()
        layers = {"night": True, "clouds": True, "rain": knobs.on("rain", False)}
        view = turning.view(knobs)
        if data is None:
            yield _waiting(clock_now, home, view, blink)
            continue
        sun = daynight.sun_position(clock_now)
        grid = draw(data, clock_now.timestamp(), sun, layers, view)
        _mark_home(grid, view, home, blink)
        if view.flat:
            clock(grid, clock_now, home, sun)
        yield grid
