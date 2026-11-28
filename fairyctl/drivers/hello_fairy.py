"""Driver for Hello Fairy Bluetooth LED lights.

Builds the packets to write to WRITE_CHAR. Values use the light's own units:
hue 0-359, saturation 0-1000, brightness 100-1000 in steps of 100.
"""

from __future__ import annotations

import colorsys

from fairyctl import protocol

WRITE_CHAR = "49535343-8841-43f4-a8d4-ecbe34729bb3"
NOTIFY_CHAR = "49535343-1e4d-4bd9-ba61-23c647249616"

CMD_POWER = 0x02
CMD_LIGHT = 0x03
MODE_COLOR = 0x01
MODE_PRESET = 0x02

HUE_MAX = 359
SATURATION_MAX = 1000
BRIGHTNESS_MIN = 100
BRIGHTNESS_MAX = 1000
BRIGHTNESS_STEP = 100
PRESET_MIN = 1
PRESET_MAX = 58

# The power packet checksum is confirmed on real lights; the colour and preset
# checksum is not yet. If the lights ignore those packets, change this one line.
COLOR_PRESET_CHECKSUM: protocol.Checksum = protocol.checksum


def power(on: bool) -> bytes:
    return protocol.frame(CMD_POWER, bytes([1 if on else 0]))


def color(hue: int, saturation: int = SATURATION_MAX, brightness: int = BRIGHTNESS_MAX) -> bytes:
    _check_range("hue", hue, 0, HUE_MAX)
    _check_range("saturation", saturation, 0, SATURATION_MAX)
    _check_brightness(brightness)
    payload = (
        bytes([MODE_COLOR])
        + protocol.u16be(hue)
        + protocol.u16be(saturation)
        + protocol.u16be(brightness)
    )
    return protocol.frame(CMD_LIGHT, payload, checksum_fn=COLOR_PRESET_CHECKSUM)


def preset(number: int, brightness: int = BRIGHTNESS_MAX) -> bytes:
    _check_range("preset", number, PRESET_MIN, PRESET_MAX)
    _check_brightness(brightness)
    payload = bytes([MODE_PRESET, number]) + protocol.u16be(brightness)
    return protocol.frame(CMD_LIGHT, payload, checksum_fn=COLOR_PRESET_CHECKSUM)


def snap_brightness(value: float) -> int:
    """Round to the nearest valid brightness (100, 200, ... 1000)."""
    snapped = round(value / BRIGHTNESS_STEP) * BRIGHTNESS_STEP
    return min(max(snapped, BRIGHTNESS_MIN), BRIGHTNESS_MAX)


def rgb_to_hsb(red: int, green: int, blue: int) -> tuple[int, int, int]:
    """Convert 0-255 RGB to (hue, saturation, brightness) in the light's units."""
    for name, value in (("red", red), ("green", green), ("blue", blue)):
        _check_range(name, value, 0, 255)
    h, s, v = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    return round(h * 360) % 360, round(s * SATURATION_MAX), snap_brightness(v * BRIGHTNESS_MAX)


def _check_range(name: str, value: int, low: int, high: int) -> None:
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")


def _check_brightness(value: int) -> None:
    _check_range("brightness", value, BRIGHTNESS_MIN, BRIGHTNESS_MAX)
    if value % BRIGHTNESS_STEP:
        raise ValueError(f"brightness must be a multiple of {BRIGHTNESS_STEP}, got {value}")
