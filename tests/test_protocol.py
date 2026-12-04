import pytest

from fairyctl.protocol import (
    Mode,
    NotificationKind,
    Status,
    checksum,
    frame,
    from_hex,
    parse_notification,
    to_hex,
)


def test_checksum_is_sum_mod_256():
    assert checksum(bytes.fromhex("aa 02 01 01")) == 0xAE
    assert checksum(bytes([0xFF, 0x02])) == 0x01
    assert checksum(b"") == 0


def test_frame_adds_header_length_and_checksum():
    assert frame(0x02, b"\x01") == bytes.fromhex("aa 02 01 01 ae")
    assert frame(0x02) == bytes.fromhex("aa 02 00 ac")


@pytest.mark.parametrize("command", [-1, 256])
def test_frame_rejects_bad_command(command):
    with pytest.raises(ValueError):
        frame(command)


def test_frame_rejects_long_payload():
    with pytest.raises(ValueError):
        frame(0x03, bytes(256))


@pytest.mark.parametrize("text", ["aa 02 01 01", "AA:02:01:01", "aa020101", "0xaa 0x02 0x01 0x01"])
def test_from_hex_accepts_common_formats(text):
    assert from_hex(text) == bytes.fromhex("aa 02 01 01")


def test_from_hex_rejects_garbage():
    with pytest.raises(ValueError):
        from_hex("aa 0")


def test_to_hex():
    assert to_hex(bytes.fromhex("aa0201 01ae")) == "aa 02 01 01 ae"


def test_parse_power_ack():
    note = parse_notification(bytearray.fromhex("aa 02 00 ac"))
    assert note.kind is NotificationKind.ACK
    assert note.raw == bytes.fromhex("aa 02 00 ac")
    assert note.checksum_ok


def test_parse_status():
    note = parse_notification(bytes.fromhex("aa 01 02 01 00 ae"))
    assert note.kind is NotificationKind.STATUS
    assert note.checksum_ok


def test_status_in_scene_mode():
    # Layout seen on real hardware after remote presses: timer, power, mode, scene, brightness.
    note = parse_notification(frame(0x01, bytes.fromhex("00 00 0e 01 02 2a 00 37")))
    assert note.status == Status(on=True, mode=Mode.SCENE, timer=14, scene=0x2A, brightness=55)
    assert str(note).endswith("(on, scene, #42, 55%, timer 14)")


def test_status_off():
    status = parse_notification(frame(0x01, bytes.fromhex("00 00 00 00 02 05 00 64"))).status
    assert not status.on
    assert status.scene == 5


def test_status_in_colour_mode():
    note = parse_notification(frame(0x01, bytes.fromhex("00 00 00 01 01 00 78 01 f4 03 e8")))
    assert note.status == Status(
        on=True, mode=Mode.COLOUR, timer=0, hue=120, saturation=500, brightness=100
    )


def test_status_in_unknown_layout_keeps_what_is_shared():
    # Music mode sends a longer payload that isn't decoded yet.
    payload = bytes.fromhex("00 00 00 01 03 10 20 03 e8 00 00 03 e8")
    status = parse_notification(frame(0x01, payload)).status
    assert status == Status(on=True, mode=Mode.MUSIC, timer=0)


def test_status_is_none_for_short_or_other_notifications():
    assert parse_notification(bytes.fromhex("aa 01 02 01 00 ae")).status is None
    assert parse_notification(bytes.fromhex("aa 02 00 ac")).status is None


def test_short_status_is_not_mistaken_for_ack():
    assert parse_notification(bytes.fromhex("aa 01 00 ab")).kind is NotificationKind.STATUS


@pytest.mark.parametrize("hex_text", ["", "00 01 02 03", "aa 05 00 00 00"])
def test_parse_unknown(hex_text):
    assert parse_notification(bytes.fromhex(hex_text)).kind is NotificationKind.UNKNOWN


def test_bad_checksum_is_flagged():
    note = parse_notification(bytes.fromhex("aa 02 00 ad"))
    assert not note.checksum_ok
    assert "bad checksum" in str(note)


def test_notification_str():
    assert str(parse_notification(bytes.fromhex("aa 02 00 ac"))) == "ack       aa 02 00 ac"


def test_parse_color_ack():
    # Seen on real hardware after sending a colour packet.
    note = parse_notification(bytes.fromhex("aa 03 00 ad"))
    assert note.kind is NotificationKind.ACK
    assert note.checksum_ok


def test_parse_countdown():
    # Seen on real hardware: sent every 5 s while a power countdown is running.
    note = parse_notification(bytes.fromhex("aa 04 04 00 00 0d 89 48"))
    assert note.kind is NotificationKind.COUNTDOWN
    assert note.checksum_ok
    assert note.countdown_seconds == 3465
    assert str(note) == "countdown aa 04 04 00 00 0d 89 48  (0:57:45 left)"


def test_countdown_seconds_is_none_for_other_kinds():
    assert parse_notification(bytes.fromhex("aa 02 00 ac")).countdown_seconds is None


INFO_REPLY = bytes.fromhex(
    "aa 00 1f 34 2e 37 2e 32 32 35 30 32 35 00 00 00 00 00 00 00 00 00 00 "
    "01 90 14 01 14 02 03 02 07 08 03 93"
)


def test_parse_info_reply():
    note = parse_notification(INFO_REPLY)
    assert note.kind is NotificationKind.INFO
    assert note.checksum_ok
    assert note.payload == INFO_REPLY[3:-1]


@pytest.mark.parametrize("hex_text", ["", "aa 00", "aa 05 00 00 00", "00 01 02 03"])
def test_payload_is_empty_for_malformed_frames(hex_text):
    assert parse_notification(bytes.fromhex(hex_text)).payload == b""
