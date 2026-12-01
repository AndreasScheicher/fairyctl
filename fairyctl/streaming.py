"""The pure part of streaming frames to a curtain: which packets each frame needs,
and when the light is ready for them. No Bluetooth here, so the command line
(display.stream) and the web app (app/bridge.py) share it.

Pace: the light works through pixel packets one at a time, whatever their size, at
a rate that depends on the Bluetooth connection: 10 to 45 a second in tests. It
queues whatever it can't keep up with, so a sender that's too fast only builds a
delay. A stream starts at START_RATE and asks the light for its info once every
PROBE_INTERVAL: the reply comes only after everything queued before it, so how long
it takes shows the backlog.
"""

from __future__ import annotations

from fairyctl import protocol
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain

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


class Session:
    """One stream: turns each frame into the packets to send now, given the time.

    A frame that comes while the light is still busy gets no packets (it's
    skipped), and the next one is sent as a change from the last one shown, so the
    light shows the newest frame instead of falling ever further behind.
    """

    def __init__(self, now: float, rate: float = START_RATE) -> None:
        if rate <= 0:
            raise ValueError("rate must be positive")
        self.pacer = Pacer(rate, now)
        self.previous: bytes | None = None  # unknown at first, so frame one goes in full
        self.shown = 0

    def packets(self, grid: curtain.Grid, now: float) -> list[bytes]:
        """The packets for this frame: [] if it's skipped or nothing changed."""
        pixels = curtain.pixel_bytes(grid)  # checks every frame, even skipped ones
        if not self.pacer.ready(now):
            return []
        packets = curtain.pixel_packets(curtain.changed_pixels(self.previous, pixels))
        if self.pacer.want_probe(now):
            packets.append(hf.info_request())
            self.pacer.probing(now)
        self.pacer.sent(len(packets), now)
        self.previous = pixels
        self.shown += 1
        return packets

    def notified(self, data: bytes, now: float) -> None:
        """Pass on every notification from the light; info replies end a probe."""
        if data[:2] == INFO_REPLY:
            self.pacer.replied(now)
