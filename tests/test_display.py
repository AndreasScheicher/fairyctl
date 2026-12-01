"""display: picture and animation uploads, using a fake light instead of Bluetooth."""

import asyncio

import pytest

from fairyctl import display, patterns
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
    def __init__(self, mtu=247):
        super().__init__(mtu)
        self.sent = []

    async def send(self, packet):
        self.sent.append(packet)


def column(x, rgb=(255, 0, 0)):
    return [[rgb if i == x else (0, 0, 0) for i in range(20)] for _ in range(20)]


def test_stream_sends_the_first_frame_whole_then_only_changes():
    light = StreamLight()
    shown = asyncio.run(display.stream(light, [column(0), column(1)], fps=1000))
    assert shown == 2
    assert light.steps == curtain.live_begin() + curtain.live_end()
    first, second = light.sent[:6], light.sent[6:]
    assert first == curtain.picture_packets(column(0))
    changes = {curtain.pixel_index(0, y): curtain.PIXEL_OFF for y in range(20)}
    changes |= {curtain.pixel_index(1, y): 0 for y in range(20)}
    assert second == curtain.pixel_packets(changes)


def test_stream_sends_nothing_for_a_repeated_frame():
    light = StreamLight()
    asyncio.run(display.stream(light, [column(3)] * 3, fps=1000))
    assert len(light.sent) == 6


def test_stream_closes_the_session_when_a_frame_fails():
    light = StreamLight()
    with pytest.raises(ValueError):
        asyncio.run(display.stream(light, [column(0), [[(0, 0, 0)]]], fps=1000))
    assert light.steps[-2:] == curtain.live_end()


def test_stream_refuses_small_mtu_before_sending():
    light = StreamLight(mtu=23)
    with pytest.raises(display.MtuTooSmallError):
        asyncio.run(display.stream(light, [column(0)]))
    assert light.steps == light.sent == []
