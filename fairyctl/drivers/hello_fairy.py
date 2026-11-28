"""Driver for Hello Fairy Bluetooth LED lights.

Builds the packets to write to WRITE_CHAR. Values use the light's own units:
hue 0-359, saturation 0-1000, brightness 100-1000 in steps of 100.
"""

from __future__ import annotations

import colorsys
from dataclasses import dataclass

from fairyctl import protocol

WRITE_CHAR = "49535343-8841-43f4-a8d4-ecbe34729bb3"
NOTIFY_CHAR = "49535343-1e4d-4bd9-ba61-23c647249616"

CMD_INFO = 0x00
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


def info_request() -> bytes:
    """Ask the light to describe itself (LED count, layout, DIY support)."""
    return protocol.frame(CMD_INFO)


@dataclass(frozen=True)
class DeviceInfo:
    firmware: str
    model: str
    led_count: int
    columns: int
    rows: int
    diy_type: int

    def __str__(self) -> str:
        return (
            f"firmware  {self.firmware}\n"
            f"model     {self.model}\n"
            f"LEDs      {self.led_count} ({self.columns} columns x {self.rows} rows)\n"
            f"DIY type  {self.diy_type}"
        )


def parse_info(payload: bytes) -> DeviceInfo:
    """Decode the payload of the reply to info_request()."""
    if len(payload) < 27:
        raise ValueError(f"info reply too short ({len(payload)} bytes, need 27)")
    return DeviceInfo(
        firmware=payload[0:5].decode("ascii", "replace"),
        model=payload[5:10].decode("ascii", "replace"),
        led_count=int.from_bytes(payload[20:22], "big"),
        columns=payload[22],
        rows=payload[24],
        diy_type=payload[26],
    )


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
    return protocol.frame(CMD_LIGHT, payload)


def preset(number: int, brightness: int = BRIGHTNESS_MAX) -> bytes:
    _check_range("preset", number, PRESET_MIN, PRESET_MAX)
    _check_brightness(brightness)
    payload = bytes([MODE_PRESET, number]) + protocol.u16be(brightness)
    return protocol.frame(CMD_LIGHT, payload)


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
