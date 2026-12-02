"""The pure part of streaming frames to a curtain: which packets each frame needs,
and when the light is ready for them. No Bluetooth here, so the command line
(display.stream) and the web app (app/bridge.py) share it.

Pace: the light works through pixel packets one at a time, whatever their size, at
a rate that depends on the Bluetooth connection: 10 to 50 a second in tests, once
only 3. It queues whatever it can't keep up with, so a sender that's too fast only
builds a delay. A stream starts at START_RATE and asks the light for its info once every
PROBE_INTERVAL: the reply comes only after everything queued before it. The pacer
knows when the light should be done with that, at the pace it assumes, so how late
the reply comes shows whether the pace is too fast or could go faster. While a reply
is overdue nothing more is sent, so the queue on the light stays short.

Budget: each frame gets the packets the light can take before the next one comes
(the pace times the time between frames). A frame that changes more pixels than
that sends the ones furthest from what the light shows, and the rest wait for a
later frame, so the frame rate holds and the picture sharpens as it goes.

Subtle changes: hues a few degrees apart look the same on the curtain, but a packet
costs as much for one pixel as for 79. So a change smaller than SUBTLE only fills
room left in packets that go out anyway, until it has waited PATIENCE frames; then
it counts like any other. Scenes can draw with every hue: motion spends packets on
what shows, and a still picture still ends up exact.

Steady: the light shows each packet the moment it comes, so a frame sent as two
packets shows as two quick updates and then a pause, which looks choppy. So a frame
gets one packet, and more only for every (rounded) packet's worth of changes of at
least CLEAR. Smaller leftovers wait for the next frame, which comes soon.
"""

from __future__ import annotations

from collections.abc import Sequence

from fairyctl import protocol
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain

START_RATE = 20.0  # packets a second
MIN_RATE, MAX_RATE = 1.0, 60.0
PROBE_INTERVAL = 1.0  # seconds
PROBE_TIMEOUT = 3.0  # seconds without a reply count as a reply that slow
QUICK, SLOW = 0.15, 0.4  # how late a reply is (s): below, speed up; above, slow down
SLACK = 0.02  # seconds a frame may come before the light should be done
INFO_REPLY = bytes([protocol.START_BYTE, hf.CMD_INFO])
HUES = curtain.PIXEL_HUE_MAX  # hue bytes go round: 180 is 0 again
FAR = HUES  # the distance to or from off or white, further than any two hues
SUBTLE = 3  # hue bytes (6 degrees): changes smaller than this hardly show
PATIENCE = 5  # frames a subtle change waits before it gets a packet of its own
CLEAR = 10  # hue bytes (20 degrees): a change that plainly shows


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
    """The changed pixels ({index: pixel byte}) to send, at most `limit` of them.
    Changes that show go first, the furthest from what the light shows first, a
    pixel's distance counting more for each frame it has waited (`waited`), so
    small changes get their turn too. Subtle ones (see the module's docstring)
    only fill the room left in the packets those need."""

    def priority(i: int) -> int:
        return distance(shown[i], target[i]) * (1 + waited[i])

    changed = [i for i, (old, new) in enumerate(zip(shown, target, strict=True)) if old != new]
    per_packet = curtain.PIXELS_PER_PACKET
    clear = sum(distance(shown[i], target[i]) >= CLEAR for i in changed)
    limit = min(limit, max(1, round(clear / per_packet)) * per_packet)  # steady
    show, subtle = [], []
    for i in changed:
        visible = distance(shown[i], target[i]) >= SUBTLE or waited[i] >= PATIENCE
        (show if visible else subtle).append(i)
    show.sort(key=priority, reverse=True)
    send = show[:limit]
    room = min(-len(send) % per_packet, limit - len(send))  # free in the last packet
    subtle.sort(key=priority, reverse=True)
    send += subtle[:room]
    return {i: target[i] for i in sorted(send)}


class Pacer:
    """Keeps a stream at the rate the light manages, measured by probing it."""

    def __init__(self, rate: float, now: float) -> None:
        self.rate = rate
        self.busy_until = now  # when the light should be done with what was sent
        self.probe_sent: float | None = None
        self.probe_due = now  # when the reply should come at this pace
        self.last_probe = now
        self.stale = 0  # replies still to come to probes given up on

    def ready(self, now: float) -> bool:
        """Whether the light can take more now. Not while a probe's reply is overdue:
        the light is behind, and waiting for the reply keeps the backlog short. Else
        when it's done, or nearly: a little slack (half a packet, at most SLACK), so a
        frame that comes a moment early isn't skipped when the budget fills the whole
        time between frames."""
        if self.probe_sent is not None:
            if now - self.probe_sent > PROBE_TIMEOUT:  # lost, or very far behind
                self.stale += 1
                self._judge(now)
            elif now > self.probe_due + SLOW:
                return False
        return now >= self.busy_until - min(0.5 / self.rate, SLACK)

    def sent(self, packets: int, now: float) -> None:
        self.busy_until = max(self.busy_until, now) + packets / self.rate

    def want_probe(self, now: float) -> bool:
        return self.probe_sent is None and now - self.last_probe >= PROBE_INTERVAL

    def probing(self, now: float) -> None:
        """A probe went out now, after (and counted in) everything sent so far."""
        self.probe_sent = self.last_probe = now
        self.probe_due = max(self.busy_until, now)

    def replied(self, now: float) -> None:
        """An info reply came. Replies come in order, so one to a probe given up on
        comes before the reply to the current probe."""
        if self.stale:
            self.stale -= 1
        elif self.probe_sent is not None:
            self._judge(now)

    def _judge(self, now: float) -> None:
        """Set the pace from how late the probe's reply is (now) beyond the time the
        queue ahead of it should take."""
        self.probe_sent = None
        late = now - self.probe_due
        if late < QUICK:
            self.rate = min(self.rate * 1.15, MAX_RATE)
        elif late > SLOW:
            # Slow down, and what's still queued takes longer at the slower pace.
            queued = max(self.busy_until - now, 0) * self.rate
            self.rate = max(self.rate * 0.6, MIN_RATE)
            self.busy_until = now + queued / self.rate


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
        self.started = self.last_frame = now
        self.shown = 0
        # For the summary: frames given, skipped while busy, that left a change that
        # plainly shows for later (over budget), pixel packets sent, and the slowest and
        # fastest pace.
        self.frames = self.busy = self.partial = self.sent = 0
        # Whether the last frame left a change that shows for later: then the same
        # frame again, once the light is ready, sends more of it.
        self.behind = False
        self.slowest = self.fastest = rate

    def ready(self, now: float) -> bool:
        """Whether the light can take a frame now: one given before then is skipped."""
        return self.pacer.ready(now)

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
            worst = 0
            for i, (old, new) in enumerate(zip(self.showing, pixels, strict=True)):
                self.waited[i] = self.waited[i] + 1 if old != new else 0
                worst = max(worst, distance(old, new))
            self.partial += worst >= CLEAR
            self.behind = worst >= SUBTLE
        packets = curtain.pixel_packets(send)
        self.sent += len(packets)
        if probe:
            packets.append(hf.info_request())
        self.pacer.sent(len(packets), now)
        if probe:
            self.pacer.probing(now)
        self.shown += 1
        return packets

    def summary(self) -> str:
        """How the stream went: frames shown, skipped and cut short, and the pace."""
        if not self.frames:
            return "No frames streamed."
        self._track_pace()
        per_frame = self.sent / self.shown if self.shown else 0
        seconds = self.last_frame - self.started
        fps = f", {self.shown / seconds:.1f} a second" if seconds > 0 else ""
        return (
            f"Shown {self.shown} of {self.frames} frames{fps}: {self.busy} skipped while "
            f"the light was busy, {self.partial} over budget (sent in part), "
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
