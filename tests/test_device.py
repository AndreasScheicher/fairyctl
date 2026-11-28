"""Connection retry tests, using a fake BleakClient instead of real Bluetooth."""

import asyncio

import pytest
from bleak.exc import BleakError

from fairyctl import device


class FakeClient:
    """Fails the first `failures` connects across all instances, then succeeds."""

    failures = 0
    connects = 0

    def __init__(self, address, timeout):
        pass

    async def connect(self):
        FakeClient.connects += 1
        if FakeClient.connects <= FakeClient.failures:
            raise BleakError("disconnected")

    async def disconnect(self):
        pass


@pytest.fixture
def fake_client(monkeypatch):
    FakeClient.connects = 0
    monkeypatch.setattr(device, "BleakClient", FakeClient)
    return FakeClient


def make_light(attempts=3):
    return device.Light("AA:BB:CC:DD:EE:FF", "write-uuid", attempts=attempts, retry_delay=0)


def test_connect_retries_after_failure(fake_client):
    fake_client.failures = 2
    asyncio.run(make_light().connect())
    assert fake_client.connects == 3


def test_connect_gives_up_after_all_attempts(fake_client):
    fake_client.failures = 5
    with pytest.raises(BleakError, match="disconnected"):
        asyncio.run(make_light(attempts=3).connect())
    assert fake_client.connects == 3
