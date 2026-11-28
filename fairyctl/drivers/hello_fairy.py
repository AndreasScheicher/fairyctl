"""Driver for Hello Fairy Bluetooth LED lights.

Builds the packets to write to WRITE_CHAR. Values use the light's own units:
hue 0-359, saturation 0-1000, brightness 100-1000 in steps of 100.
Curtain lights can also show pictures; see the DIY section at the end.
"""

from __future__ import annotations

import colorsys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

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


# DIY pictures (curtain lights) -------------------------------------------------
#
# Per-pixel pictures, as captured from the official app by the community (see
# docs/protocol.md). Verified on the 20x20 curtain (400 LEDs, DIY type 3) only.
#
# A picture is a grid of (r, g, b) tuples indexed grid[y][x], with (0, 0) at the
# top left as seen from the front. Each strand hangs top to bottom, so the light
# numbers its pixels column by column: index = x * rows + y.

CMD_DIY_MODE = 0xD0
CMD_DIY_DATA = 0xDA

DIY_ACTION_SHOW = 0x01
# The app sends these actions around every upload. What they mean exactly is unknown.
DIY_ACTION_PREPARE = 0x03
DIY_ACTION_BEGIN = 0x00
DIY_ACTION_END = 0x04

CURTAIN_COLUMNS = 20
CURTAIN_ROWS = 20
PIXEL_OFF = 0xFE
PIXEL_WHITE = 0xFF
PIXEL_HUE_MAX = 180  # one step per 2 degrees of hue
PIXELS_PER_PACKET = 79
ANIMATION_SLOTS = 2  # picture slots: 1 for a still picture, 1 and 2 for an animation
MIN_MTU = 245  # the largest pixel packet is 242 bytes, plus 3 bytes of ATT header

RGB = tuple[int, int, int]
Grid = Sequence[Sequence[RGB]]


class Effect(IntEnum):
    """How the light shows an uploaded picture."""

    STILL = 0
    UP = 1
    DOWN = 2
    LEFT = 3
    RIGHT = 4
    BLINK = 5
    BREATHE = 6
    LOOP_UP = 7
    LOOP_DOWN = 8
    LOOP_LEFT = 9
    LOOP_RIGHT = 10


def diy_mode(
    action: int, effect: Effect = Effect.STILL, brightness: int = 100, speed: int = 100
) -> bytes:
    """A DIY control packet. Brightness and speed are percentages."""
    _check_range("brightness", brightness, 0, 100)
    _check_range("speed", speed, 0, 100)
    return protocol.frame(CMD_DIY_MODE, bytes([effect, brightness, speed, action]))


def pixel_byte(red: int, green: int, blue: int) -> int:
    """Encode a colour as one pixel byte: a hue, white, or off.

    Pixels have no brightness or saturation of their own, so dark colours turn
    off and pale colours turn white.
    """
    for name, value in (("red", red), ("green", green), ("blue", blue)):
        _check_range(name, value, 0, 255)
    h, s, v = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if v <= 0.05:
        return PIXEL_OFF
    if s <= 0.10:
        return PIXEL_WHITE
    return min(round(h * PIXEL_HUE_MAX), PIXEL_HUE_MAX)


def pixel_index(x: int, y: int, rows: int = CURTAIN_ROWS) -> int:
    return x * rows + y


def picture_packets(grid: Grid, slot: int = 1) -> list[bytes]:
    """The pixel data packets for a 20x20 picture: five of 79 pixels, then one of 5.

    A still picture goes in slot 1; an animation uses slots 1 and 2.
    """
    _check_range("slot", slot, 1, ANIMATION_SLOTS)
    if len(grid) != CURTAIN_ROWS or any(len(row) != CURTAIN_COLUMNS for row in grid):
        raise ValueError(f"picture must be {CURTAIN_COLUMNS}x{CURTAIN_ROWS} pixels")
    pixels = [PIXEL_OFF] * (CURTAIN_COLUMNS * CURTAIN_ROWS)
    for y, row in enumerate(grid):
        for x, rgb in enumerate(row):
            pixels[pixel_index(x, y)] = pixel_byte(*rgb)

    packets = []
    for start in range(0, len(pixels), PIXELS_PER_PACKET):
        indexes = range(start, min(start + PIXELS_PER_PACKET, len(pixels)))
        entries = b"".join(protocol.u16be(i) + bytes([pixels[i]]) for i in indexes)
        packets.append(protocol.frame(CMD_DIY_DATA, bytes([slot]) + entries))
    return packets


def picture_upload(
    grid: Grid, effect: Effect = Effect.STILL, brightness: int = 100, speed: int = 100
) -> list[tuple[bytes, float]]:
    """Every packet needed to show a picture, each with the pause (seconds) after it.

    The order and pauses follow the community's capture of the official app.
    """
    data = picture_packets(grid)

    def mode(action: int) -> bytes:
        return diy_mode(action, effect, brightness, speed)

    return [
        (power(True), 0.1),
        (mode(DIY_ACTION_PREPARE), 0.05),
        (mode(DIY_ACTION_BEGIN), 0.28),
        *[(packet, 0.3) for packet in data[:-1]],
        (data[-1], 1.2),
        (mode(DIY_ACTION_END), 0.05),
        (mode(DIY_ACTION_SHOW), 0.25),
    ]


# Two-picture animations ------------------------------------------------------------
#
# The light stores two pictures and switches between them by itself. This follows
# a capture of the official app, as documented by hello_fairy_ble. Values that are
# not understood are kept exactly as captured. With brightness and speed at 100,
# the packets match the capture byte for byte.

CMD_DIY_SLOT = 0xD7
CMD_DIY_ANIMATION_STYLE = 0xDC

SLOT_BEGIN = 0x00
SLOT_END = 0x02
# The animation's D0 payloads are [settings, brightness, speed, action].
# The meaning of the settings byte (0x05) and of action 0x07 is unknown.
ANIMATION_SETTINGS = 0x05
ANIMATION_ACTION_INIT = 0x07
ANIMATION_ACTION_UPLOAD = 0x00
ANIMATION_ACTION_PLAY = 0x02
ANIMATION_STYLE_CAPTURED = 0x00  # documented elsewhere as "blink"


def animation_mode(action: int, brightness: int = 100, speed: int = 100) -> bytes:
    """A D0 packet for the animation. Brightness and speed are percentages."""
    _check_range("brightness", brightness, 0, 100)
    _check_range("speed", speed, 0, 100)
    return protocol.frame(CMD_DIY_MODE, bytes([ANIMATION_SETTINGS, brightness, speed, action]))


def slot_marker(slot: int, mark: int) -> bytes:
    """Marks the beginning or end of a slot's pixel data."""
    _check_range("slot", slot, 1, ANIMATION_SLOTS)
    return protocol.frame(CMD_DIY_SLOT, bytes([slot, mark]))


def animation_upload(
    first: Grid, second: Grid, brightness: int = 100, speed: int = 0
) -> list[tuple[bytes, float]]:
    """Every packet needed to play a two-picture animation, each with its pause after.

    Lower speed switches more slowly. The app captured 100, which is very fast;
    0, the slowest, is a calmer default.
    """

    def mode(action: int) -> bytes:
        return animation_mode(action, brightness, speed)

    sequence: list[tuple[bytes, float]] = [
        (power(True), 0.1),
        (mode(ANIMATION_ACTION_INIT), 0.025),
    ]
    for slot, grid in ((1, first), (2, second)):
        sequence.append((slot_marker(slot, SLOT_BEGIN), 0.025))
        if slot == 1:
            sequence.append((mode(ANIMATION_ACTION_UPLOAD), 0.25))
        sequence += [(packet, 0.3) for packet in picture_packets(grid, slot)]
        sequence.append((slot_marker(slot, SLOT_END), 0.025))
    sequence += [
        (mode(ANIMATION_ACTION_PLAY), 0.025),
        (protocol.frame(CMD_DIY_ANIMATION_STYLE, bytes([ANIMATION_STYLE_CAPTURED])), 0.2),
    ]
    return sequence


def _check_range(name: str, value: int, low: int, high: int) -> None:
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")


def _check_brightness(value: int) -> None:
    _check_range("brightness", value, BRIGHTNESS_MIN, BRIGHTNESS_MAX)
    if value % BRIGHTNESS_STEP:
        raise ValueError(f"brightness must be a multiple of {BRIGHTNESS_STEP}, got {value}")
