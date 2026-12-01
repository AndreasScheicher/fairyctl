"""Current weather from Open-Meteo (https://open-meteo.com), drawn as an animation.

Layout on the 20x20 curtain:

    rows 0-5     the sky now: clouds by the cloud cover, the sun in the top-left corner,
                 or the moon in its current phase with stars; an optional flag top right
    rows 7-11    if rain or snow is forecast: the rain timeline, one column per hour for
                 the next ten hours, now on the left, longer drops for a higher chance.
                 Otherwise the temperature curve for those hours, crawling to the right
    rows 13-19   temperature | feels-like temperature

It is an eight-frame loop, and the last frame leads straight back into the first.
Everything repeats every eight pixels or rows, so it comes round seamlessly. The wind
shows in how fast the clouds drift, not where it comes from: still when it is calm,
then one, two or three pixels per frame as the wind picks up.
"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fairyctl import flags, render
from fairyctl.render import BIG, BLUE, SMALL, WHITE, YELLOW, Canvas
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
    moon_phase: float = 0.5  # 0 new moon, 0.25 first quarter, 0.5 full, 0.75 last quarter
    southern: bool = False  # south of the equator, the moon is lit from the other side
    wind_direction: float = 270  # degrees the wind comes from: 270 is a westerly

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
        "wind_direction_10m",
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
            moon_phase=moon_phase(datetime.fromisoformat(current["time"])),
            southern=float(data.get("latitude", 0)) < 0,
            wind_direction=float(current.get("wind_direction_10m", 270)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise FetchError(f"unexpected weather data: {exc!r}") from None


def fetch(latitude: float, longitude: float) -> Weather:
    return parse(fetch_json(API_URL, query(latitude, longitude)))


NEW_MOON = datetime(2000, 1, 6, 18, 14)  # a known new moon
LUNAR_MONTH = 29.530588853  # days from one new moon to the next, on average


def moon_phase(when: datetime) -> float:
    """Where the moon is in its cycle, from 0 (new) through 0.5 (full) back to 1.
    Hours don't matter at this size, so neither does the time zone."""
    days = (when.replace(tzinfo=None) - NEW_MOON).total_seconds() / 86400
    return days / LUNAR_MONTH % 1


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
# The light loops FRAMES pictures (eight is the most it plays). Everything comes round
# after FRAMES frames, so the last frame leads straight back into the first and nothing
# jumps: the clouds and the temperature snake repeat every FRAMES pixels, and the rain
# every FRAMES rows.

FRAMES = 8
WIDTH = 20
SPEED = 75  # the light's animation speed (0-100); 75 suits falling rain

# Pixels per frame that the clouds drift, per Beaufort force.
DRIFT = [0, 1, 1, 1, 2, 2, 2, 3, 3, 3, 3, 3, 3]


def force(weather: Weather) -> int:
    return min(weather.beaufort, 12)


def drift(weather: Weather, step: int) -> int:
    """How far the clouds have moved right in this frame."""
    return step * DRIFT[force(weather)]


# Drawing -----------------------------------------------------------------------------

SKY_TOP = 0
CLOUD_BOTTOM = 5  # the sky uses rows 0-5, and row 6 stays empty
TIMELINE_TOP = 7  # rows 7-11: the rain timeline or the temperature snake
TIMELINE_BOTTOM = 11
NUMBERS_TOP = 13  # the numbers use rows 13-19, below an empty row
NUMBERS_BOTTOM = 19

FLAG_LEFT = WIDTH - flags.WIDTH
FLAG_SHOWN = 2  # frames in a row where the clouds leave the flag alone


def frames(
    weather: Weather, flag: str | None = None, flag_behind: bool = False
) -> tuple[list[list[render.RGB]], ...]:
    """The animation. `flag` is a country code from fairyctl.flags. With `flag_behind`,
    clouds pass in front of it, except in the FLAG_SHOWN frames where they cover it
    least, so it can always be read."""
    bitmap = flags.flag(flag) if flag else None
    in_front = clearest_frames(weather) if flag_behind else set(range(FRAMES))
    return tuple(_frame(weather, step, bitmap, step in in_front) for step in range(FRAMES))


def _frame(
    weather: Weather, step: int, flag: tuple[str, ...] | None, flag_in_front: bool
) -> list[list[render.RGB]]:
    canvas = Canvas()
    if flag and not flag_in_front:
        canvas.bitmap(FLAG_LEFT, SKY_TOP, flag, flags.PALETTE)
    sky = sky_tile(weather)
    if sky is None or sky in THIN_CLOUDS:  # thick clouds and fog hide them
        draw_sun_or_moon(canvas, weather, step)
    if sky:
        draw_tiled(canvas, drift(weather, step), CLOUD_BOTTOM - len(sky) + 1, sky)
    if flag and flag_in_front:
        draw_flag(canvas, flag)
    if weather.rain_ahead:
        draw_precipitation(canvas, weather, step)
        if weather.code in THUNDER_CODES and step == 0:
            canvas.bitmap(WIDTH // 2 - 1, TIMELINE_TOP, BOLT, SKY_PALETTE)
    elif weather.temperature_hours:
        draw_snake(canvas, weather.temperature_hours, step)
    draw_numbers(canvas, weather)
    return canvas.grid()


def draw_flag(canvas: Canvas, flag: tuple[str, ...]) -> None:
    """The flag in the top-right corner, with a dark edge so it stands out from the sky
    passing behind it."""
    canvas.fill(FLAG_LEFT - 1, SKY_TOP, flags.WIDTH + 1, flags.HEIGHT + 1, render.OFF)
    canvas.bitmap(FLAG_LEFT, SKY_TOP, flag, flags.PALETTE)


def clearest_frames(weather: Weather) -> set[int]:
    """The FLAG_SHOWN frames in a row (round the loop) with the least cloud where the
    flag is. In those, the flag is drawn in front."""
    sky = sky_tile(weather)

    def covered(step: int) -> int:
        if sky is None:
            return 0
        top = CLOUD_BOTTOM - len(sky) + 1
        offset = drift(weather, step)
        return sum(
            sky[y - top][(x - offset) % len(sky[0])] != "."
            for y in range(max(top, SKY_TOP), SKY_TOP + flags.HEIGHT)
            for x in range(FLAG_LEFT, WIDTH)
        )

    def window(start: int) -> list[int]:
        return [(start + i) % FRAMES for i in range(FLAG_SHOWN)]

    best = min(range(FRAMES), key=lambda start: sum(covered(s) for s in window(start)))
    return set(window(best))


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


def draw_tiled(canvas: Canvas, offset: int, top: int, tile: tuple[str, ...]) -> None:
    """Fill the width with a tile repeated side by side, moved `offset` pixels right."""
    for dy, row in enumerate(tile):
        for x in range(WIDTH):
            if row[(x - offset) % len(row)] != ".":
                canvas.set(x, top + dy, WHITE)


# Sky ----------------------------------------------------------------------------------

SKY_PALETTE = {"y": YELLOW, "w": WHITE}

# Clouds are tiles FRAMES pixels wide, repeated across the sky, with their bottom on
# CLOUD_BOTTOM. More cloud cover means more and bigger clouds.
Tile = tuple[str, ...]

FEW = (
    "..ww....",
    ".wwww.w.",
    "wwwwwww.",
)
SCATTERED = (
    "..ww....",
    ".wwwww..",
    "wwwwwww.",
    "wwwwwww.",
)
BROKEN = (
    "..www...",
    ".wwwww.w",
    "wwwwwwww",
    "wwwwwwww",
    "wwwwwwww",
    ".wwwwww.",
)
OVERCAST = (
    "..ww....",
    ".wwww.ww",
    "wwwwwwww",
    "wwwwwwww",
    "wwwwwwww",
    "wwwwwwww",
)
CLOUD_SIZES = [(15, FEW), (40, SCATTERED), (65, BROKEN), (85, OVERCAST)]  # (lowest cover %)
THIN_CLOUDS = (FEW, SCATTERED)  # the sun, moon and stars still show between these
FOG = (  # bands of mist, a tile like the clouds
    "wwwww...",
    "........",
    "..wwwww.",
    "........",
    "w...wwww",
    "........",
)

# A quarter of the sun, its centre on the corner pixel. The rays turn, every other
# frame: the straight ones, then the ones between.
SUN_DISC = [(x, y) for y in range(4) for x in range(4) if x * x + y * y <= 12]
SUN_RAYS = (
    [(5, 0), (6, 0), (4, 4), (5, 5), (0, 5)],
    [(5, 2), (6, 2), (2, 5), (3, 4)],
)

MOON_LEFT = 2
MOON_SIZE = 6
MOON_SHADOW = render.hue(255)  # the curtain has no dark colours; deep blue reads darkest
STARS = (  # around the moon, twinkling in turns
    ((12, 1), (17, 3), (9, 4), (11, 5), (15, 5)),
    ((13, 2), (18, 1), (16, 5), (10, 0), (0, 5)),
    ((11, 3), (15, 0), (18, 4), (9, 1), (13, 5)),
    ((10, 5), (16, 2), (19, 4), (12, 4), (0, 0)),
)


def sky_tile(weather: Weather) -> Tile | None:
    """Fog, clouds by the cloud cover, or None for a clear sky."""
    if weather.code in FOG_CODES:
        return FOG
    cover = weather.cloud_cover
    if weather.code in PRECIPITATION_CODES:
        cover = max(cover, CLOUD_SIZES[1][0])  # rain or snow now needs clouds to fall from
    chosen = None
    for threshold, cloud in CLOUD_SIZES:
        if cover >= threshold:
            chosen = cloud
    return chosen


def draw_sun_or_moon(canvas: Canvas, weather: Weather, step: int) -> None:
    """The sun in the top-left corner, or the moon in its phase with twinkling stars.
    Clouds are drawn after them, so they pass in front."""
    if weather.is_day:
        for x, y in SUN_DISC + SUN_RAYS[step // 2 % 2]:
            canvas.set(x, SKY_TOP + y, YELLOW)
        return
    for (x, y), lit in moon_pixels(weather.moon_phase, weather.southern).items():
        canvas.set(MOON_LEFT + x, SKY_TOP + y, YELLOW if lit else MOON_SHADOW)
    for x, y in STARS[step // 2 % len(STARS)]:
        if x < FLAG_LEFT - 1 or y > flags.HEIGHT:  # never where a flag may be
            canvas.set(x, SKY_TOP + y, WHITE)


def moon_pixels(phase: float, southern: bool = False) -> dict[tuple[int, int], bool]:
    """The moon's disc as {(x, y): lit}. In the northern hemisphere a waxing moon is
    lit on the right; south of the equator, on the left."""
    middle = (MOON_SIZE - 1) / 2
    radius = MOON_SIZE / 2
    edge = math.cos(2 * math.pi * phase)  # where the shadow line crosses, from -1 to 1
    pixels = {}
    for y in range(MOON_SIZE):
        for x in range(MOON_SIZE):
            u, v = (x - middle) / radius, (y - middle) / radius
            if u * u + v * v > 1:
                continue
            half_width = math.sqrt(1 - v * v)
            if southern:
                u = -u
            pixels[x, y] = u > edge * half_width if phase < 0.5 else u < -edge * half_width
    return pixels


# Rain timeline ------------------------------------------------------------------------
#
# Every hour gets a column (every other pixel, so they stay apart), and in it drops
# fall one row per frame through rows 7-11, one drop every DROP_PERIOD rows. A drop
# is one pixel long for up to 25% chance, two for up to 50%, three for up to 75% and
# four above that. Snow falls half as fast, while the clouds keep their pace: one
# flake every SNOW_PERIOD rows, or two above 50%.

HOUR_WIDTH = WIDTH // FORECAST_HOURS
DROP_PERIOD = FRAMES  # rain falls through exactly once per loop
SNOW_PERIOD = FRAMES // 2  # snow moves a row every other frame
BOLT = ("..y", ".y.", "yyy", ".y.", "y..")


def drop_length(chance: int) -> int:
    return min(4, math.ceil(chance / 25))


def draw_precipitation(canvas: Canvas, weather: Weather, step: int) -> None:
    snow = weather.code in SNOW_CODES
    for hour, chance in enumerate(weather.rain_hours[:FORECAST_HOURS]):
        length = drop_length(chance)
        if not length:
            continue
        for row in range(TIMELINE_TOP, TIMELINE_BOTTOM + 1):
            fallen = row - TIMELINE_TOP - hour * 3  # staggered per hour
            if snow:
                offset = (fallen - step // 2) % SNOW_PERIOD
                if offset == 0 or (length > 2 and offset == SNOW_PERIOD // 2):
                    canvas.set(hour * HOUR_WIDTH, row, WHITE)
            elif (fallen - step) % DROP_PERIOD < length:
                canvas.set(hour * HOUR_WIDTH, row, BLUE)


# Temperature snake --------------------------------------------------------------------
#
# With no rain or snow ahead, the timeline rows show the temperature for the same ten
# hours, two columns per hour, now on the left: higher up when it is warmer, in the
# colour of each temperature. Gaps crawl along it to the right, towards later, so it
# moves like a snake.

SNAKE_LENGTH = 6  # lit columns in every FRAMES; the rest is the gap


def snake_rows(temperatures: tuple[float, ...]) -> list[tuple[int, float]]:
    """(row, temperature) for every column. One row per degree when the day fits in
    the rows, centred; otherwise squeezed to fill them."""
    hours = list(temperatures[:FORECAST_HOURS])
    columns = []
    for x in range(WIDTH):
        hour, part = divmod(x / HOUR_WIDTH, 1)
        now = hours[min(int(hour), len(hours) - 1)]
        later = hours[min(int(hour) + 1, len(hours) - 1)]
        columns.append(now + (later - now) * part)
    low, high = min(columns), max(columns)
    rows = TIMELINE_BOTTOM - TIMELINE_TOP
    if high - low <= rows:
        bottom = TIMELINE_BOTTOM - (rows - (high - low)) / 2
        return [(round(bottom - (t - low)), t) for t in columns]
    return [(round(TIMELINE_BOTTOM - (t - low) / (high - low) * rows), t) for t in columns]


def draw_snake(canvas: Canvas, temperatures: tuple[float, ...], step: int) -> None:
    previous = None
    for x, (y, celsius) in enumerate(snake_rows(temperatures)):
        rows = [y]
        if previous is not None and abs(y - previous) > 1:  # keep a steep hour in one piece
            towards = 1 if y > previous else -1
            rows = list(range(previous + towards, y + towards, towards))
        if (x - step) % FRAMES < SNAKE_LENGTH:
            for row in rows:
                canvas.set(x, row, temperature_colour(celsius))
        previous = y
