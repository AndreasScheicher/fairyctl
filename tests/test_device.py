"""Light tests, using a fake BleakClient instead of real Bluetooth."""

import asyncio

import pytest
from bleak.exc import BleakError

from fairyctl import device


class FakeCharacteristic:
    properties = ["write", "write-without-response"]


class FakeServices:
    def get_characteristic(self, uuid):
        return FakeCharacteristic() if uuid == "write-uuid" else None


class FakeClient:
    """Fails the first `failures` connects across all instances, then succeeds."""

    failures = 0
    connects = 0
    writes: list = []

    def __init__(self, address, timeout):
        self.services = FakeServices()

    async def connect(self):
        FakeClient.connects += 1
        if FakeClient.connects <= FakeClient.failures:
            raise BleakError("disconnected")

    async def disconnect(self):
        pass

    async def write_gatt_char(self, char, data, response):
        FakeClient.writes.append((data, response))


@pytest.fixture
def fake_client(monkeypatch):
    FakeClient.connects = 0
    FakeClient.failures = 0
    FakeClient.writes = []
    monkeypatch.setattr(device, "BleakClient", FakeClient)
    return FakeClient


def make_light(attempts=3, **kwargs):
    return device.Light(
        "AA:BB:CC:DD:EE:FF", "write-uuid", attempts=attempts, retry_delay=0, **kwargs
    )


def test_send_writes_without_response_and_reports_the_packet(fake_client):
    sent = []
    light = make_light(on_send=sent.append)
    asyncio.run(light.send(b"\xaa\x02\x01\x01\xae"))
    assert fake_client.writes == [(b"\xaa\x02\x01\x01\xae", False)]
    assert sent == [b"\xaa\x02\x01\x01\xae"]


def test_send_steps_sends_in_order(fake_client):
    light = make_light()
    asyncio.run(light.send_steps([(b"\x01", 0), (b"\x02", 0)]))
    assert [data for data, _ in fake_client.writes] == [b"\x01", b"\x02"]


def test_send_fails_for_unknown_characteristic(fake_client):
    light = device.Light("AA:BB:CC:DD:EE:FF", "other-uuid")
    with pytest.raises(LookupError):
        asyncio.run(light.send(b"\x01"))
    assert fake_client.writes == []


def test_connect_retries_after_failure(fake_client):
    fake_client.failures = 2
    asyncio.run(make_light().connect())
    assert fake_client.connects == 3


def test_connect_gives_up_after_all_attempts(fake_client):
    fake_client.failures = 5
    with pytest.raises(BleakError, match="disconnected"):
        asyncio.run(make_light(attempts=3).connect())
    assert fake_client.connects == 3


def test_watchers_see_notifications_until_they_stop(fake_client):
    first, second = bytes.fromhex("aa0200ac"), bytes.fromhex("aa0300ad")
    seen, watched = [], []
    light = make_light(on_notification=seen.append)
    stop = light.watch(watched.append)
    light._handle_notification(None, bytearray(first))
    stop()
    light._handle_notification(None, bytearray(second))
    assert seen == [first, second]
    assert watched == [first]
