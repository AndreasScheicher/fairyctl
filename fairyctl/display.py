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


async def stream(
    light: Light, frames: Iterable[curtain.Grid], fps: float = 10, brightness: int = 100
) -> int:
    """Show frames one after another, live, sending only the pixels that change.

    Unlike play_frames, there is no limit on the number of frames and the sender sets
    the pace. Stops when frames runs out (it may be endless; cancel the task to stop)
    and leaves the last frame showing. Returns the number of frames shown.
    """
    if fps <= 0:
        raise ValueError("fps must be positive")
    check_mtu(light)
    await light.send_steps(curtain.live_begin(brightness))
    shown = 0
    try:
        previous = None  # the slot's contents are unknown, so the first frame goes in full
        due = time.monotonic()
        for grid in frames:
            pixels = curtain.pixel_bytes(grid)
            for packet in curtain.pixel_packets(curtain.changed_pixels(previous, pixels)):
                await light.send(packet)
            previous = pixels
            shown += 1
            due = max(due + 1 / fps, time.monotonic())  # don't race to catch up
            await asyncio.sleep(due - time.monotonic())
    finally:
        await light.send_steps(curtain.live_end(brightness))
    return shown
