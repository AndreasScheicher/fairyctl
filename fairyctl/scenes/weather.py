"""Current weather from Open-Meteo (https://open-meteo.com), drawn as a two-frame animation.

Layout on the 20x20 curtain:

    rows 0-7    weather icon (animated) | temperature in big digits
    rows 9-13   feels-like temperature  | wind in Beaufort
    rows 15-19  chance of rain in the next hours
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from typing import Any

from fairyctl import render
from fairyctl.render import BIG, BLUE, CYAN, ORANGE, RED, SMALL, WHITE, YELLOW, Canvas
from fairyctl.web import FetchError, fetch_json

API_URL = "https://api.open-meteo.com/v1/forecast"
RAIN_HOURS = 2  # rain chance is the highest of this many hours, starting now

# Upper limits of Beaufort 0-11 in m/s; anything above is 12.
BEAUFORT_LIMITS = [0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8, 24.5, 28.5, 32.7]


@dataclass(frozen=True)
class Weather:
    temperature: float  # °C
    feels_like: float  # °C
    wind_speed: float  # m/s
    rain_chance: int  # %
    code: int  # WMO weather code
    is_day: bool

    @property
    def beaufort(self) -> int:
        return bisect.bisect_right(BEAUFORT_LIMITS, self.wind_speed)


def query(latitude: float, longitude: float) -> dict[str, Any]:
    return {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,apparent_temperature,wind_speed_10m,weather_code,is_day",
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
            rain_chance=int(max(rain, default=0)),
            code=int(current["weather_code"]),
            is_day=bool(current["is_day"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected weather data: {exc!r}") from None


def fetch(latitude: float, longitude: float) -> Weather:
    return parse(fetch_json(API_URL, query(latitude, longitude)))


# Drawing -----------------------------------------------------------------------------


def temperature_colour(celsius: float) -> render.RGB:
    """Blue at -5 °C and below, through green, to red at 30 °C and above."""
    clamped = min(max(celsius, -5.0), 30.0)
    return render.hue(240 - (clamped + 5) / 35 * 240)


def wind_colour(beaufort: int) -> render.RGB:
    if beaufort >= 8:
        return RED
    if beaufort >= 6:
        return ORANGE
    return WHITE


def frames(weather: Weather) -> tuple[list[list[render.RGB]], list[list[render.RGB]]]:
    """Two pictures that differ only in the icon, so the light animates it."""
    return _frame(weather, 0), _frame(weather, 1)


def _frame(weather: Weather, step: int) -> list[list[render.RGB]]:
    canvas = Canvas()
    canvas.bitmap(0, 0, icon(weather.code, weather.is_day, step), ICON_PALETTE)

    temperature = str(round(weather.temperature))
    colour = temperature_colour(weather.temperature)
    for text, font in ((temperature + "°", BIG), (temperature, BIG), (temperature, SMALL)):
        if font.width(text) <= 11:
            canvas.text_right(19, 0, text, colour, font)
            break

    # Feels like on the left, wind on the right. Drop their little icons if they collide.
    feels = str(round(weather.feels_like))
    bft = str(weather.beaufort)
    person = wind = ICON_GAP
    if person + SMALL.width(feels) + 1 + wind + SMALL.width(bft) > canvas.width:
        person = 0
    if person + SMALL.width(feels) + 1 + wind + SMALL.width(bft) > canvas.width:
        wind = 0
    if person:
        canvas.text(0, 9, "p", WHITE)
    canvas.text(person, 9, feels, temperature_colour(weather.feels_like))
    bft_left = canvas.text_right(19, 9, bft, wind_colour(weather.beaufort))
    if wind:
        canvas.text(bft_left - wind, 9, "w", CYAN)

    canvas.text(0, 15, "d", BLUE)
    canvas.text(ICON_GAP, 15, f"{weather.rain_chance}%", BLUE)
    return canvas.grid()


ICON_GAP = SMALL.width("p") + 1  # a small icon plus one blank column


# Icons: 9x8 pixels, two frames each. y = yellow, w = white, b = blue.

ICON_PALETTE = {"y": YELLOW, "w": WHITE, "b": BLUE}

SUN = (
    [
        "....y....",
        ".y.....y.",
        "...yyy...",
        "y.yyyyy.y",
        "y.yyyyy.y",
        "...yyy...",
        ".y.....y.",
        "....y....",
    ],
    [
        "y.......y",
        ".........",
        "...yyy...",
        "..yyyyy..",
        "..yyyyy..",
        "...yyy...",
        ".........",
        "y.......y",
    ],
)
MOON = (
    [
        "...yyy...",
        "..yy...w.",
        ".yy......",
        ".yy......",
        ".yy......",
        ".yy...w..",
        "..yy.....",
        "...yyy...",
    ],
    [
        "...yyy...",
        "..yy.....",
        ".yy....w.",
        ".yy......",
        ".yy..w...",
        ".yy......",
        "..yy...w.",
        "...yyy...",
    ],
)
CLOUD = (
    [
        ".........",
        "...www...",
        "..wwwww..",
        ".wwwwwww.",
        "wwwwwwwww",
        "wwwwwwwww",
        ".wwwwwww.",
        ".........",
    ],
    [
        ".........",
        "....www..",
        "...wwwww.",
        "..wwwwwww",
        ".wwwwwwww",
        ".wwwwwwww",
        "..wwwwwww",
        ".........",
    ],
)
PARTLY = (
    [
        "......y..",
        "....y.y.y",
        ".....yyy.",
        "..www.yy.",
        ".wwwww...",
        "wwwwwww..",
        ".wwwww...",
        ".........",
    ],
    [
        ".....y..y",
        "......y..",
        ".....yyy.",
        "..wwwyyy.",
        ".wwwww...",
        "wwwwwww..",
        ".wwwww...",
        ".........",
    ],
)
RAIN = (
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        ".........",
        ".b..b..b.",
        "...b..b..",
        ".b..b..b.",
    ],
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        "...b..b..",
        ".b..b..b.",
        "...b..b..",
        ".........",
    ],
)
DRIZZLE = (
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        ".........",
        "..b...b..",
        ".........",
        "....b....",
    ],
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        "....b....",
        ".........",
        "..b...b..",
        ".........",
    ],
)
SNOW = (
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        ".........",
        ".w..w..w.",
        ".........",
        "...w..w..",
    ],
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        "...w..w..",
        ".........",
        ".w..w..w.",
        ".........",
    ],
)
THUNDER = (
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        "....yy...",
        "...yy....",
        "....yy...",
        "...y.....",
    ],
    [
        "...www...",
        ".wwwwwww.",
        "wwwwwwwww",
        ".wwwwwww.",
        ".........",
        ".........",
        ".........",
        ".........",
    ],
)
FOG = (
    [
        ".........",
        "wwwwww...",
        ".........",
        "..wwwwwww",
        ".........",
        "wwwwww...",
        ".........",
        "..wwwwwww",
    ],
    [
        ".........",
        "..wwwwwww",
        ".........",
        "wwwwww...",
        ".........",
        "..wwwwwww",
        ".........",
        "wwwwww...",
    ],
)


def icon(code: int, is_day: bool, step: int) -> list[str]:
    """The icon for a WMO weather code, frame `step` (0 or 1)."""
    if code == 0:
        pictures = SUN if is_day else MOON
    elif code in (1, 2):
        pictures = PARTLY if is_day else MOON
    elif code in (45, 48):
        pictures = FOG
    elif code in (51, 53, 55, 56, 57):
        pictures = DRIZZLE
    elif code in (71, 73, 75, 77, 85, 86):
        pictures = SNOW
    elif code in (95, 96, 99):
        pictures = THUNDER
    elif code in (61, 63, 65, 66, 67, 80, 81, 82):
        pictures = RAIN
    else:  # 3 = overcast, and anything unknown
        pictures = CLOUD
    return pictures[step % 2]
