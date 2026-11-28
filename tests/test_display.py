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
