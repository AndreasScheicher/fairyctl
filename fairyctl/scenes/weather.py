"""Current weather from Open-Meteo (https://open-meteo.com), drawn as a two-frame animation.

Layout on the 20x20 curtain. Everything that can move does, between the two frames:

    rows 0-6     the sky: a cloud sized by the cloud cover, drifting; or the sun or moon
    rows 7-11    rain or snow under the cloud (more   | wind arrow
                 for a higher chance)                 |
    rows 13-19   temperature                          | feels-like temperature

The arrow points where the wind blows to, north up. Its length and colour show the
Beaufort force.
"""

from __future__ import annotations

import bisect
import random
from dataclasses import dataclass
from typing import Any

from fairyctl import render
from fairyctl.render import BIG, BLUE, SMALL, WHITE, YELLOW, Canvas
from fairyctl.web import FetchError, fetch_json

API_URL = "https://api.open-meteo.com/v1/forecast"
RAIN_HOURS = 2  # rain chance is the highest of this many hours, starting now

# Upper limits of Beaufort 0-11 in m/s; anything above is 12.
BEAUFORT_LIMITS = [0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8, 24.5, 28.5, 32.7]

SNOW_CODES = {71, 73, 75, 77, 85, 86}
THUNDER_CODES = {95, 96, 99}
FOG_CODES = {45, 48}


@dataclass(frozen=True)
class Weather:
    temperature: float  # °C
    feels_like: float  # °C
    wind_speed: float  # m/s
    wind_direction: float  # degrees the wind comes from, 0 = north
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
        "wind_direction_10m",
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
            wind_direction=float(current["wind_direction_10m"]),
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

# One hue per Beaufort force: green when calm, through yellow and orange, to red and
# then magenta in a storm.
BEAUFORT_HUES = [150, 130, 110, 90, 70, 55, 40, 28, 15, 0, 345, 325, 300]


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


def wind_colour(beaufort: int) -> render.RGB:
    return render.hue(BEAUFORT_HUES[min(beaufort, 12)])


# Drawing -----------------------------------------------------------------------------

SKY_TOP = 0
SKY_BOTTOM = 11  # the sky, rain and wind arrow use rows 0-11
NUMBERS_BOTTOM = 19  # the numbers use rows 13-19, below an empty row


def frames(weather: Weather) -> tuple[list[list[render.RGB]], list[list[render.RGB]]]:
    return _frame(weather, 0), _frame(weather, 1)


def _frame(weather: Weather, step: int) -> list[list[render.RGB]]:
    canvas = Canvas()
    if weather.code in FOG_CODES:
        draw_fog(canvas, step)
    else:
        cloud = cloud_for(weather)
        draw_sun_or_moon(canvas, weather, step, cloud)
        if cloud:
            x = cloud.x + step  # the cloud drifts, and its rain with it
            canvas.bitmap(x, SKY_TOP, cloud.rows, SKY_PALETTE)
            draw_precipitation(canvas, weather, step, cloud, x)
    draw_wind(canvas, weather, step)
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


class Clip:
    """Draws onto a canvas, but only inside a rectangle."""

    def __init__(self, canvas: Canvas, left: int, top: int, right: int, bottom: int) -> None:
        self.canvas, self.box = canvas, (left, top, right, bottom)

    def set(self, x: int, y: int, colour: render.RGB) -> None:
        left, top, right, bottom = self.box
        if left <= x <= right and top <= y <= bottom:
            self.canvas.set(x, y, colour)

    def bitmap(self, x: int, y: int, rows: list[str], palette: dict[str, render.RGB]) -> None:
        for dy, row in enumerate(rows):
            for dx, char in enumerate(row):
                if char != ".":
                    self.set(x + dx, y + dy, palette[char])


# Wind ---------------------------------------------------------------------------------

# Screen steps for north, north-east, east, ... (y grows downwards).
DIRECTIONS = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
ARROW_BOX = (11, 7, 19, SKY_BOTTOM)  # left, top, right, bottom: under the cloud's right
ARROW_CENTRE = (15, 9)
# Arrow length in pixels per Beaufort force. 1 is a dot: calm. The box is 5 rows
# tall, so from force 7 on only the colour still changes.
ARROW_LENGTHS = [1, 3, 3, 3, 4, 4, 4, 5, 5, 5, 5, 5, 5]
RAIN_RIGHT = ARROW_BOX[0] - 2  # rain stays left of the arrow, with a column between


def blows_to(direction_from: float) -> int:
    """Index into DIRECTIONS of where the wind blows to (it is reported as coming from)."""
    return round(((direction_from + 180) % 360) / 45) % 8


def arrow(direction_from: float, beaufort: int) -> list[tuple[int, int]]:
    """Pixels of the wind arrow: the shaft from tail to tip, then a V-shaped head."""
    length = ARROW_LENGTHS[min(beaufort, 12)]
    cx, cy = ARROW_CENTRE
    if length == 1:
        return [(cx, cy)]
    index = blows_to(direction_from)
    dx, dy = DIRECTIONS[index]
    back = (length - 1) // 2
    shaft = [(cx + (k - back) * dx, cy + (k - back) * dy) for k in range(length)]
    tip_x, tip_y = shaft[-1]
    head = []
    for turn in (-1, 1):  # the head's two sides run back from the tip at 45 degrees
        bx, by = DIRECTIONS[(index + turn) % 8]
        head += [(tip_x - bx, tip_y - by), (tip_x - 2 * bx, tip_y - 2 * by)]
    return shaft + head


def draw_wind(canvas: Canvas, weather: Weather, step: int) -> None:
    """In the second frame the arrow nudges one pixel forward, or drops its tail if a
    nudge would push it out of its box."""
    pixels = arrow(weather.wind_direction, weather.beaufort)
    if step and len(pixels) > 1:
        dx, dy = DIRECTIONS[blows_to(weather.wind_direction)]
        nudged = [(x + dx, y + dy) for x, y in pixels]
        left, top, right, bottom = ARROW_BOX
        if all(left <= x <= right and top <= y <= bottom for x, y in nudged):
            pixels = nudged
        else:
            pixels = pixels[1:]
    box = Clip(canvas, *ARROW_BOX)
    for x, y in pixels:
        box.set(x, y, wind_colour(weather.beaufort))


# Sky ----------------------------------------------------------------------------------

SKY_PALETTE = {"y": YELLOW, "w": WHITE, "b": BLUE}


@dataclass(frozen=True)
class Cloud:
    rows: tuple[str, ...]
    x: int  # where it is drawn in the first frame

    @property
    def bottom(self) -> int:
        return SKY_TOP + len(self.rows) - 1

    def underside(self, x: int) -> range:
        """The columns of its flat bottom, where rain falls from, when drawn at x."""
        row = self.rows[-1]
        return range(x + row.index("w"), x + row.rindex("w") + 1)


# Cumulus clouds: rounded bumps on top, a flat bottom. Bigger for more cloud cover.
SMALL_CLOUD = Cloud(
    (
        "....www...",
        ".ww.wwww..",
        "wwwwwwwww.",
        "wwwwwwwwww",
        ".wwwwwwww.",
    ),
    x=0,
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
SMALL_SUN = (  # 7x6, peeking out from behind a cloud
    ("...y...", "y.yyy.y", ".yyyyy.", ".yyyyy.", "y.yyy.y", "...y..."),
    ("y.....y", "..yyy..", ".yyyyy.", ".yyyyy.", "..yyy..", "y.....y"),
)
MOON = ("..yyyy.", ".yy....", "yy.....", "yy.....", "yy.....", "yy.....", ".yy....", "..yyyy.")
STARS = (  # around the moon, clear of the wind arrow
    ((12, 1), (17, 3), (19, 0), (10, 5), (14, 5), (1, 10), (6, 11)),
    ((13, 2), (18, 1), (11, 3), (16, 5), (19, 4), (3, 10), (8, 11)),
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
    (
        ".wwwwwwwww..........",
        "....................",
        ".......wwwwwwwwwww..",
        "....................",
        "wwwww.......wwwwwwww",
        "....................",
        "....wwwwwwwww.......",
        "....................",
        "w.........wwwwwwwwww",
        "....................",
        ".wwwwww.......wwwwww",
    ),
)

PRECIPITATION_CODES = set(range(51, 68)) | set(range(71, 78)) | set(range(80, 87)) | THUNDER_CODES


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
            canvas.bitmap(10, SKY_TOP, SMALL_SUN[step % 2], SKY_PALETTE)
        return
    canvas.bitmap(2, SKY_TOP + 1, MOON, SKY_PALETTE)
    if weather.cloud_cover < 50:
        for x, y in STARS[step % 2]:
            canvas.set(x, y, WHITE)


def draw_fog(canvas: Canvas, step: int) -> None:
    """Drifting bands of fog, leaving room for the wind arrow."""
    left, top, _, _ = ARROW_BOX
    sky = Clip(canvas, 0, SKY_TOP, 19, top - 1)
    beside_arrow = Clip(canvas, 0, top, left - 2, SKY_BOTTOM)
    for area in (sky, beside_arrow):
        area.bitmap(0, SKY_TOP, FOG[step % 2], SKY_PALETTE)


# Rain and snow ------------------------------------------------------------------------

BOLT = ("..y", ".y.", "yyy", ".y.", "y..")


def drop_slots(columns: range, rows: int) -> list[tuple[int, int]]:
    """(x, phase) for two drops in every other column under a cloud. A fixed shuffle
    decides which appear first, so a higher chance only ever adds drops."""
    slots = [
        (x, (x * 2 + half * (rows // 2)) % rows)
        for x in range(columns.start + 1, columns.stop, 2)
        for half in (0, 1)
    ]
    random.Random(4).shuffle(slots)
    return slots


def draw_precipitation(canvas: Canvas, weather: Weather, step: int, cloud: Cloud, x: int) -> None:
    """Falls only under the cloud and left of the wind arrow, one pixel per frame.
    Snow is white; storms flash."""
    top = cloud.bottom + 1
    rows = SKY_BOTTOM - top + 1
    under = cloud.underside(x)
    columns = range(under.start, min(under.stop, RAIN_RIGHT + 1))
    slots = drop_slots(columns, rows)
    count = round(weather.rain_chance / 100 * len(slots))
    snow = weather.code in SNOW_CODES
    zone = Clip(canvas, columns.start, top, columns.stop - 1, SKY_BOTTOM)
    for column, phase in slots[:count]:
        y = top + (phase + step) % rows
        if snow:
            zone.set(column + (phase + step) % 2, y, WHITE)  # flakes sway as they fall
        else:
            zone.set(column, y, BLUE)
            zone.set(column, y + 1, BLUE)  # rain falls as a short streak
    if weather.code in THUNDER_CODES and step == 0:
        middle = (columns.start + columns.stop) // 2
        zone.bitmap(middle - 1, top, BOLT, SKY_PALETTE)
