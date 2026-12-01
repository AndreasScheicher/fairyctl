"""Show pictures and animations on a connected curtain light.

async with Light(address, hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
    await show_picture(light, grid)
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable, Sequence

from fairyctl import protocol
from fairyctl.device import Light
from fairyctl.drivers import hello_fairy as hf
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


# Streaming pace. The light works through pixel packets one at a time, whatever their
# size, at a rate that depends on the Bluetooth connection: 10 to 45 a second in
# tests. It queues whatever it can't keep up with, so a sender that's too fast only
# builds a delay. The stream starts at START_RATE and asks the light for its info
# once every PROBE_INTERVAL: the reply comes only after everything queued before it,
# so how long it takes shows the backlog.
START_RATE = 20.0  # packets a second
MIN_RATE, MAX_RATE = 5.0, 60.0
PROBE_INTERVAL = 1.0  # seconds
PROBE_TIMEOUT = 3.0  # seconds without a reply count as a reply that slow
QUICK, SLOW = 0.25, 0.4  # reply times (s): below, speed up; above, slow down
INFO_REPLY = bytes([protocol.START_BYTE, hf.CMD_INFO])


class Pacer:
    """Keeps a stream at the rate the light manages, measured by probing it."""

    def __init__(self, rate: float, now: float) -> None:
        self.rate = rate
        self.busy_until = now  # when the light should be done with what was sent
        self.probe_sent: float | None = None
        self.last_probe = now

    def ready(self, now: float) -> bool:
        return now >= self.busy_until

    def sent(self, packets: int, now: float) -> None:
        self.busy_until = max(self.busy_until, now) + packets / self.rate

    def want_probe(self, now: float) -> bool:
        if self.probe_sent is not None and now - self.probe_sent > PROBE_TIMEOUT:
            self.replied(now)  # no reply yet: at least this far behind
        return self.probe_sent is None and now - self.last_probe >= PROBE_INTERVAL

    def probing(self, now: float) -> None:
        self.probe_sent = self.last_probe = now

    def replied(self, now: float) -> None:
        if self.probe_sent is None:
            return
        delay, self.probe_sent = now - self.probe_sent, None
        if delay < QUICK:
            self.rate = min(self.rate * 1.15, MAX_RATE)
        elif delay > SLOW:
            self.rate = max(self.rate * 0.6, MIN_RATE)
            self.busy_until = max(self.busy_until, now + delay)  # let the backlog clear


async def stream(
    light: Light,
    frames: Iterable[curtain.Grid],
    fps: float = 10,
    brightness: int = 100,
    rate: float = START_RATE,
) -> int:
    """Show frames one after another, live, sending only the pixels that change.

    Unlike play_frames, there is no limit on the number of frames and the sender sets
    the pace. A frame that comes while the light is still busy is skipped (the next
    one is sent as a change from the last one shown), so the light shows the newest
    frame instead of falling ever further behind; see Pacer. Stops when frames runs
    out (it may be endless; cancel the task to stop) and leaves the last frame
    showing. Returns the number of frames shown.
    """
    if fps <= 0 or rate <= 0:
        raise ValueError("fps and rate must be positive")
    check_mtu(light)
    await light.send_steps(curtain.live_begin(brightness))
    pacer = Pacer(rate, time.perf_counter())
    stop_watching = light.watch(
        lambda data: pacer.replied(time.perf_counter()) if data[:2] == INFO_REPLY else None
    )
    shown = 0
    try:
        previous = None  # the slot's contents are unknown, so the first frame goes in full
        due = time.perf_counter()
        for grid in frames:
            pixels = curtain.pixel_bytes(grid)  # checks every frame, even skipped ones
            now = time.perf_counter()
            if pacer.ready(now):
                packets = curtain.pixel_packets(curtain.changed_pixels(previous, pixels))
                if pacer.want_probe(now):
                    packets.append(hf.info_request())
                    pacer.probing(now)
                for packet in packets:
                    await light.send(packet)
                pacer.sent(len(packets), now)
                previous = pixels
                shown += 1
            due = max(due + 1 / fps, time.perf_counter())  # don't race to catch up
            await asyncio.sleep(due - time.perf_counter())
    finally:
        stop_watching()
        await light.send_steps(curtain.live_end(brightness))
    return shown
