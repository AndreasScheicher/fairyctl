"""What the web app calls from JavaScript, via Pyodide. JSON strings in and out.

Python builds every packet, so the page only writes bytes over Web Bluetooth and
waits the given pauses. Pixels go to the page as the colours the curtain really
shows, each frame one hex string of 400 RRGGBB values (row by row).
"""

from __future__ import annotations

import json
from datetime import date

from fairyctl import catalog, flags, protocol
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import as_shown
from fairyctl.scenes import weather

LIVE_WEATHER = "weather/live"

# The frames last drawn for each id, so an upload sends exactly what the page shows.
_frames: dict[str, catalog.Frames] = {}


def light_settings() -> str:
    """The GATT characteristics and the choices the page offers."""
    return json.dumps(
        {
            "write": hf.WRITE_CHAR,
            "notify": hf.NOTIFY_CHAR,
            "effects": [effect.name.lower() for effect in curtain.Effect],
            "flags": sorted(flags.FLAGS),
            "presets": [hf.PRESET_MIN, hf.PRESET_MAX],
            "weather_query": weather.query(0, 0),
            "weather_url": weather.API_URL,
        }
    )


def items(today: str) -> str:
    """Every catalog item with its frames, for an ISO date such as '2026-12-01'."""
    day = date.fromisoformat(today)
    return json.dumps(
        [_describe(item.id, item, item.frames(day)) for item in catalog.ITEMS.values()]
    )


def live_weather(data: str, flag: str = "") -> str:
    """The weather scene for an Open-Meteo reply that the page fetched itself."""
    frames = weather.frames(weather.parse(json.loads(data)), flag=flag or None)
    item = catalog.Item(LIVE_WEATHER, "Weather", "live", lambda _: frames, weather.SPEED)
    return json.dumps(_describe(LIVE_WEATHER, item, frames))


def upload(item_id: str, brightness: int, speed: int, effect: str = "still") -> str:
    """The packets for an item drawn before, as [[hex, pause in seconds], ...]."""
    frames = _frames[item_id]
    steps = catalog.upload(frames, brightness, speed, curtain.Effect[effect.upper()])
    return _steps(steps)


def command(name: str, hue: int = 0, saturation: int = 100, brightness: int = 100) -> str:
    """A simple light command. Saturation and brightness are percentages."""
    level = hf.snap_brightness(brightness * 10)
    packets = {
        "on": lambda: hf.power(True),
        "off": lambda: hf.power(False),
        "color": lambda: hf.color(hue, saturation * 10, level),
        "preset": lambda: hf.preset(hue, level),  # `hue` carries the preset number
    }
    return _steps([(packets[name](), 0.0)])


def describe(hex_bytes: str) -> str:
    """A notification from the light, for the log."""
    return str(protocol.parse_notification(bytes.fromhex(hex_bytes)))


def _describe(item_id: str, item: catalog.Item, frames: catalog.Frames) -> dict:
    _frames[item_id] = frames
    return {
        "id": item_id,
        "group": item.group,
        "name": item.name,
        "speed": item.speed,
        "brightness": item.brightness,
        "frames": [_pixels(grid) for grid in frames],
    }


def _pixels(grid: curtain.Grid) -> str:
    return "".join(bytes(as_shown(rgb)).hex() for row in grid for rgb in row)


def _steps(steps: list[tuple[bytes, float]]) -> str:
    return json.dumps([[packet.hex(), pause] for packet, pause in steps])
