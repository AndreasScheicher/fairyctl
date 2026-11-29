"""Current weather from Open-Meteo (https://open-meteo.com), drawn as an animation.

Layout on the 20x20 curtain:

    rows 0-6     the sky now: a cloud sized by the cloud cover, or the sun or the moon
    rows 7-11    the rain timeline: one column per hour for the next ten hours, now on
                 the left; longer drops for a higher chance
    rows 13-19   temperature | feels-like temperature (or, as an option, a curve of the
                 temperature for the same ten hours in half of the frames)

When no rain is forecast, the sun, moon and stars use the timeline rows too. A small
flag in the top-right corner can say which place it is.

It is an eight-frame loop, and the last frame leads straight back into the first, so
rain falls continuously. The wind shows in how things move, not where it comes from:
a calm sky is still, a light wind sways the cloud, and from Beaufort 5 the whole sky
scrolls. Without rain, gust lines streak across the empty sky, more and longer ones
with more wind.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from typing import Any

from fairyctl import flags, render
from fairyctl.render import BIG, BLUE, CYAN, SMALL, WHITE, YELLOW, Canvas
from fairyctl.web import FetchError, fetch_json

API_URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_HOURS = 10  # one rain column per hour, starting with the current hour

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
    code: int  # WMO weather code
    is_day: bool
    rain_hours: tuple[int, ...] = ()  # chance of rain in %, per hour from now
    temperature_hours: tuple[float, ...] = ()  # °C, per hour from now

    @property
    def beaufort(self) -> int:
        return bisect.bisect_right(BEAUFORT_LIMITS, self.wind_speed)

    @property
    def rain_ahead(self) -> bool:
        return any(self.rain_hours)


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
        "hourly": "precipitation_probability,temperature_2m",
        "forecast_hours": FORECAST_HOURS,
        "wind_speed_unit": "ms",
        "timezone": "auto",
    }


def parse(data: dict[str, Any]) -> Weather:
    try:
        current = data["current"]
        hourly = data["hourly"]
        temperature = float(current["temperature_2m"])
        rain = hourly["precipitation_probability"][:FORECAST_HOURS]
        temperatures: list[float] = []
        for value in hourly.get("temperature_2m", [])[:FORECAST_HOURS]:
            # a missing hour repeats the one before, so the curve keeps its place
            previous = temperatures[-1] if temperatures else temperature
            temperatures.append(previous if value is None else float(value))
        return Weather(
            temperature=temperature,
            feels_like=float(current["apparent_temperature"]),
            wind_speed=float(current["wind_speed_10m"]),
            cloud_cover=int(current["cloud_cover"]),
            code=int(current["weather_code"]),
            is_day=bool(current["is_day"]),
            rain_hours=tuple(int(p) if p is not None else 0 for p in rain),
            temperature_hours=tuple(temperatures),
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
# The light loops FRAMES pictures (eight is the most it plays). Everything moves so
# that the last frame leads straight back into the first: drops come round every
# DROP_PERIOD rows, and a scrolling sky moves round the WIDTH once or twice per loop.

FRAMES = 8
WIDTH = 20
FAST_WIND = 8  # from this Beaufort force, the sky and the gusts go round twice per loop
SPEED = 75  # the light's animation speed, 0-100: how quickly it switches frames


def scroll(laps: int) -> tuple[int, ...]:
    """Offsets that move `laps` times round the width in FRAMES nearly even steps."""
    return tuple(step * laps * WIDTH // FRAMES for step in range(FRAMES))


# Cloud offset in each frame, per Beaufort force: still, a gentle sway, or (from
# force 5) the whole sky scrolling right.
STILL = (0,) * FRAMES
SWAY = (0, 0, 1, 1, 1, 1, 0, 0)
WIDE_SWAY = (0, 1, 2, 2, 2, 2, 1, 0)
SCROLL = scroll(1)
FAST_SCROLL = scroll(2)
CLOUD_PATHS = [STILL, SWAY, SWAY, WIDE_SWAY, WIDE_SWAY] + [SCROLL] * 3 + [FAST_SCROLL] * 5

GUSTS = [0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 5, 5, 5]  # gust lines in an empty sky
GUST_LENGTH = [0, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 6, 6]


def force(weather: Weather) -> int:
    return min(weather.beaufort, 12)


def cloud_path(weather: Weather) -> tuple[int, ...]:
    return CLOUD_PATHS[force(weather)]


# Drawing -----------------------------------------------------------------------------

SKY_TOP = 0
CLOUD_BOTTOM = 6  # every cloud's flat bottom sits on this row
RAIN_TOP = CLOUD_BOTTOM + 1
SKY_BOTTOM = 11  # rows 7-11 are the rain timeline
NUMBERS_TOP = 13  # the numbers use rows 13-19, below an empty row
NUMBERS_BOTTOM = 19


def frames(
    weather: Weather, curve: bool = False, flag: str | None = None
) -> tuple[list[list[render.RGB]], ...]:
    """The animation. With `curve`, the second half of the loop shows the temperature
    curve instead of the numbers. `flag` is a country code from fairyctl.flags."""
    bitmap = flags.flag(flag) if flag else None
    return tuple(_frame(weather, step, curve, bitmap) for step in range(FRAMES))


def _frame(
    weather: Weather, step: int, curve: bool, flag: tuple[str, ...] | None
) -> list[list[render.RGB]]:
    canvas = Canvas()
    sky_bottom = CLOUD_BOTTOM if weather.rain_ahead else SKY_BOTTOM
    cloud = None
    if weather.code in FOG_CODES:
        fog = FOG[: sky_bottom - SKY_TOP + 1]
        draw_wrapped(canvas, cloud_path(weather)[step], SKY_TOP, fog, SKY_PALETTE)
    else:
        cloud = cloud_for(weather)
        draw_sun_or_moon(canvas, weather, step, cloud)
        if cloud:
            x = cloud.x + cloud_path(weather)[step]
            draw_wrapped(canvas, x, cloud.top, cloud.rows, SKY_PALETTE)
        draw_gusts(canvas, weather, step, gust_area(cloud, weather.rain_ahead))
    draw_precipitation(canvas, weather, step)
    if cloud and weather.code in THUNDER_CODES and step == 0:
        x = cloud.x + cloud_path(weather)[step] + cloud.underside[len(cloud.underside) // 2]
        draw_wrapped(canvas, x - 1, RAIN_TOP, BOLT, SKY_PALETTE)
    if flag:
        draw_flag(canvas, flag)
    if curve and weather.temperature_hours and step >= FRAMES // 2:
        draw_curve(canvas, weather.temperature_hours)
    else:
        draw_numbers(canvas, weather)
    return canvas.grid()


def draw_flag(canvas: Canvas, flag: tuple[str, ...]) -> None:
    """The flag in the top-right corner, with a dark edge so it stands out from the sky
    passing behind it."""
    left = WIDTH - flags.WIDTH
    canvas.fill(left - 1, SKY_TOP, flags.WIDTH + 1, flags.HEIGHT + 1, render.OFF)
    canvas.bitmap(left, SKY_TOP, flag, flags.PALETTE)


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
        """The columns of its flat bottom, relative to x: where lightning strikes from."""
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
    x=7,  # on the right, with the small sun peeking out on its left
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

BIG_SUN = (  # 11x11, for a clear sky with no rain ahead; the rays pulse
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
SMALL_SUN = (  # 7x6, behind a small cloud or above the rain timeline
    ("...y...", "y.yyy.y", ".yyyyy.", ".yyyyy.", "y.yyy.y", "...y..."),
    ("y.....y", "..yyy..", ".yyyyy.", ".yyyyy.", "..yyy..", "y.....y"),
)
BIG_MOON = ("..yyyy.", ".yy....", "yy.....", "yy.....", "yy.....", "yy.....", ".yy....", "..yyyy.")
SMALL_MOON = ("..yyy", ".yy..", "yy...", "yy...", ".yy..", "..yyy")
STARS = (  # around the moon, twinkling in turns
    ((12, 1), (17, 3), (19, 0), (14, 7), (1, 10), (17, 10)),
    ((13, 2), (18, 1), (16, 5), (19, 8), (3, 10), (13, 10)),
    ((11, 3), (15, 0), (18, 6), (6, 11), (12, 8), (9, 1)),
    ((10, 5), (16, 2), (19, 4), (15, 9), (0, 11), (11, 11)),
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
PULSE = (0, 0, 0, 0, 1, 1, 1, 1)  # which sun picture each frame shows: rays long, then short


def cloud_for(weather: Weather) -> Cloud | None:
    cover = weather.cloud_cover
    if weather.code in PRECIPITATION_CODES:
        cover = max(cover, CLOUD_SIZES[0][0])  # rain or snow now needs a cloud to fall from
    chosen = None
    for threshold, cloud in CLOUD_SIZES:
        if cover >= threshold:
            chosen = cloud
    return chosen


def draw_sun_or_moon(canvas: Canvas, weather: Weather, step: int, cloud: Cloud | None) -> None:
    """The sun or the moon in a clear sky, small if the rain timeline needs the rows
    below; a small sun behind a small cloud, and none behind a big one."""
    if cloud in (BIG_CLOUD, OVERCAST):
        return
    if weather.is_day:
        if cloud is not None:
            canvas.bitmap(1, SKY_TOP, SMALL_SUN[PULSE[step]], SKY_PALETTE)
        elif weather.rain_ahead:
            canvas.bitmap(2, SKY_TOP, SMALL_SUN[PULSE[step]], SKY_PALETTE)
        else:
            canvas.bitmap(0, SKY_TOP, BIG_SUN[PULSE[step]], SKY_PALETTE)
        return
    moon = SMALL_MOON if weather.rain_ahead else BIG_MOON
    canvas.bitmap(2, SKY_TOP + (0 if weather.rain_ahead else 1), moon, SKY_PALETTE)
    if weather.cloud_cover < 50:
        bottom = CLOUD_BOTTOM if weather.rain_ahead else SKY_BOTTOM
        for x, y in STARS[step // 2 % len(STARS)]:
            if y <= bottom:
                canvas.set(x, y, WHITE)


# Rain timeline ------------------------------------------------------------------------
#
# Every hour gets a column (every other pixel, so they stay apart), and in it drops
# fall one row per frame through rows 7-11, one drop every DROP_PERIOD rows. A drop
# is one pixel long for up to 25% chance, two for up to 50%, three for up to 75% and
# four above that. Snow falls as dotted flakes.

HOUR_WIDTH = WIDTH // FORECAST_HOURS
DROP_PERIOD = FRAMES  # so each drop falls through exactly once per loop
BOLT = ("..y", ".y.", "yyy", ".y.", "y..")


def drop_length(chance: int) -> int:
    return min(4, math.ceil(chance / 25))


def draw_precipitation(canvas: Canvas, weather: Weather, step: int) -> None:
    snow = weather.code in SNOW_CODES
    for hour, chance in enumerate(weather.rain_hours[:FORECAST_HOURS]):
        length = drop_length(chance)
        top = hour * 3 + step  # how far the drop has fallen; staggered per hour
        for row in range(RAIN_TOP, SKY_BOTTOM + 1):
            offset = (row - RAIN_TOP - top) % DROP_PERIOD
            if snow and offset % 2 == 0 and offset < 2 * length:
                canvas.set(hour * HOUR_WIDTH, row, WHITE)
            elif not snow and offset < length:
                canvas.set(hour * HOUR_WIDTH, row, BLUE)


# Temperature curve --------------------------------------------------------------------


def draw_curve(canvas: Canvas, temperatures: tuple[float, ...]) -> None:
    """The temperature per hour as a line in the number rows, under the rain timeline.
    One row per degree if it fits, otherwise stretched over the rows; each hour has
    the colour of its temperature."""
    hours = [round(t) for t in temperatures[:FORECAST_HOURS]]
    low, high = min(hours), max(hours)
    rows = NUMBERS_BOTTOM - NUMBERS_TOP
    for hour, degrees in enumerate(hours):
        if high - low <= rows:
            y = NUMBERS_BOTTOM - (rows - (high - low)) // 2 - (degrees - low)
        else:
            y = NUMBERS_BOTTOM - round((degrees - low) / (high - low) * rows)
        for dx in range(HOUR_WIDTH):
            canvas.set(hour * HOUR_WIDTH + dx, y, temperature_colour(degrees))


# Gusts --------------------------------------------------------------------------------

# Where gust lines start, as (x, row in the area); a fixed list keeps them spread out.
GUST_STARTS = [(1, 1), (5, 4), (0, 7), (4, 10), (2, 2), (6, 6), (3, 9), (7, 0)]


@dataclass(frozen=True)
class Area:
    left: int
    top: int
    right: int
    bottom: int


def gust_area(cloud: Cloud | None, rain_ahead: bool) -> Area | None:
    """Empty sky for gusts: beside a clear-sky sun or moon, or under a dry cloud."""
    if cloud is None:
        return Area(WIDTH // 2, SKY_TOP, WIDTH - 1, CLOUD_BOTTOM if rain_ahead else SKY_BOTTOM)
    if rain_ahead:
        return None  # the timeline is under the cloud; its movement shows the wind
    return Area(0, CLOUD_BOTTOM + 2, WIDTH - 1, SKY_BOTTOM)


def draw_gusts(canvas: Canvas, weather: Weather, step: int, area: Area | None) -> None:
    """Short lines that race right, round their area once per loop, or twice in a
    strong wind."""
    if area is None or not GUSTS[force(weather)]:
        return
    width = area.right - area.left + 1
    height = area.bottom - area.top + 1
    laps = 2 if force(weather) >= FAST_WIND else 1
    starts = [(x % width, y) for x, y in GUST_STARTS if y < height]
    for x, y in starts[: GUSTS[force(weather)]]:
        start = x + step * laps * width // FRAMES
        for dx in range(GUST_LENGTH[force(weather)]):
            canvas.set(area.left + (start + dx) % width, area.top + y, CYAN)
