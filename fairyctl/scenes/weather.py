"""Current weather from Open-Meteo (https://open-meteo.com), drawn as an animation.

Layout on the 20x20 curtain:

    rows 0-11    the sky: a cloud sized by the cloud cover, rain or snow falling from
                 it (more for a higher chance), or the sun or the moon and stars
    rows 13-19   temperature | feels-like temperature

It is a five-frame loop, and the last frame leads straight back into the first, so
rain falls continuously. The wind shows in how things move, not where it comes from:
a calm sky is still, a light wind sways the cloud, and from Beaufort 5 the whole sky
scrolls. Rain slants in a strong wind. Without rain, gust lines streak across the
empty sky, more and longer ones with more wind.
"""

from __future__ import annotations

import bisect
import random
from dataclasses import dataclass
from typing import Any

from fairyctl import render
from fairyctl.render import BIG, BLUE, CYAN, SMALL, WHITE, YELLOW, Canvas
from fairyctl.web import FetchError, fetch_json

API_URL = "https://api.open-meteo.com/v1/forecast"
RAIN_HOURS = 2  # rain chance is the highest of this many hours, starting now

# Upper limits of Beaufort 0-11 in m/s; anything above is 12.
BEAUFORT_LIMITS = [0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8, 24.5, 28.5, 32.7]

SNOW_CODES = {71, 73, 75, 77, 85, 86}
THUNDER_CODES = {95, 96, 99}
FOG_CODES = {45, 48}
PRECIPITATION_CODES = set(range(51, 68)) | set(range(71, 78)) | set(range(80, 87)) | THUNDER_CODES


@dataclass(frozen=True)
class Weather:
    temperature: float  # °C
    feels_like: float  # °C
    wind_speed: float  # m/s
    cloud_cover: int  # %
    rain_chance: int  # %
    code: int  # WMO weather code
    is_day: bool

    @property
    def beaufort(self) -> int:
        return bisect.bisect_right(BEAUFORT_LIMITS, self.wind_speed)


def query(latitude: float, longitude: float) -> dict[str, Any]:
    current = [
        "temperature_2m",
        "apparent_temperature",
        "wind_speed_10m",
        "cloud_cover",
        "weather_code",
        "is_day",
    ]
    return {
        "latitude": latitude,
        "longitude": longitude,
        "current": ",".join(current),
        "hourly": "precipitation_probability",
        "forecast_hours": RAIN_HOURS,
        "wind_speed_unit": "ms",
        "timezone": "auto",
    }


def parse(data: dict[str, Any]) -> Weather:
    try:
        current = data["current"]
        rain = [
            p for p in data["hourly"]["precipitation_probability"][:RAIN_HOURS] if p is not None
        ]
        return Weather(
            temperature=float(current["temperature_2m"]),
            feels_like=float(current["apparent_temperature"]),
            wind_speed=float(current["wind_speed_10m"]),
            cloud_cover=int(current["cloud_cover"]),
            rain_chance=int(max(rain, default=0)),
            code=int(current["weather_code"]),
            is_day=bool(current["is_day"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected weather data: {exc!r}") from None


def fetch(latitude: float, longitude: float) -> Weather:
    return parse(fetch_json(API_URL, query(latitude, longitude)))


# Colours -----------------------------------------------------------------------------

# (°C, hue) anchors. Blues are hard to tell apart on LEDs, so the cold end gets more
# of the colour wheel. Every whole degree from -10 to 35 gets its own tone.
TEMPERATURE_HUES = [
    (-10, 280),
    (-5, 252),
    (0, 228),
    (5, 198),
    (10, 165),
    (15, 125),
    (20, 75),
    (25, 42),
    (30, 12),
    (35, -25),
]


def temperature_colour(celsius: float) -> render.RGB:
    degrees = round(celsius)
    if degrees <= TEMPERATURE_HUES[0][0]:
        return render.hue(TEMPERATURE_HUES[0][1])
    for (low, low_hue), (high, high_hue) in zip(
        TEMPERATURE_HUES, TEMPERATURE_HUES[1:], strict=False
    ):
        if degrees <= high:
            return render.hue(low_hue + (degrees - low) / (high - low) * (high_hue - low_hue))
    return render.hue(TEMPERATURE_HUES[-1][1])


# Movement -----------------------------------------------------------------------------
#
# The light loops FRAMES pictures. Everything moves so that the last frame leads
# straight back into the first: rain falls one row per frame through a zone of
# FRAMES rows, and a scrolling sky moves WIDTH / FRAMES pixels per frame.

FRAMES = 5
WIDTH = 20

# Cloud offset in each frame, per Beaufort force: still, a gentle sway, or (from
# force 5) the whole sky scrolling right once per loop.
STILL = (0, 0, 0, 0, 0)
SWAY = (0, 1, 1, 1, 0)
WIDE_SWAY = (0, 1, 2, 2, 1)
SCROLL = tuple(step * WIDTH // FRAMES for step in range(FRAMES))
CLOUD_PATHS = [STILL, SWAY, SWAY, WIDE_SWAY, WIDE_SWAY] + [SCROLL] * 8

SLANT = [0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1]  # rain moves this far right per row it falls
GUSTS = [0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5, 5, 5]  # gust lines in an empty sky
GUST_LENGTH = [0, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 6, 6]


def force(weather: Weather) -> int:
    return min(weather.beaufort, 12)


def cloud_path(weather: Weather) -> tuple[int, ...]:
    return CLOUD_PATHS[force(weather)]


# Drawing -----------------------------------------------------------------------------

SKY_TOP = 0
CLOUD_BOTTOM = 6  # every cloud's flat bottom sits on this row
SKY_BOTTOM = CLOUD_BOTTOM + FRAMES  # rows 7-11: rain falls through exactly FRAMES rows
NUMBERS_BOTTOM = 19  # the numbers use rows 13-19, below an empty row


def frames(weather: Weather) -> tuple[list[list[render.RGB]], ...]:
    return tuple(_frame(weather, step) for step in range(FRAMES))


def _frame(weather: Weather, step: int) -> list[list[render.RGB]]:
    canvas = Canvas()
    if weather.code in FOG_CODES:
        draw_wrapped(canvas, cloud_path(weather)[step], SKY_TOP, FOG, SKY_PALETTE)
    else:
        cloud = cloud_for(weather)
        draw_sun_or_moon(canvas, weather, step, cloud)
        raining = cloud is not None and weather.rain_chance > 0
        if cloud:
            x = cloud.x + cloud_path(weather)[step]
            draw_wrapped(canvas, x, cloud.top, cloud.rows, SKY_PALETTE)
            if raining:
                draw_precipitation(canvas, weather, step, cloud)
        draw_gusts(canvas, weather, step, gust_area(cloud, raining))
    draw_numbers(canvas, weather)
    return canvas.grid()


def draw_numbers(canvas: Canvas, weather: Weather) -> None:
    """The temperature on the left and feels-like on the right, both big if they fit.

    When they don't, the degree signs go first, then feels-like shrinks, and for two
    long negative numbers (like -12 feeling like -20) only the temperature is shown.
    """
    temperature = str(round(weather.temperature))
    feels = str(round(weather.feels_like))
    options = [
        ((temperature + "°", BIG), (feels + "°", BIG)),
        ((temperature + "°", BIG), (feels, BIG)),
        ((temperature, BIG), (feels, BIG)),
        ((temperature, BIG), (feels, SMALL)),
        ((temperature, SMALL), (feels, SMALL)),
    ]
    for (left, left_font), (right, right_font) in options:
        if left_font.width(left) + 2 + right_font.width(right) <= canvas.width:
            break
    else:
        (left, left_font), (right, right_font) = (temperature, BIG), ("", SMALL)
    top = NUMBERS_BOTTOM - left_font.height + 1
    canvas.text(0, top, left, temperature_colour(weather.temperature), left_font)
    if right:
        top = NUMBERS_BOTTOM - right_font.height + 1  # bottom-aligned with the temperature
        canvas.text_right(19, top, right, temperature_colour(weather.feels_like), right_font)


def draw_wrapped(
    canvas: Canvas, x: int, y: int, rows: tuple[str, ...], palette: dict[str, render.RGB]
) -> None:
    """Draw a bitmap that wraps around the left and right edges, like a scrolling sky."""
    for dy, row in enumerate(rows):
        for dx, char in enumerate(row):
            if char != ".":
                canvas.set((x + dx) % WIDTH, y + dy, palette[char])


# Sky ----------------------------------------------------------------------------------

SKY_PALETTE = {"y": YELLOW, "w": WHITE, "b": BLUE}


@dataclass(frozen=True)
class Cloud:
    rows: tuple[str, ...]
    x: int  # where it is drawn in the first frame

    @property
    def top(self) -> int:
        return CLOUD_BOTTOM - len(self.rows) + 1

    @property
    def underside(self) -> list[int]:
        """The columns of its flat bottom, relative to x: where rain falls from."""
        row = self.rows[-1]
        return list(range(row.index("w"), row.rindex("w") + 1))


# Cumulus clouds: rounded bumps on top, a flat bottom. Bigger for more cloud cover.
SMALL_CLOUD = Cloud(
    (
        "....www...",
        ".ww.wwww..",
        "wwwwwwwww.",
        "wwwwwwwwww",
        ".wwwwwwww.",
    ),
    x=2,
)
BIG_CLOUD = Cloud(
    (
        "......wwww......",
        ".....wwwwww.....",
        "..www.wwwwww.ww.",
        ".wwwwwwwwwwwwww.",
        "wwwwwwwwwwwwwwww",
        "wwwwwwwwwwwwwwww",
        ".wwwwwwwwwwwwww.",
    ),
    x=2,
)
OVERCAST = Cloud(
    (
        "...www......wwww....",
        "..wwwww...wwwwwww...",
        ".wwwwwww.wwwwwwwww..",
        "wwwwwwwwwwwwwwwwwwww",
        "wwwwwwwwwwwwwwwwwwww",
        "wwwwwwwwwwwwwwwwwwww",
        ".wwwwwwwwwwwwwwwwww.",
    ),
    x=0,
)
CLOUD_SIZES = [(15, SMALL_CLOUD), (50, BIG_CLOUD), (85, OVERCAST)]  # (lowest cover %, cloud)

BIG_SUN = (  # 11x11, for a clear sky; the rays pulse
    (
        ".....y.....",
        ".y...y...y.",
        "..y.....y..",
        "....yyy....",
        "...yyyyy...",
        "yy.yyyyy.yy",
        "...yyyyy...",
        "....yyy....",
        "..y.....y..",
        ".y...y...y.",
        ".....y.....",
    ),
    (
        "...........",
        ".....y.....",
        "..y.....y..",
        "....yyy....",
        "...yyyyy...",
        ".y.yyyyy.y.",
        "...yyyyy...",
        "....yyy....",
        "..y.....y..",
        ".....y.....",
        "...........",
    ),
)
SMALL_SUN = (  # 7x6, peeking out from behind a small cloud
    ("...y...", "y.yyy.y", ".yyyyy.", ".yyyyy.", "y.yyy.y", "...y..."),
    ("y.....y", "..yyy..", ".yyyyy.", ".yyyyy.", "..yyy..", "y.....y"),
)
MOON = ("..yyyy.", ".yy....", "yy.....", "yy.....", "yy.....", "yy.....", ".yy....", "..yyyy.")
STARS = (  # around the moon, twinkling in turns
    ((12, 1), (17, 3), (19, 0), (14, 7), (1, 10), (17, 10)),
    ((13, 2), (18, 1), (16, 5), (19, 8), (3, 10), (13, 10)),
    ((11, 3), (15, 0), (18, 6), (6, 11), (12, 8), (9, 1)),
)
FOG = (
    "wwwwwwwww...........",
    "....................",
    "......wwwwwwwwwww...",
    "....................",
    "wwww.......wwwwwwwww",
    "....................",
    "...wwwwwwwww........",
    "....................",
    ".........wwwwwwwwwww",
    "....................",
    "wwwwww.......wwwwww.",
)
PULSE = (0, 0, 1, 1, 1)  # which sun picture each frame shows: rays long, then short


def cloud_for(weather: Weather) -> Cloud | None:
    cover = weather.cloud_cover
    if weather.rain_chance > 0 or weather.code in PRECIPITATION_CODES:
        cover = max(cover, CLOUD_SIZES[0][0])  # rain needs a cloud to fall from
    chosen = None
    for threshold, cloud in CLOUD_SIZES:
        if cover >= threshold:
            chosen = cloud
    return chosen


def draw_sun_or_moon(canvas: Canvas, weather: Weather, step: int, cloud: Cloud | None) -> None:
    """A big sun or the moon in a clear sky, a small sun behind a small cloud, and none
    behind a big one."""
    if cloud in (BIG_CLOUD, OVERCAST):
        return
    if weather.is_day:
        if cloud is None:
            canvas.bitmap(0, SKY_TOP, BIG_SUN[PULSE[step]], SKY_PALETTE)
        else:
            canvas.bitmap(12, SKY_TOP, SMALL_SUN[PULSE[step]], SKY_PALETTE)
        return
    canvas.bitmap(2, SKY_TOP + 1, MOON, SKY_PALETTE)
    if weather.cloud_cover < 50:
        for x, y in STARS[step % len(STARS)]:
            canvas.set(x, y, WHITE)


# Rain and snow ------------------------------------------------------------------------

BOLT = ("..y", ".y.", "yyy", ".y.", "y..")


def drop_slots(cloud: Cloud, sideways: int, sway: int) -> list[tuple[int, int]]:
    """(column relative to the cloud, phase) for two drops in every other column of its
    underside. Skips columns where a slanting drop would drift past the cloud's edge,
    or that a swaying cloud would leave uncovered. A fixed shuffle decides which
    appear first, so a higher chance only adds drops."""
    under = set(cloud.underside)
    columns = [
        c
        for c in cloud.underside[1::2]
        if c + sideways * (FRAMES - 1) in under and all(c - o in under for o in range(sway + 1))
    ]
    slots = [(c, (c * 2 + half * 2) % FRAMES) for c in columns for half in (0, 1)]
    random.Random(4).shuffle(slots)
    return slots


def draw_precipitation(canvas: Canvas, weather: Weather, step: int, cloud: Cloud) -> None:
    """Rain or snow falls one row per frame from under the cloud. Over the loop each drop
    falls through all FRAMES rows, so the loop is seamless.

    In a scrolling sky the rain travels with its cloud, always the same way. A swaying
    cloud leaves its rain in place, so the rain never moves back and forth.
    """
    path = cloud_path(weather)
    scrolling = path == SCROLL
    x = cloud.x + (path[step] if scrolling else 0)
    sideways = SLANT[force(weather)]
    snow = weather.code in SNOW_CODES
    slots = drop_slots(cloud, sideways, sway=0 if scrolling else max(path))
    for column, phase in slots[: round(weather.rain_chance / 100 * len(slots))]:
        fallen = (phase + step) % FRAMES
        head = ((x + column + sideways * fallen) % WIDTH, CLOUD_BOTTOM + 1 + fallen)
        if snow:
            canvas.set(*head, WHITE)
        else:  # a streak: the head, and a tail up and upwind of it
            canvas.set(*head, BLUE)
            if fallen:
                canvas.set((head[0] - sideways) % WIDTH, head[1] - 1, BLUE)
    if weather.code in THUNDER_CODES and step == 0:
        middle = x + cloud.underside[len(cloud.underside) // 2]
        draw_wrapped(canvas, middle - 1, CLOUD_BOTTOM + 1, BOLT, SKY_PALETTE)


# Gusts --------------------------------------------------------------------------------

# Where gust lines start, as (x, row in the area); a fixed list keeps them spread out.
GUST_STARTS = [(1, 1), (5, 4), (0, 7), (4, 10), (2, 2), (6, 6), (3, 9), (7, 0)]


@dataclass(frozen=True)
class Area:
    left: int
    top: int
    right: int
    bottom: int


def gust_area(cloud: Cloud | None, raining: bool) -> Area | None:
    """Empty sky for gusts: beside a clear-sky sun or moon, or under a dry cloud. The
    widths divide by FRAMES, so gusts loop seamlessly too."""
    if raining:
        return None  # the slanting rain shows the wind
    if cloud is None:
        return Area(WIDTH // 2, SKY_TOP, WIDTH - 1, SKY_BOTTOM)
    return Area(0, CLOUD_BOTTOM + 2, WIDTH - 1, SKY_BOTTOM)


def draw_gusts(canvas: Canvas, weather: Weather, step: int, area: Area | None) -> None:
    """Short lines that race right, once round their area per loop."""
    if area is None or not GUSTS[force(weather)]:
        return
    width = area.right - area.left + 1
    height = area.bottom - area.top + 1
    starts = [(x % width, y) for x, y in GUST_STARTS if y < height]
    for x, y in starts[: GUSTS[force(weather)]]:
        start = x + step * width // FRAMES
        for dx in range(GUST_LENGTH[force(weather)]):
            canvas.set(area.left + (start + dx) % width, area.top + y, CYAN)
