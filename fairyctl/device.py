"""Bluetooth connection handling via bleak. Knows nothing about packet contents."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

log = logging.getLogger(__name__)

NotificationHandler = Callable[[bytes], None]
SendHandler = Callable[[bytes], None]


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
        on_send: SendHandler | None = None,
        timeout: float = 10.0,
        attempts: int = 3,
        retry_delay: float = 1.5,
    ) -> None:
        self._address = address
        self._timeout = timeout
        self._attempts = attempts
        self._retry_delay = retry_delay
        self._client = BleakClient(address, timeout=timeout)
        self._write_char = write_char
        self._notify_char = notify_char
        self._on_notification = on_notification
        self._watchers: list[NotificationHandler] = []
        self._on_send = on_send

    async def __aenter__(self) -> Light:
        await self.connect()
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.disconnect()

    async def connect(self) -> None:
        # Reconnecting right after a disconnect often fails (especially on Windows)
        # while the light is still settling, so retry a few times with a short pause.
        for attempt in range(1, self._attempts + 1):
            try:
                await self._connect_once()
                return
            except (BleakError, TimeoutError) as exc:
                if attempt == self._attempts:
                    raise
                log.warning("connect attempt %d failed (%r), retrying", attempt, exc)
                with contextlib.suppress(BleakError, OSError):
                    await self._client.disconnect()
                await asyncio.sleep(self._retry_delay)
                self._client = BleakClient(self._address, timeout=self._timeout)

    async def _connect_once(self) -> None:
        await self._client.connect()
        if self._notify_char:
            await self._client.start_notify(self._notify_char, self._handle_notification)

    async def disconnect(self) -> None:
        await self._client.disconnect()

    @property
    def mtu_size(self) -> int:
        """The negotiated Bluetooth MTU; a write can carry at most mtu_size - 3 bytes."""
        return self._client.mtu_size

    async def send(self, packet: bytes) -> None:
        char = self._client.services.get_characteristic(self._write_char)
        if char is None:
            raise LookupError(f"device has no characteristic {self._write_char}")
        if self._on_send:
            self._on_send(packet)
        # Prefer write-without-response when the light supports it; it is faster.
        response = "write-without-response" not in char.properties
        await self._client.write_gatt_char(char, packet, response=response)

    async def send_steps(self, steps: Iterable[tuple[bytes, float]]) -> None:
        """Send packets one by one, pausing the given number of seconds after each."""
        for packet, pause in steps:
            await self.send(packet)
            await asyncio.sleep(pause)

    def watch(self, handler: NotificationHandler) -> Callable[[], None]:
        """Also pass notifications to `handler`, until the returned function is called."""
        self._watchers.append(handler)
        return lambda: self._watchers.remove(handler)

    def _handle_notification(self, _sender: object, data: bytearray) -> None:
        if self._on_notification:
            self._on_notification(bytes(data))
        for handler in list(self._watchers):
            handler(bytes(data))
