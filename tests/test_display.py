"""display: picture and animation uploads, using a fake light instead of Bluetooth."""

import asyncio

import pytest

from fairyctl import display, patterns
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain


class FakeLight:
    def __init__(self, mtu=247):
        self.mtu_size = mtu
        self.steps = []

    async def send_steps(self, steps):
        self.steps.extend(steps)


def test_upload_sends_all_steps():
    light = FakeLight()
    steps = [(b"\xaa\x02\x01\x01\xae", 0.1)]
    asyncio.run(display.upload(light, steps))
    assert light.steps == steps


def test_upload_refuses_small_mtu_before_sending():
    light = FakeLight(mtu=23)
    with pytest.raises(display.MtuTooSmallError, match="MTU is 23"):
        asyncio.run(display.upload(light, [(b"\x00", 0)]))
    assert light.steps == []


def test_show_picture_sends_the_picture_upload():
    light = FakeLight()
    grid = patterns.rainbow()
    asyncio.run(display.show_picture(light, grid, curtain.Effect.BLINK, 80, 50))
    assert light.steps == curtain.picture_upload(grid, curtain.Effect.BLINK, 80, 50)


def test_play_animation_sends_the_animation_upload():
    light = FakeLight()
    first, second = patterns.heartbeat()
    asyncio.run(display.play_animation(light, first, second))
    assert light.steps == curtain.animation_upload(first, second)


def test_invalid_picture_fails_before_sending():
    light = FakeLight()
    with pytest.raises(ValueError):
        asyncio.run(display.show_picture(light, [[(0, 0, 0)]]))
    assert light.steps == []


class StreamLight(FakeLight):
    """Records packets; with `answers`, replies to info requests straight away."""

    def __init__(self, mtu=247, answers=False):
        super().__init__(mtu)
        self.sent = []
        self.answers = answers
        self.watchers = []

    def watch(self, handler):
        self.watchers.append(handler)
        return lambda: self.watchers.remove(handler)

    async def send(self, packet):
        self.sent.append(packet)
        if self.answers and packet == hf.info_request():
            for handler in list(self.watchers):
                handler(bytes.fromhex("aa00") + bytes(33))

    def pixel_packets(self):
        return [p for p in self.sent if p[1] == curtain.CMD_DIY_DATA]

    def probes(self):
        return self.sent.count(hf.info_request())


def column(x, rgb=(255, 0, 0)):
    return [[rgb if i == x else (0, 0, 0) for i in range(20)] for _ in range(20)]


def test_stream_sends_the_first_frame_whole_then_only_changes():
    light = StreamLight()
    frames = [column(0), column(1)]
    shown = asyncio.run(display.stream(light, frames, fps=1000, rate=1e9))
    assert shown == 2
    assert light.steps == curtain.live_begin() + curtain.live_end()
    first, second = light.sent[:6], light.sent[6:]
    assert first == curtain.picture_packets(column(0))
    changes = {curtain.pixel_index(0, y): curtain.PIXEL_OFF for y in range(20)}
    changes |= {curtain.pixel_index(1, y): 0 for y in range(20)}
    assert second == curtain.pixel_packets(changes)


def test_stream_sends_nothing_for_a_repeated_frame():
    light = StreamLight()
    asyncio.run(display.stream(light, [column(3)] * 3, fps=1000, rate=1e9))
    assert len(light.sent) == 6


def test_stream_closes_the_session_when_a_frame_fails():
    light = StreamLight()
    with pytest.raises(ValueError):
        asyncio.run(display.stream(light, [column(0), [[(0, 0, 0)]]], fps=1000))
    assert light.steps[-2:] == curtain.live_end()
    assert light.watchers == []


def test_stream_refuses_small_mtu_before_sending():
    light = StreamLight(mtu=23)
    with pytest.raises(display.MtuTooSmallError):
        asyncio.run(display.stream(light, [column(0)]))
    assert light.steps == light.sent == []


@pytest.fixture
def fake_clock(monkeypatch):
    """time.perf_counter and asyncio.sleep for display, on a clock that only sleep moves."""
    clock = [0.0]

    async def sleep(seconds):
        clock[0] += max(seconds, 0)

    monkeypatch.setattr(display.time, "perf_counter", lambda: clock[0])
    monkeypatch.setattr(display.asyncio, "sleep", sleep)
    return clock


def test_stream_skips_frames_while_the_light_is_busy(fake_clock):
    # 20 frames at 20 fps (1 s, before the first probe) at 10 packets a second.
    # Every frame moves a column: one packet.
    light = StreamLight()
    frames = [column(x % 20) for x in range(20)]
    shown = asyncio.run(display.stream(light, frames, fps=20, rate=10))
    assert 3 < shown < 10
    # The light is never given more than 10 packets a second, after the first frame.
    assert len(light.pixel_packets()) <= 6 + 10


def test_stream_waits_for_an_overdue_reply(fake_clock):
    # A light that never answers: once the first probe (at 1 s) is overdue, nothing
    # more goes out until it is given up on, PROBE_TIMEOUT after it was sent.
    light = StreamLight()
    frames = [column(x % 20) for x in range(60)]  # 3 s at 20 fps
    asyncio.run(display.stream(light, frames, fps=20, rate=40))
    probe = light.sent.index(hf.info_request())
    assert len(light.sent) - probe - 1 <= 0.4 * 40 + 1  # SLOW s at 40 packets a second


def test_stream_diffs_against_the_last_frame_sent(fake_clock):
    light = StreamLight()
    frames = [column(0), column(1), column(2)]
    asyncio.run(display.stream(light, frames, fps=10, rate=50))
    # column(0) goes whole (6 packets: busy 0.12 s), column(1) at 0.1 s is skipped, and
    # column(2) is sent as a change from column(0).
    changes = {curtain.pixel_index(0, y): curtain.PIXEL_OFF for y in range(20)}
    changes |= {curtain.pixel_index(2, y): 0 for y in range(20)}
    assert light.sent[6:] == curtain.pixel_packets(changes)


def test_stream_probes_the_light_and_speeds_up_while_it_keeps_up(fake_clock):
    # Each frame moves a column (one packet) at 40 fps for 10 s. A light that answers
    # every probe at once lets the rate climb from 10 towards 40 packets a second.
    frames = [column(x % 20) for x in range(400)]
    quick, silent = StreamLight(answers=True), StreamLight()
    asyncio.run(display.stream(quick, frames, fps=40, rate=10))
    asyncio.run(display.stream(silent, frames, fps=40, rate=10))
    assert 8 <= quick.probes() <= 10  # about one a second
    assert len(quick.pixel_packets()) > 1.5 * len(silent.pixel_packets())


def test_stream_reports_how_it_went():
    reports = []
    asyncio.run(
        display.stream(
            StreamLight(), [column(0), column(1)], fps=1000, rate=1e9, report=reports.append
        )
    )
    assert len(reports) == 1
    assert reports[0].startswith("Shown 2 of 2 frames")


def test_play_draws_the_moment_the_scene_has_reached_at_its_speed():
    asked = []

    def at(step):
        asked.append(step)
        return column(int(step) % 20)

    light = StreamLight(answers=True)
    reports = []
    shown = asyncio.run(
        display.play(light, at, pace=10, speed=2, rate=1e9, seconds=0.3, report=reports.append)
    )
    assert 2 <= shown <= 0.3 * display.MAX_FPS + 1  # as the light allows, up to MAX_FPS
    assert asked == sorted(asked) and 3 < asked[-1] <= 0.3 * 10 * 2 + 0.5  # 20 steps a second
    assert "a second" in reports[0]


def test_play_sends_nothing_while_a_stepped_scene_waits_for_its_next_step():
    still = column(3)
    light = StreamLight(answers=True)
    asyncio.run(display.play(light, lambda step: still, pace=10, rate=1e9, seconds=0.2))
    assert len(light.pixel_packets()) == len(curtain.pixel_packets(dict.fromkeys(range(400), 0)))


def test_play_needs_a_positive_pace_and_speed():
    with pytest.raises(ValueError):
        asyncio.run(display.play(StreamLight(), lambda step: column(0), pace=10, speed=0))


def test_play_sends_what_a_step_left_over_before_the_next_step():
    red = [[(255, 0, 0)] * 20 for _ in range(20)]
    changed = [row[:] for row in red]
    for i in range(200):  # two and a half packets of plain changes
        changed[i // 20][i % 20] = (0, 255, 0)
    light = StreamLight(answers=True)
    asyncio.run(
        display.play(
            light, lambda step: red if step < 1 else changed, pace=5, rate=1e9, seconds=0.5
        )
    )
    sizes = [len(curtain.pixel_packets(dict.fromkeys(range(n), 0))) for n in (400, 200)]
    assert len(light.pixel_packets()) == sum(sizes)  # all of it, though the step came once
