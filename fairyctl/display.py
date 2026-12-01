"""Show pictures and animations on a connected curtain light.

async with Light(address, hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
    await show_picture(light, grid)
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable, Sequence

from fairyctl.device import Light
from fairyctl.drivers import hello_fairy_curtain as curtain


class MtuTooSmallError(Exception):
    """The Bluetooth connection can't carry the curtain's 242-byte pixel packets."""


def check_mtu(light: Light) -> None:
    if light.mtu_size < curtain.MIN_MTU:
        raise MtuTooSmallError(
            f"Bluetooth MTU is {light.mtu_size}, but picture packets need {curtain.MIN_MTU}. "
            "Nothing was sent."
        )


async def upload(light: Light, steps: Sequence[tuple[bytes, float]]) -> None:
    """Send a picture or animation upload, checking the MTU before the first packet."""
    check_mtu(light)
    await light.send_steps(steps)


async def show_picture(
    light: Light,
    grid: curtain.Grid,
    effect: curtain.Effect = curtain.Effect.STILL,
    brightness: int = 100,
    speed: int = 100,
) -> None:
    await upload(light, curtain.picture_upload(grid, effect, brightness, speed))


async def play_animation(
    light: Light,
    first: curtain.Grid,
    second: curtain.Grid,
    brightness: int = 100,
    speed: int = 0,
) -> None:
    await upload(light, curtain.animation_upload(first, second, brightness, speed))


async def play_frames(
    light: Light, frames: Sequence[curtain.Grid], brightness: int = 100, speed: int = 0
) -> None:
    """Two to curtain.ANIMATION_SLOTS (8) frames, played in a loop by the light."""
    await upload(light, curtain.frames_upload(frames, brightness, speed))


# Measured on a 20x20 curtain: the light works through about 35 pixel packets a second
# and queues the rest, so a faster sender only builds up a delay. Stay a little below.
PACKETS_PER_SECOND = 30


async def stream(
    light: Light,
    frames: Iterable[curtain.Grid],
    fps: float = 10,
    brightness: int = 100,
    packets_per_second: float = PACKETS_PER_SECOND,
) -> int:
    """Show frames one after another, live, sending only the pixels that change.

    Unlike play_frames, there is no limit on the number of frames and the sender sets
    the pace. If a frame comes while the light is still busy with the packets already
    sent (see PACKETS_PER_SECOND), it is skipped, so the light shows the newest frame
    instead of falling ever further behind. Stops when frames runs out (it may be
    endless; cancel the task to stop) and leaves the last frame showing. Returns the
    number of frames shown.
    """
    if fps <= 0 or packets_per_second <= 0:
        raise ValueError("fps and packets_per_second must be positive")
    check_mtu(light)
    await light.send_steps(curtain.live_begin(brightness))
    shown = 0
    try:
        previous = None  # the slot's contents are unknown, so the first frame goes in full
        due = busy_until = time.perf_counter()
        for grid in frames:
            pixels = curtain.pixel_bytes(grid)  # checks every frame, even skipped ones
            now = time.perf_counter()
            if now >= busy_until:
                packets = curtain.pixel_packets(curtain.changed_pixels(previous, pixels))
                for packet in packets:
                    await light.send(packet)
                busy_until = max(busy_until, now) + len(packets) / packets_per_second
                previous = pixels
                shown += 1
            due = max(due + 1 / fps, time.perf_counter())  # don't race to catch up
            await asyncio.sleep(due - time.perf_counter())
    finally:
        await light.send_steps(curtain.live_end(brightness))
    return shown
