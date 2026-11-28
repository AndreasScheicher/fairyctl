"""Packet framing and notification parsing. Pure byte handling, no Bluetooth.

Every packet we know of fits this frame (see docs/protocol.md):

    AA <command> <payload length> <payload ...> <checksum>
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

START_BYTE = 0xAA


def checksum(data: bytes) -> int:
    """Sum of all bytes, modulo 256."""
    return sum(data) & 0xFF


def frame(command: int, payload: bytes = b"") -> bytes:
    """Wrap a payload in the AA/command/length header and append the checksum."""
    if not 0 <= command <= 0xFF:
        raise ValueError(f"command must fit in one byte, got {command}")
    if len(payload) > 0xFF:
        raise ValueError(f"payload too long ({len(payload)} bytes, max 255)")
    body = bytes([START_BYTE, command, len(payload)]) + payload
    return body + bytes([checksum(body)])


def check_range(name: str, value: int, low: int, high: int) -> None:
    """Raise ValueError unless low <= value <= high. Used before packing values."""
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}, got {value}")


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
    COUNTDOWN = "countdown"
    INFO = "info"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Notification:
    kind: NotificationKind
    raw: bytes

    @property
    def checksum_ok(self) -> bool:
        return len(self.raw) >= 2 and checksum(self.raw[:-1]) == self.raw[-1]

    @property
    def payload(self) -> bytes:
        """The bytes between the header and the checksum, if the frame is well formed."""
        if len(self.raw) < 4 or self.raw[0] != START_BYTE or len(self.raw) != 4 + self.raw[2]:
            return b""
        return self.raw[3:-1]

    @property
    def countdown_seconds(self) -> int | None:
        """Seconds left on the power countdown, for COUNTDOWN notifications."""
        if self.kind is not NotificationKind.COUNTDOWN:
            return None
        return int.from_bytes(self.raw[3:7], "big")

    def __str__(self) -> str:
        text = f"{self.kind.value:<9} {to_hex(self.raw)}"
        if self.countdown_seconds is not None:
            hours, rest = divmod(self.countdown_seconds, 3600)
            text += f"  ({hours}:{rest // 60:02}:{rest % 60:02} left)"
        if not self.checksum_ok:
            text += "  (bad checksum)"
        return text


def parse_notification(data: bytes) -> Notification:
    """Classify a notification from the light."""
    raw = bytes(data)
    if raw[:2] == bytes([START_BYTE, 0x01]):
        kind = NotificationKind.STATUS
    elif len(raw) == 4 and raw[0] == START_BYTE:
        kind = NotificationKind.ACK
    elif raw[:3] == bytes([START_BYTE, 0x04, 0x04]) and len(raw) == 8:
        kind = NotificationKind.COUNTDOWN
    elif raw[:2] == bytes([START_BYTE, 0x00]):
        kind = NotificationKind.INFO
    else:
        kind = NotificationKind.UNKNOWN
    return Notification(kind, raw)
