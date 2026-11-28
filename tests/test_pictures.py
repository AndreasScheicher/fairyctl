"""DIY picture packets for 20x20 curtains, and the built-in test patterns."""

import pytest

from fairyctl import patterns
from fairyctl.drivers import hello_fairy as hf
from fairyctl.protocol import checksum


def solid(rgb):
    return [[rgb] * 20 for _ in range(20)]


@pytest.mark.parametrize(
    ("action", "effect", "brightness", "speed", "expected"),
    [
        (0x03, hf.Effect.STILL, 100, 100, "aa d0 04 00 64 64 03 49"),
        (0x00, hf.Effect.STILL, 100, 100, "aa d0 04 00 64 64 00 46"),
        (0x04, hf.Effect.STILL, 100, 100, "aa d0 04 00 64 64 04 4a"),
        (0x01, hf.Effect.STILL, 100, 100, "aa d0 04 00 64 64 01 47"),
        (0x01, hf.Effect.BLINK, 100, 100, "aa d0 04 05 64 64 01 4c"),
        (0x01, hf.Effect.STILL, 50, 20, "aa d0 04 00 32 14 01 c5"),
    ],
)
def test_diy_mode(action, effect, brightness, speed, expected):
    assert hf.diy_mode(action, effect, brightness, speed) == bytes.fromhex(expected)


@pytest.mark.parametrize("kwargs", [{"brightness": 101}, {"speed": -1}])
def test_diy_mode_rejects_out_of_range(kwargs):
    with pytest.raises(ValueError):
        hf.diy_mode(0x01, **kwargs)


@pytest.mark.parametrize(
    ("rgb", "expected"),
    [
        ((255, 0, 0), 0),
        ((0, 255, 0), 60),
        ((0, 0, 255), 120),
        ((255, 0, 1), 180),  # hue 359.8 degrees: the top of the range, not 0
        ((0, 0, 0), hf.PIXEL_OFF),
        ((10, 0, 0), hf.PIXEL_OFF),  # too dark to show
        ((255, 255, 255), hf.PIXEL_WHITE),
        ((255, 240, 240), hf.PIXEL_WHITE),  # too pale for a hue
    ],
)
def test_pixel_byte(rgb, expected):
    assert hf.pixel_byte(*rgb) == expected


def test_pixel_byte_rejects_out_of_range():
    with pytest.raises(ValueError):
        hf.pixel_byte(0, 256, 0)


@pytest.mark.parametrize(
    ("x", "y", "expected"), [(0, 0, 0), (0, 19, 19), (1, 0, 20), (19, 19, 399)]
)
def test_pixel_index_is_column_by_column(x, y, expected):
    assert hf.pixel_index(x, y) == expected


def test_picture_packets_sizes_and_framing():
    packets = hf.picture_packets(solid((255, 0, 0)))
    assert [len(p) for p in packets] == [242] * 5 + [20]
    for packet in packets:
        assert packet[:2] == bytes([0xAA, 0xDA])
        assert packet[2] == len(packet) - 4
        assert packet[3] == 0x01
        assert packet[-1] == checksum(packet[:-1])


def test_picture_packets_cover_every_pixel_once():
    packets = hf.picture_packets(solid((0, 0, 255)))
    seen = []
    for packet in packets:
        entries = packet[4:-1]
        for i in range(0, len(entries), 3):
            index = int.from_bytes(entries[i : i + 2], "big")
            assert entries[i + 2] == 120  # blue
            seen.append(index)
    assert seen == list(range(400))


def test_picture_packets_place_pixels_by_column():
    grid = solid((0, 0, 0))
    grid[0][1] = (255, 0, 0)  # x=1, y=0: index 20
    first = hf.picture_packets(grid)[0]
    assert first[4 : 4 + 3] == bytes([0x00, 0x00, hf.PIXEL_OFF])  # index 0
    assert first[4 + 20 * 3 : 4 + 21 * 3] == bytes([0x00, 20, 0])  # index 20, red


@pytest.mark.parametrize("grid", [solid((0, 0, 0))[:19], [row[:19] for row in solid((0, 0, 0))]])
def test_picture_packets_rejects_wrong_size(grid):
    with pytest.raises(ValueError):
        hf.picture_packets(grid)


def test_picture_upload_order():
    steps = hf.picture_upload(solid((255, 0, 0)), hf.Effect.BREATHE, 80, 30)
    packets = [packet for packet, _ in steps]
    assert packets[0] == hf.power(True)
    assert packets[1] == hf.diy_mode(hf.DIY_ACTION_PREPARE, hf.Effect.BREATHE, 80, 30)
    assert packets[2] == hf.diy_mode(hf.DIY_ACTION_BEGIN, hf.Effect.BREATHE, 80, 30)
    assert packets[3:9] == hf.picture_packets(solid((255, 0, 0)))
    assert packets[9] == hf.diy_mode(hf.DIY_ACTION_END, hf.Effect.BREATHE, 80, 30)
    assert packets[10] == hf.diy_mode(hf.DIY_ACTION_SHOW, hf.Effect.BREATHE, 80, 30)
    assert len(steps) == 11
    assert 3 < sum(pause for _, pause in steps) < 4


@pytest.mark.parametrize("name", sorted(patterns.PATTERNS))
def test_patterns_are_20_by_20(name):
    grid = patterns.PATTERNS[name]()
    assert len(grid) == 20
    assert all(len(row) == 20 for row in grid)
    hf.picture_packets(grid)  # encodes without errors


def test_orientation_corners():
    grid = patterns.orientation()
    assert grid[0][0] == patterns.RED
    assert grid[0][19] == patterns.GREEN
    assert grid[19][0] == patterns.BLUE
    assert grid[19][19] == patterns.OFF


def test_rainbow_starts_red_on_the_left():
    grid = patterns.rainbow()
    assert grid[0][0] == (255, 0, 0)
    assert grid[0][0] == grid[19][0]
    assert grid[0][1] != grid[0][0]


def test_picture_packets_carry_the_slot_number():
    assert all(p[3] == 0x01 for p in hf.picture_packets(solid((255, 0, 0))))
    assert all(p[3] == 0x02 for p in hf.picture_packets(solid((255, 0, 0)), slot=2))


@pytest.mark.parametrize("slot", [0, 3])
def test_picture_packets_rejects_bad_slot(slot):
    with pytest.raises(ValueError):
        hf.picture_packets(solid((255, 0, 0)), slot=slot)


def test_animation_upload_matches_the_capture():
    first, second = solid((255, 0, 0)), solid((0, 0, 255))
    packets = [packet for packet, _ in hf.animation_upload(first, second, speed=100)]
    captured = {  # documented by hello_fairy_ble from a capture of the official app
        "init": "aa d0 04 05 64 64 07 52",
        "slot1_begin": "aa d7 02 01 00 84",
        "upload": "aa d0 04 05 64 64 00 4b",
        "slot1_end": "aa d7 02 01 02 86",
        "slot2_begin": "aa d7 02 02 00 85",
        "slot2_end": "aa d7 02 02 02 87",
        "play": "aa d0 04 05 64 64 02 4d",
        "style": "aa dc 01 00 87",
    }
    expected = [
        hf.power(True),
        bytes.fromhex(captured["init"]),
        bytes.fromhex(captured["slot1_begin"]),
        bytes.fromhex(captured["upload"]),
        *hf.picture_packets(first, slot=1),
        bytes.fromhex(captured["slot1_end"]),
        bytes.fromhex(captured["slot2_begin"]),
        *hf.picture_packets(second, slot=2),
        bytes.fromhex(captured["slot2_end"]),
        bytes.fromhex(captured["play"]),
        bytes.fromhex(captured["style"]),
    ]
    assert packets == expected


@pytest.mark.parametrize("name", sorted(patterns.ANIMATIONS))
def test_animations_have_two_different_frames(name):
    first, second = patterns.ANIMATIONS[name]()
    assert first != second
    hf.animation_upload(first, second)  # encodes without errors


def test_from_text_rejects_wrong_size():
    with pytest.raises(ValueError):
        patterns.from_text(["#" * 20] * 19, patterns.RED)


def test_hearts_are_symmetric():
    for rows in (patterns.BIG_HEART, patterns.SMALL_HEART):
        assert all(row == row[::-1] for row in rows)


def test_animation_speed_and_brightness_go_into_every_d0_packet():
    first, second = solid((255, 0, 0)), solid((0, 0, 255))
    packets = [packet for packet, _ in hf.animation_upload(first, second, brightness=60, speed=20)]
    d0 = [p for p in packets if p[1] == hf.CMD_DIY_MODE]
    assert [p[3:7] for p in d0] == [
        bytes([0x05, 60, 20, 0x07]),
        bytes([0x05, 60, 20, 0x00]),
        bytes([0x05, 60, 20, 0x02]),
    ]
    assert all(p[-1] == checksum(p[:-1]) for p in d0)


@pytest.mark.parametrize("kwargs", [{"speed": 101}, {"brightness": -1}])
def test_animation_rejects_out_of_range(kwargs):
    with pytest.raises(ValueError):
        hf.animation_upload(solid((255, 0, 0)), solid((0, 0, 255)), **kwargs)


def test_animation_defaults_to_the_slowest_speed():
    packets = [p for p, _ in hf.animation_upload(solid((255, 0, 0)), solid((0, 0, 255)))]
    assert all(p[5] == 0 for p in packets if p[1] == hf.CMD_DIY_MODE)
