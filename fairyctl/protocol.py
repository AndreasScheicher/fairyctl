"""Packet framing and notification parsing. Pure byte handling, no Bluetooth.

Every packet we know of fits this frame (see docs/protocol.md):

    AA <command> <payload length> <payload ...> <checksum>
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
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


class Mode(Enum):
    COLOUR = 1
    SCENE = 2
    MUSIC = 3


@dataclass(frozen=True)
class Status:
    """What the light reports after every change, including presses on its remote.

    `timer` is a countdown byte (14 after the remote's 1H, 56 after 4H, 0 for none).
    `scene` is the built-in animation's number and `brightness` a percentage, in
    scene mode; `hue` (0-359) and `saturation` (0-1000) are set in colour mode.
    """

    on: bool
    mode: Mode | int
    timer: int
    scene: int | None = None
    brightness: int | None = None
    hue: int | None = None
    saturation: int | None = None

    def __str__(self) -> str:
        mode = self.mode.name.lower() if isinstance(self.mode, Mode) else f"mode {self.mode}"
        parts = ["on" if self.on else "off", mode]
        if self.scene is not None:
            parts.append(f"#{self.scene}")
        if self.hue is not None:
            parts.append(f"hue {self.hue} sat {self.saturation}")
        if self.brightness is not None:
            parts.append(f"{self.brightness}%")
        if self.timer:
            parts.append(f"timer {self.timer}")
        return ", ".join(parts)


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

    @property
    def status(self) -> Status | None:
        """The decoded state, for STATUS notifications in a layout we know."""
        data = self.payload
        if self.kind is not NotificationKind.STATUS or len(data) < 5:
            return None
        try:
            mode: Mode | int = Mode(data[4])
        except ValueError:
            mode = data[4]
        status = Status(on=data[3] == 1, mode=mode, timer=data[2])
        if mode is Mode.SCENE and len(data) == 8:
            return replace(status, scene=data[5], brightness=data[7])
        if mode is Mode.COLOUR and len(data) == 11:
            hue, saturation, value = (int.from_bytes(data[i : i + 2], "big") for i in (5, 7, 9))
            return replace(status, hue=hue, saturation=saturation, brightness=value // 10)
        return status

    def __str__(self) -> str:
        text = f"{self.kind.value:<9} {to_hex(self.raw)}"
        if self.countdown_seconds is not None:
            hours, rest = divmod(self.countdown_seconds, 3600)
            text += f"  ({hours}:{rest // 60:02}:{rest % 60:02} left)"
        if self.status is not None:
            text += f"  ({self.status})"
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
