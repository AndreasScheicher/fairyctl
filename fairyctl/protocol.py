"""Packet framing and notification parsing. Pure byte handling, no Bluetooth.

Every packet we know of fits this frame (see docs/protocol.md):

    AA <command> <payload length> <payload ...> <checksum>
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

START_BYTE = 0xAA

Checksum = Callable[[bytes], int]


def checksum(data: bytes) -> int:
    """Sum of all bytes, modulo 256."""
    return sum(data) & 0xFF


def frame(command: int, payload: bytes = b"", checksum_fn: Checksum = checksum) -> bytes:
    """Wrap a payload in the AA/command/length header and append the checksum."""
    if not 0 <= command <= 0xFF:
        raise ValueError(f"command must fit in one byte, got {command}")
    if len(payload) > 0xFF:
        raise ValueError(f"payload too long ({len(payload)} bytes, max 255)")
    body = bytes([START_BYTE, command, len(payload)]) + payload
    return body + bytes([checksum_fn(body)])


def u16be(value: int) -> bytes:
    """Encode an unsigned 16-bit integer, big-endian."""
    return value.to_bytes(2, "big")


def to_hex(data: bytes) -> str:
    """Format bytes like 'aa 02 01 01 ae'."""
    return data.hex(" ")


def from_hex(text: str) -> bytes:
    """Parse hex such as 'aa 02 01 01', 'AA:02:01:01' or 'aa020101'."""
    digits = re.sub(r"[\s:,-]|0x", "", text, flags=re.IGNORECASE)
    try:
        return bytes.fromhex(digits)
    except ValueError:
        raise ValueError(f"not valid hex: {text!r}") from None


class NotificationKind(Enum):
    ACK = "ack"
    STATUS = "status"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Notification:
    kind: NotificationKind
    raw: bytes

    @property
    def checksum_ok(self) -> bool:
        return len(self.raw) >= 2 and checksum(self.raw[:-1]) == self.raw[-1]

    def __str__(self) -> str:
        note = "" if self.checksum_ok else "  (bad checksum)"
        return f"{self.kind.value:<7} {to_hex(self.raw)}{note}"


def parse_notification(data: bytes) -> Notification:
    """Classify a notification from the light: status packet, ACK, or unknown."""
    raw = bytes(data)
    if raw[:2] == bytes([START_BYTE, 0x01]):
        kind = NotificationKind.STATUS
    elif len(raw) == 4 and raw[0] == START_BYTE:
        kind = NotificationKind.ACK
    else:
        kind = NotificationKind.UNKNOWN
    return Notification(kind, raw)
