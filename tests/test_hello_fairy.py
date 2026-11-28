import pytest

from fairyctl.drivers import hello_fairy as hf


def test_info_request():
    assert hf.info_request() == bytes.fromhex("aa 00 00 aa")


def test_power_on():
    assert hf.power(True) == bytes.fromhex("aa 02 01 01 ae")


def test_power_off():
    assert hf.power(False) == bytes.fromhex("aa 02 01 00 ad")


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ((0, 1000, 1000), "aa 03 07 01 00 00 03 e8 03 e8 8b"),  # tested: light turns red
        ((240, 500, 300), "aa 03 07 01 00 f0 01 f4 01 2c c7"),
        ((359, 0, 100), "aa 03 07 01 01 67 00 00 00 64 81"),
    ],
)
def test_color(args, expected):
    assert hf.color(*args) == bytes.fromhex(expected)


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ((1, 1000), "aa 03 04 02 01 03 e8 9f"),  # tested: starts the Santa animation
        ((58, 500), "aa 03 04 02 3a 01 f4 e2"),
    ],
)
def test_preset(args, expected):
    assert hf.preset(*args) == bytes.fromhex(expected)


def test_color_defaults_to_full_saturation_and_brightness():
    assert hf.color(0) == hf.color(0, 1000, 1000)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"hue": 360},
        {"hue": -1},
        {"hue": 0, "saturation": 1001},
        {"hue": 0, "brightness": 0},
        {"hue": 0, "brightness": 1100},
        {"hue": 0, "brightness": 150},
    ],
)
def test_color_rejects_out_of_range(kwargs):
    with pytest.raises(ValueError):
        hf.color(**kwargs)


@pytest.mark.parametrize("number", [0, 59])
def test_preset_rejects_out_of_range(number):
    with pytest.raises(ValueError):
        hf.preset(number)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0, 100), (49, 100), (150, 200), (549, 500), (1000, 1000), (5000, 1000)],
)
def test_snap_brightness(value, expected):
    assert hf.snap_brightness(value) == expected


@pytest.mark.parametrize(
    ("rgb", "expected"),
    [
        ((255, 0, 0), (0, 1000, 1000)),
        ((0, 255, 0), (120, 1000, 1000)),
        ((0, 0, 255), (240, 1000, 1000)),
        ((255, 255, 255), (0, 0, 1000)),
        ((0, 0, 0), (0, 0, 100)),
        ((128, 0, 128), (300, 1000, 500)),
        ((255, 0, 1), (0, 1000, 1000)),  # hue 359.76 wraps round to 0
    ],
)
def test_rgb_to_hsb(rgb, expected):
    assert hf.rgb_to_hsb(*rgb) == expected


def test_rgb_rejects_out_of_range():
    with pytest.raises(ValueError):
        hf.rgb_to_hsb(256, 0, 0)


# The reply of a real 20x20 curtain to info_request(), payload only.
CURTAIN_INFO = bytes.fromhex(
    "34 2e 37 2e 32 32 35 30 32 35 00 00 00 00 00 00 00 00 00 00 01 90 14 01 14 02 03 02 07 08 03"
)


def test_parse_info_from_real_curtain():
    info = hf.parse_info(CURTAIN_INFO)
    assert info == hf.DeviceInfo(
        firmware="4.7.2", model="25025", led_count=400, columns=20, rows=20, diy_type=3
    )
    assert "400 (20 columns x 20 rows)" in str(info)


def test_parse_info_rejects_short_payload():
    with pytest.raises(ValueError):
        hf.parse_info(CURTAIN_INFO[:26])
