"""Current weather from Open-Meteo (https://open-meteo.com), drawn as a two-frame animation.

Layout on the 20x20 curtain. Everything that can move does, between the two frames:

    rows 0-6     wind arrow                 | temperature, big
    rows 8-13    sky: sun or moon, clouds   | feels-like temperature, small
    rows 14-19   rain or snow, more for a higher chance of rain

The arrow points where the wind blows to, north up. Its length and colour show the
Beaufort force. The number of clouds follows the cloud cover.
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


def frames(weather: Weather) -> tuple[list[list[render.RGB]], list[list[render.RGB]]]:
    return _frame(weather, 0), _frame(weather, 1)


def _frame(weather: Weather, step: int) -> list[list[render.RGB]]:
    canvas = Canvas()
    draw_wind(canvas, weather, step)
    draw_sky(canvas, weather, step)
    draw_precipitation(canvas, weather, step)

    # Numbers last, so nothing is drawn over them.
    temperature = str(round(weather.temperature))
    colour = temperature_colour(weather.temperature)
    for text, font in ((temperature + "°", BIG), (temperature, BIG), (temperature, SMALL)):
        if font.width(text) <= TEMPERATURE_WIDTH:
            canvas.text_right(19, 0, text, colour, font)
            break
    feels = str(round(weather.feels_like))
    canvas.text_right(19, 8, feels, temperature_colour(weather.feels_like))
    return canvas.grid()


TEMPERATURE_WIDTH = 11  # columns 9-19, next to the wind arrow
SKY_RIGHT = 11  # sun, moon and clouds stay left of the feels-like temperature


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
ARROW_CENTRE = (4, 3)  # of the 9x7 box in the top-left corner
# Arrow length in pixels per Beaufort force. 1 is a dot: calm.
ARROW_LENGTHS = [1, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 7, 7]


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


ARROW_BOX = (0, 0, 8, 6)  # left, top, right, bottom


def draw_wind(canvas: Canvas, weather: Weather, step: int) -> None:
    """In the second frame the arrow nudges one pixel forward, or drops its tail if a
    nudge would push it out of its corner."""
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

SUN = (
    ["...y...", "y.yyy.y", ".yyyyy.", ".yyyyy.", "y.yyy.y", "...y..."],
    ["y.....y", "..yyy..", ".yyyyy.", ".yyyyy.", "..yyy..", "y.....y"],
)
MOON = ["..yyy..", ".yy....", "yy.....", "yy.....", ".yy....", "..yyy.."]
STARS = ([(8, 8), (10, 11), (6, 13)], [(9, 9), (7, 11), (10, 13)])

SMALL_CLOUD = ["..ww..", ".wwww.", "wwwwww"]
BIG_CLOUD = ["...www...", ".wwwwwww.", "wwwwwwwww", ".wwwwwww."]

# (cloud, x, y) for increasing cloud cover; each moves one pixel right in frame two.
CLOUD_LAYOUTS = [
    (15, [(SMALL_CLOUD, 5, 9)]),
    (45, [(BIG_CLOUD, 2, 9)]),
    (75, [(BIG_CLOUD, 3, 8), (SMALL_CLOUD, 0, 11)]),
    (90, [(BIG_CLOUD, 3, 8), (BIG_CLOUD, 0, 10), (SMALL_CLOUD, 7, 11)]),
]

FOG = (
    ["wwwwwww.....", ".....wwwwwww", "............", "..wwwwwww...", "wwww....wwww", "..........."],
    [".wwwwwww....", "wwwww...wwww", "............", "...wwwwwww..", ".wwww....www", "..........."],
)


def clouds_for(cover: int) -> list[tuple[list[str], int, int]]:
    layout: list[tuple[list[str], int, int]] = []
    for threshold, clouds in CLOUD_LAYOUTS:
        if cover >= threshold:
            layout = clouds
    return layout


def draw_sky(canvas: Canvas, weather: Weather, step: int) -> None:
    sky = Clip(canvas, 0, 8, SKY_RIGHT, 13)
    if weather.code in FOG_CODES:
        sky.bitmap(0, 8, FOG[step % 2], SKY_PALETTE)
        return
    if weather.cloud_cover < 90:  # the sun or moon shows unless it is overcast
        if weather.is_day:
            sky.bitmap(0, 8, SUN[step % 2], SKY_PALETTE)
        else:
            sky.bitmap(0, 8, MOON, SKY_PALETTE)
            if weather.cloud_cover < 45:
                for x, y in STARS[step % 2]:
                    sky.set(x, y, WHITE)
    for cloud, x, y in clouds_for(weather.cloud_cover):
        sky.bitmap(x + step, y, cloud, SKY_PALETTE)


# Rain and snow ------------------------------------------------------------------------

PRECIPITATION_TOP = 14
PRECIPITATION_ROWS = 6
# Two drops per column, half the zone apart. A fixed shuffle decides which appear
# first, so a higher chance only ever adds drops.
DROP_SLOTS = [
    (x, (x * 2 + half * 3) % PRECIPITATION_ROWS) for x in range(0, 20, 2) for half in (0, 1)
]
random.Random(4).shuffle(DROP_SLOTS)

BOLT = ["..y", ".y.", "yyy", ".y.", "y.."]


def draw_precipitation(canvas: Canvas, weather: Weather, step: int) -> None:
    """Drops fall one pixel between frames. Snow is white; a storm adds lightning."""
    count = round(weather.rain_chance / 100 * len(DROP_SLOTS))
    snow = weather.code in SNOW_CODES
    zone = Clip(canvas, 0, PRECIPITATION_TOP, 19, 19)
    for x, row in DROP_SLOTS[:count]:
        y = PRECIPITATION_TOP + (row + step) % PRECIPITATION_ROWS
        zone.set(x + (row + step) % 2 if snow else x, y, WHITE if snow else BLUE)
        if not snow:  # rain falls as a short streak
            zone.set(x, y + 1, BLUE)
    if weather.code in THUNDER_CODES and step == 0:
        zone.bitmap(9, 14, BOLT, SKY_PALETTE)
