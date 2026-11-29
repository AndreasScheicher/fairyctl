"""Show pictures and animations on a connected curtain light.

async with Light(address, hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
    await show_picture(light, grid)
"""

from __future__ import annotations

from collections.abc import Sequence

from fairyctl.device import Light
from fairyctl.drivers import hello_fairy_curtain as curtain


class MtuTooSmallError(Exception):
    """The Bluetooth connection can't carry the curtain's 242-byte pixel packets."""


async def upload(light: Light, steps: Sequence[tuple[bytes, float]]) -> None:
    """Send a picture or animation upload, checking the MTU before the first packet."""
    if light.mtu_size < curtain.MIN_MTU:
        raise MtuTooSmallError(
            f"Bluetooth MTU is {light.mtu_size}, but picture packets need {curtain.MIN_MTU}. "
            "Nothing was sent."
        )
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
