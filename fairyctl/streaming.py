"""The pure part of streaming frames to a curtain: which packets each frame needs,
and when the light is ready for them. No Bluetooth here, so the command line
(display.stream) and the web app (app/bridge.py) share it.

Pace: the light works through pixel packets one at a time, whatever their size, at
a rate that depends on the Bluetooth connection: 10 to 45 a second in tests. It
queues whatever it can't keep up with, so a sender that's too fast only builds a
delay. A stream starts at START_RATE and asks the light for its info once every
PROBE_INTERVAL: the reply comes only after everything queued before it, so how long
it takes shows the backlog.

Budget: each frame gets the packets the light can take before the next one comes
(the pace times the time between frames). A frame that changes more pixels than
that sends the ones furthest from what the light shows, and the rest wait for a
later frame, so the frame rate holds and the picture sharpens as it goes.
"""

from __future__ import annotations

from collections.abc import Sequence

from fairyctl import protocol
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain

START_RATE = 20.0  # packets a second
MIN_RATE, MAX_RATE = 5.0, 60.0
PROBE_INTERVAL = 1.0  # seconds
PROBE_TIMEOUT = 3.0  # seconds without a reply count as a reply that slow
QUICK, SLOW = 0.25, 0.4  # reply times (s): below, speed up; above, slow down
INFO_REPLY = bytes([protocol.START_BYTE, hf.CMD_INFO])
HUES = curtain.PIXEL_HUE_MAX  # hue bytes go round: 180 is 0 again
FAR = HUES  # the distance to or from off or white, further than any two hues


def distance(a: int, b: int) -> int:
    """How far apart two pixel bytes look: the gap round the hue circle (at most
    90, half way round), or FAR if one of them is off, white or another non-hue."""
    if a == b:
        return 0
    if a > HUES or b > HUES:
        return FAR
    gap = abs(a - b) % HUES
    return min(gap, HUES - gap)


def budget_pixels(
    shown: Sequence[int], target: Sequence[int], limit: int, waited: Sequence[int]
) -> dict[int, int]:
    """The changed pixels ({index: pixel byte}) to send, at most `limit` of them:
    the furthest from what the light shows, a pixel's distance counting more for
    each frame it has waited (`waited`), so small changes get their turn too."""
    changed = [i for i, (old, new) in enumerate(zip(shown, target, strict=True)) if old != new]
    if len(changed) > limit:
        changed.sort(key=lambda i: -distance(shown[i], target[i]) * (1 + waited[i]))
        changed = changed[:limit]
    return {i: target[i] for i in sorted(changed)}


class Pacer:
    """Keeps a stream at the rate the light manages, measured by probing it."""

    def __init__(self, rate: float, now: float) -> None:
        self.rate = rate
        self.busy_until = now  # when the light should be done with what was sent
        self.probe_sent: float | None = None
        self.last_probe = now

    def ready(self, now: float) -> bool:
        """Done, or nearly: half a packet's slack, so a frame that comes a moment
        early isn't skipped when the budget fills the whole time between frames."""
        return now >= self.busy_until - 0.5 / self.rate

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


class Session:
    """One stream: turns each frame into the packets to send now, given the time.

    Each frame is sent as a change from what the light shows, within the budget
    (see the module's docstring). A frame that comes while the light is still busy
    gets no packets (it's skipped), so the light shows the newest frame instead of
    falling ever further behind.
    """

    def __init__(self, now: float, rate: float = START_RATE) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        self.pacer = Pacer(rate, now)
        self.showing: list[int] | None = None  # unknown at first: frame one goes in full
        self.waited = [0] * (curtain.CURTAIN_COLUMNS * curtain.CURTAIN_ROWS)
        self.last_frame = now
        self.shown = 0
        # For the summary: frames given, skipped while busy, sent only in part,
        # pixel packets sent, and the slowest and fastest pace.
        self.frames = self.busy = self.partial = self.sent = 0
        self.slowest = self.fastest = rate

    def packets(self, grid: curtain.Grid, now: float) -> list[bytes]:
        """The packets for this frame: [] if it's skipped or nothing changed."""
        pixels = curtain.pixel_bytes(grid)  # checks every frame, even skipped ones
        interval, self.last_frame = now - self.last_frame, now
        self.frames += 1
        self._track_pace()
        if not self.pacer.ready(now):
            self.busy += 1
            return []
        probe = self.pacer.want_probe(now)
        if self.showing is None:
            send, self.showing = dict(enumerate(pixels)), pixels
        else:
            budget = max(1, int(self.pacer.rate * interval + 1e-9) - probe)
            limit = budget * curtain.PIXELS_PER_PACKET
            send = budget_pixels(self.showing, pixels, limit, self.waited)
            self.showing = [send.get(i, old) for i, old in enumerate(self.showing)]
            for i, (old, new) in enumerate(zip(self.showing, pixels, strict=True)):
                self.waited[i] = self.waited[i] + 1 if old != new else 0
            self.partial += self.showing != pixels
        packets = curtain.pixel_packets(send)
        self.sent += len(packets)
        if probe:
            packets.append(hf.info_request())
            self.pacer.probing(now)
        self.pacer.sent(len(packets), now)
        self.shown += 1
        return packets

    def summary(self) -> str:
        """How the stream went: frames shown, skipped and cut short, and the pace."""
        if not self.frames:
            return "No frames streamed."
        self._track_pace()
        per_frame = self.sent / self.shown if self.shown else 0
        return (
            f"Shown {self.shown} of {self.frames} frames: {self.busy} skipped while the "
            f"light was busy, {self.partial} over budget (sent in part), "
            f"{per_frame:.1f} packets a frame.\n"
            f"Pace: {self.pacer.rate:.0f} packets a second at the end "
            f"(from {self.slowest:.0f} to {self.fastest:.0f})."
        )

    def _track_pace(self) -> None:
        self.slowest = min(self.slowest, self.pacer.rate)
        self.fastest = max(self.fastest, self.pacer.rate)

    def notified(self, data: bytes, now: float) -> None:
        """Pass on every notification from the light; info replies end a probe."""
        if data[:2] == INFO_REPLY:
            self.pacer.replied(now)
