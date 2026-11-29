"""Current weather from Open-Meteo (https://open-meteo.com), drawn as a two-frame animation.

Layout on the 20x20 curtain:

    rows 0-11    the sky: a cloud sized by the cloud cover, rain or snow falling from
                 it (more for a higher chance), or the sun or the moon and stars
    rows 13-19   temperature | feels-like temperature

The wind shows only in how things move, not where it comes from: the stronger it
blows, the further the cloud drifts between frames and the more the rain slants.
Without a cloud or rain, gust lines streak across the empty sky.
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


# Wind ---------------------------------------------------------------------------------
#
# Per Beaufort force 0-12. Everything wind-driven moves to the right.

DRIFT = [0, 1, 1, 2, 2, 3, 3, 4, 4, 4, 4, 4, 4]  # cloud and gust movement, pixels per frame
SLANT = [0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1]  # rain moves this far right per row it falls
GUSTS = [0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5, 5, 5]  # gust lines in an empty sky
GUST_LENGTH = [0, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 6, 6]


def drift(weather: Weather) -> int:
    return DRIFT[min(weather.beaufort, 12)]


def slant(weather: Weather) -> int:
    return SLANT[min(weather.beaufort, 12)]


# Drawing -----------------------------------------------------------------------------

SKY_TOP = 0
SKY_BOTTOM = 11  # the sky uses rows 0-11
NUMBERS_BOTTOM = 19  # the numbers use rows 13-19, below an empty row
WIDTH = 20


def frames(weather: Weather) -> tuple[list[list[render.RGB]], list[list[render.RGB]]]:
    return _frame(weather, 0), _frame(weather, 1)


def _frame(weather: Weather, step: int) -> list[list[render.RGB]]:
    canvas = Canvas()
    if weather.code in FOG_CODES:
        draw_fog(canvas, weather, step)
    else:
        cloud = cloud_for(weather)
        draw_sun_or_moon(canvas, weather, step, cloud)
        if cloud:
            x = cloud.x + drift(weather) * step
            draw_wrapped(canvas, x, SKY_TOP, cloud.rows, SKY_PALETTE)
        raining = cloud is not None and weather.rain_chance > 0
        if raining:
            draw_precipitation(canvas, weather, step, cloud)
        draw_gusts(canvas, weather, step, gust_area(weather, cloud, raining))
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
    def bottom(self) -> int:
        return SKY_TOP + len(self.rows) - 1

    def underside(self, x: int) -> set[int]:
        """The columns of its flat bottom, where rain falls from, when drawn at x."""
        row = self.rows[-1]
        return {(x + c) % WIDTH for c in range(row.index("w"), row.rindex("w") + 1)}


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
STARS = (  # around the moon
    ((12, 1), (17, 3), (19, 0), (10, 5), (14, 7), (1, 10), (6, 11), (17, 10)),
    ((13, 2), (18, 1), (11, 3), (16, 5), (19, 8), (3, 10), (8, 11), (13, 10)),
)
FOG = (
    (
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
    ),
)
SUN_RIGHT = 10  # a clear sky's sun or moon sits left of this column; gusts go right of it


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
            canvas.bitmap(0, SKY_TOP, BIG_SUN[step % 2], SKY_PALETTE)
        else:
            canvas.bitmap(11, SKY_TOP, SMALL_SUN[step % 2], SKY_PALETTE)
        return
    canvas.bitmap(2, SKY_TOP + 1, MOON, SKY_PALETTE)
    if weather.cloud_cover < 50:
        for x, y in STARS[step % 2]:
            canvas.set(x, y, WHITE)


def draw_fog(canvas: Canvas, weather: Weather, step: int) -> None:
    """Bands of fog, drifting with the wind (and slowly even without it)."""
    draw_wrapped(canvas, max(drift(weather), 1) * step, SKY_TOP, FOG[0], SKY_PALETTE)


# Rain and snow ------------------------------------------------------------------------

BOLT = ("..y", ".y.", "yyy", ".y.", "y..")


def drop_slots(rows: int) -> list[tuple[int, int]]:
    """(x, phase) for two drops in every other column of the sky. A fixed shuffle
    decides which appear first, so a higher chance only ever adds drops."""
    slots = [
        (x, (x * 2 + half * (rows // 2)) % rows) for x in range(1, WIDTH, 2) for half in (0, 1)
    ]
    random.Random(4).shuffle(slots)
    return slots


def draw_precipitation(canvas: Canvas, weather: Weather, step: int, cloud: Cloud) -> None:
    """Falls one pixel per frame, and further right the stronger the wind. Drops are
    fixed to the sky, not the cloud, and only fall where the cloud is in both frames,
    so the same drops show in both and none jump sideways."""
    top = cloud.bottom + 1
    rows = SKY_BOTTOM - top + 1
    under = cloud.underside(cloud.x) & cloud.underside(cloud.x + drift(weather))
    sideways = slant(weather)
    snow = weather.code in SNOW_CODES

    def head(column: int, phase: int, frame: int) -> tuple[int, int]:
        fallen = (phase + frame) % rows
        return (column + sideways * fallen) % WIDTH, top + fallen

    # Only drops under the cloud in both frames; the chance decides how many of those.
    slots = [
        (column, phase)
        for column, phase in drop_slots(rows)
        if all(head(column, phase, frame)[0] in under for frame in (0, 1))
    ]
    for column, phase in slots[: round(weather.rain_chance / 100 * len(slots))]:
        x, y = head(column, phase, step)
        fallen = y - top
        if snow:
            canvas.set(x, y, WHITE)
        else:  # a streak: the head, and a tail up and upwind of it
            canvas.set(x, y, BLUE)
            if fallen > 0:
                canvas.set((x - sideways) % WIDTH, y - 1, BLUE)
    if weather.code in THUNDER_CODES and step == 0:
        middle = sorted(under)[len(under) // 2]
        canvas.bitmap(middle - 1, top, BOLT, SKY_PALETTE)


# Gusts --------------------------------------------------------------------------------

# Where gust lines start, top to bottom; a fixed list keeps them evenly spread.
GUST_STARTS = [(1, 1), (5, 4), (0, 7), (4, 10), (2, 2), (6, 6), (3, 9), (7, 0)]


@dataclass(frozen=True)
class Area:
    left: int
    top: int
    right: int
    bottom: int


def gust_area(weather: Weather, cloud: Cloud | None, raining: bool) -> Area | None:
    """Empty sky to draw gusts in: beside a clear-sky sun or moon, or under a dry cloud."""
    if raining:
        return None  # the slanting rain shows the wind
    if cloud is None:
        return Area(SUN_RIGHT + 1, SKY_TOP, WIDTH - 1, SKY_BOTTOM)
    if cloud.bottom + 2 <= SKY_BOTTOM:
        return Area(0, cloud.bottom + 2, WIDTH - 1, SKY_BOTTOM)
    return None


def draw_gusts(canvas: Canvas, weather: Weather, step: int, area: Area | None) -> None:
    """Short lines that race right, wrapping round inside their area."""
    beaufort = min(weather.beaufort, 12)
    if area is None or not GUSTS[beaufort]:
        return
    width = area.right - area.left + 1
    height = area.bottom - area.top + 1
    starts = [(x % width, y) for x, y in GUST_STARTS if y < height]
    for x, y in starts[: GUSTS[beaufort]]:
        start = x + DRIFT[beaufort] * step
        for dx in range(GUST_LENGTH[beaufort]):
            canvas.set(area.left + (start + dx) % width, area.top + y, CYAN)
