"""Bluetooth connection handling via bleak. Knows nothing about packet contents."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner

NotificationHandler = Callable[[bytes], None]


@dataclass(frozen=True)
class FoundDevice:
    address: str
    name: str | None
    rssi: int


async def scan(timeout: float = 5.0) -> list[FoundDevice]:
    """Discover nearby Bluetooth LE devices, strongest signal first."""
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    devices = [
        FoundDevice(device.address, device.name or adv.local_name, adv.rssi)
        for device, adv in found.values()
    ]
    return sorted(devices, key=lambda d: d.rssi, reverse=True)


class Light:
    """A connected light. Use as `async with Light(...) as light: await light.send(packet)`."""

    def __init__(
        self,
        address: str,
        write_char: str,
        notify_char: str | None = None,
        on_notification: NotificationHandler | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._client = BleakClient(address, timeout=timeout)
        self._write_char = write_char
        self._notify_char = notify_char
        self._on_notification = on_notification

    async def __aenter__(self) -> Light:
        await self.connect()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.disconnect()

    async def connect(self) -> None:
        await self._client.connect()
        if self._notify_char and self._on_notification:
            await self._client.start_notify(self._notify_char, self._handle_notification)

    async def disconnect(self) -> None:
        await self._client.disconnect()

    async def send(self, packet: bytes) -> None:
        char = self._client.services.get_characteristic(self._write_char)
        if char is None:
            raise LookupError(f"device has no characteristic {self._write_char}")
        # Prefer write-without-response when the light supports it; it is faster.
        response = "write-without-response" not in char.properties
        await self._client.write_gatt_char(char, packet, response=response)

    def _handle_notification(self, _sender: object, data: bytearray) -> None:
        assert self._on_notification is not None
        self._on_notification(bytes(data))
