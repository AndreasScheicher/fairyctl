"""Show pictures and animations on a connected curtain light.

async with Light(address, hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
    await show_picture(light, grid)
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Iterable, Sequence

from fairyctl.device import Light
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.streaming import START_RATE, Session

Timeline = Callable[[float], curtain.Grid]  # the picture at a moment (see live.Timeline)
MAX_FPS = 30  # frames a second at most, however fast the light: more hardly shows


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
    light: Light,
    frames: Iterable[curtain.Grid],
    fps: float = 10,
    brightness: int = 100,
    rate: float = START_RATE,
    report: Callable[[str], None] | None = None,
) -> int:
    """Show frames one after another, live, sending only the pixels that change.

    Unlike play_frames, there is no limit on the number of frames and the sender sets
    the pace. A frame that comes while the light is still busy is skipped, so the
    light shows the newest frame instead of falling ever further behind (see
    streaming.Session). Stops when frames runs out (it may be endless; cancel the
    task to stop) and leaves the last frame showing. Returns the number of frames shown.
    `report`, if given, gets the session's summary when the stream ends, however it ends.
    """
    if fps <= 0:
        raise ValueError("fps must be positive")
    check_mtu(light)
    session = Session(time.perf_counter(), rate)
    await light.send_steps(curtain.live_begin(brightness))
    stop_watching = light.watch(lambda data: session.notified(data, time.perf_counter()))
    try:
        due = time.perf_counter()
        for grid in frames:
            for packet in session.packets(grid, time.perf_counter()):
                await light.send(packet)
            due = max(due + 1 / fps, time.perf_counter())  # don't race to catch up
            await asyncio.sleep(due - time.perf_counter())
    finally:
        stop_watching()
        if report:
            report(session.summary())
        await light.send_steps(curtain.live_end(brightness))
    return session.shown


async def play(
    light: Light,
    at: Timeline,
    pace: float,
    speed: float = 1.0,
    brightness: int = 100,
    rate: float = START_RATE,
    seconds: float | None = None,
    report: Callable[[str], None] | None = None,
) -> int:
    """Play a scene live by time: a frame whenever the light can take more (at most
    MAX_FPS a second), showing the moment the scene has reached. `at` gives the
    picture at a moment counted in steps, `pace` is the scene's steps a second, and
    `speed` multiplies it. So a faster light gets more frames of the same motion,
    and the scene's speed is the viewer's choice alone.

    Stops after `seconds` if given (else cancel the task), leaving the last frame
    showing, and gives `report` the summary as `stream` does. Returns the number of
    frames shown."""
    if pace <= 0 or speed <= 0:
        raise ValueError("pace and speed must be positive")
    check_mtu(light)
    start = time.perf_counter()
    session = Session(start, rate)
    await light.send_steps(curtain.live_begin(brightness))
    stop_watching = light.watch(lambda data: session.notified(data, time.perf_counter()))
    try:
        due, last = start, None
        while seconds is None or time.perf_counter() - start < seconds:
            now = time.perf_counter()
            if session.ready(now):
                grid = at((now - start) * pace * speed)
                # Between a stepped scene's steps, the same picture: only worth
                # sending while what the light shows is still behind it.
                if grid is not last or session.behind:
                    for packet in session.packets(grid, now):
                        await light.send(packet)
                    last = grid
            due = max(due + 1 / MAX_FPS, time.perf_counter())
            await asyncio.sleep(due - time.perf_counter())
    finally:
        stop_watching()
        if report:
            report(session.summary())
        await light.send_steps(curtain.live_end(brightness))
    return session.shown
