"""Pictures and animations for Hello Fairy curtain lights ("DIY" mode).

Per-pixel pictures, as captured from the official app by the community (see
docs/protocol.md). Verified on the 20x20 curtain (400 LEDs, DIY type 3) only.
The packets go to the same characteristics as in hello_fairy.

A picture is a grid of (r, g, b) tuples indexed grid[y][x], with (0, 0) at the
top left as seen from the front. Each strand hangs top to bottom, so the light
numbers its pixels column by column: index = x * rows + y.
"""

from __future__ import annotations

import colorsys
from collections.abc import Mapping, Sequence
from enum import IntEnum

from fairyctl import protocol
from fairyctl.drivers import hello_fairy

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
# Picture slots: 1 for a still picture, 1 to 8 for an animation. The app only ever
# uses two, but the light plays up to eight (sent 16, it played the first 8).
ANIMATION_SLOTS = 8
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
    protocol.check_range("brightness", brightness, 0, 100)
    protocol.check_range("speed", speed, 0, 100)
    return protocol.frame(CMD_DIY_MODE, bytes([effect, brightness, speed, action]))


def pixel_byte(red: int, green: int, blue: int) -> int:
    """Encode a colour as one pixel byte: a hue, white, or off.

    Pixels have no brightness or saturation of their own, so dark colours turn
    off and pale colours turn white.
    """
    for name, value in (("red", red), ("green", green), ("blue", blue)):
        protocol.check_range(name, value, 0, 255)
    h, s, v = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if v <= 0.05:
        return PIXEL_OFF
    if s <= 0.10:
        return PIXEL_WHITE
    return min(round(h * PIXEL_HUE_MAX), PIXEL_HUE_MAX)


def pixel_index(x: int, y: int, rows: int = CURTAIN_ROWS) -> int:
    return x * rows + y


def pixel_bytes(grid: Grid) -> list[int]:
    """A 20x20 picture as the light's 400 pixel bytes, in the light's own order."""
    if len(grid) != CURTAIN_ROWS or any(len(row) != CURTAIN_COLUMNS for row in grid):
        raise ValueError(f"picture must be {CURTAIN_COLUMNS}x{CURTAIN_ROWS} pixels")
    pixels = [PIXEL_OFF] * (CURTAIN_COLUMNS * CURTAIN_ROWS)
    for y, row in enumerate(grid):
        for x, rgb in enumerate(row):
            pixels[pixel_index(x, y)] = pixel_byte(*rgb)
    return pixels


def pixel_packets(pixels: Mapping[int, int], slot: int = 1) -> list[bytes]:
    """DA packets setting the given pixels ({index: pixel byte}), 79 per packet.

    The light keeps a slot's other pixels as they are, so this also sends just the
    pixels that changed.
    """
    protocol.check_range("slot", slot, 1, ANIMATION_SLOTS)
    items = sorted(pixels.items())
    packets = []
    for start in range(0, len(items), PIXELS_PER_PACKET):
        entries = b"".join(
            protocol.u16be(i) + bytes([value])
            for i, value in items[start : start + PIXELS_PER_PACKET]
        )
        packets.append(protocol.frame(CMD_DIY_DATA, bytes([slot]) + entries))
    return packets


def picture_packets(grid: Grid, slot: int = 1) -> list[bytes]:
    """The pixel data packets for a 20x20 picture: five of 79 pixels, then one of 5.

    A still picture goes in slot 1; an animation uses slots 1 to 8.
    """
    return pixel_packets(dict(enumerate(pixel_bytes(grid))), slot)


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
        (hello_fairy.power(True), 0.1),
        (mode(DIY_ACTION_PREPARE), 0.05),
        (mode(DIY_ACTION_BEGIN), 0.28),
        *[(packet, 0.3) for packet in data[:-1]],
        (data[-1], 1.2),
        (mode(DIY_ACTION_END), 0.05),
        (mode(DIY_ACTION_SHOW), 0.25),
    ]


# Animations --------------------------------------------------------------------------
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
    protocol.check_range("brightness", brightness, 0, 100)
    protocol.check_range("speed", speed, 0, 100)
    return protocol.frame(CMD_DIY_MODE, bytes([ANIMATION_SETTINGS, brightness, speed, action]))


def slot_marker(slot: int, mark: int) -> bytes:
    """Marks the beginning or end of a slot's pixel data."""
    protocol.check_range("slot", slot, 1, ANIMATION_SLOTS)
    return protocol.frame(CMD_DIY_SLOT, bytes([slot, mark]))


def animation_upload(
    first: Grid, second: Grid, brightness: int = 100, speed: int = 0
) -> list[tuple[bytes, float]]:
    """Every packet needed to play a two-picture animation, each with its pause after.

    Lower speed switches more slowly. The app captured 100, which is very fast;
    0, the slowest, is a calmer default.
    """
    return frames_upload([first, second], brightness, speed)


def frames_upload(
    frames: Sequence[Grid], brightness: int = 100, speed: int = 0
) -> list[tuple[bytes, float]]:
    """Like animation_upload, for any number of frames, one slot each.

    Slots 3 and up follow slot 2's pattern. The light plays up to ANIMATION_SLOTS
    frames, so more are refused.
    """
    protocol.check_range("number of frames", len(frames), 2, ANIMATION_SLOTS)

    def mode(action: int) -> bytes:
        return animation_mode(action, brightness, speed)

    sequence: list[tuple[bytes, float]] = [
        (hello_fairy.power(True), 0.1),
        (mode(ANIMATION_ACTION_INIT), 0.025),
    ]
    for slot, grid in enumerate(frames, start=1):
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


# Live updates ------------------------------------------------------------------------
#
# The app's drawing editor opens slot 1 for editing and then sends only the pixels
# that changed. The light shows each DA packet as soon as it arrives, so frames can
# be streamed one after another, as many as you like and at the sender's pace.


def live_begin(brightness: int = 100) -> list[tuple[bytes, float]]:
    """The packets that open slot 1 for live updates, as the app's editor sends them."""

    def mode(action: int) -> bytes:
        return diy_mode(action, brightness=brightness)

    return [
        (hello_fairy.power(True), 0.1),
        (mode(DIY_ACTION_PREPARE), 0.1),
        (mode(DIY_ACTION_SHOW), 0.1),
        (mode(DIY_ACTION_BEGIN), 0.3),
    ]


def live_brightness(brightness: int) -> bytes:
    """Set the brightness during live updates: the begin packet alone, with the new
    brightness. Tried after the remote's brightness buttons: the light goes back to
    it at once, with a slight glitch, and the stream goes on."""
    return diy_mode(DIY_ACTION_BEGIN, brightness=brightness)


def live_end(brightness: int = 100) -> list[tuple[bytes, float]]:
    """The packets that close live updates; the light keeps showing the last frame."""

    def mode(action: int) -> bytes:
        return diy_mode(action, brightness=brightness)

    return [(mode(DIY_ACTION_END), 0.1), (mode(DIY_ACTION_SHOW), 0.1)]


def changed_pixels(before: Sequence[int] | None, after: Sequence[int]) -> dict[int, int]:
    """The pixels ({index: pixel byte}) that differ; all of them if before is None."""
    if before is None:
        return dict(enumerate(after))
    return {i: new for i, (old, new) in enumerate(zip(before, after, strict=True)) if old != new}
