"""CLI tests that never open a Bluetooth connection."""

from datetime import datetime

import pytest
from bleak.exc import BleakDeviceNotFoundError

from fairyctl import cli


@pytest.fixture(autouse=True)
def no_bluetooth(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("test tried to connect to a light")

    monkeypatch.setattr(cli, "Light", fail)
    monkeypatch.delenv(cli.ADDRESS_ENV, raising=False)


def test_missing_address_is_an_error(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["on"])
    assert exc.value.code == 2
    assert cli.ADDRESS_ENV in capsys.readouterr().err


def test_address_from_environment(monkeypatch):
    monkeypatch.setenv(cli.ADDRESS_ENV, "AA:BB:CC:DD:EE:FF")
    args = cli.build_parser().parse_args(["off"])
    assert args.address == "AA:BB:CC:DD:EE:FF"


@pytest.mark.parametrize(
    "argv",
    [["color", "400"], ["rgb", "300", "0", "0"], ["preset", "99"], ["raw", "zz"]],
)
def test_invalid_values_fail_before_connecting(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([*argv, "-a", "AA:BB:CC:DD:EE:FF"])
    assert exc.value.code == 2
    assert "must be" in capsys.readouterr().err or argv[0] == "raw"


def test_raw_is_not_sent_without_confirmation(capsys):
    # stdin is not a terminal under pytest, so raw must refuse without --yes.
    assert cli.main(["raw", "aa 02 01 01", "-c", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    assert "Not sent." in capsys.readouterr().out


@pytest.mark.parametrize(("percent", "expected"), [(10, 100), (55, 600), (100, 1000), (0, 100)])
def test_percent_to_brightness(percent, expected):
    assert cli.percent_to_brightness(percent) == expected


def test_percent_options_are_range_checked(capsys):
    with pytest.raises(SystemExit):
        cli.main(["color", "0", "-b", "150", "-a", "AA:BB:CC:DD:EE:FF"])
    assert "between 0 and 100" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (TimeoutError(), "timed out connecting"),
        (BleakDeviceNotFoundError("AA:BB:CC:DD:EE:FF"), "phone app is connected"),
        (OSError(), "OSError"),
        (LookupError("no such characteristic"), "LookupError: no such characteristic"),
    ],
)
def test_bluetooth_errors_are_never_blank(monkeypatch, capsys, error, expected):
    class BrokenLight:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            raise error

        async def __aexit__(self, *exc_info):
            pass

    monkeypatch.setattr(cli, "Light", BrokenLight)
    assert cli.main(["off", "-a", "AA:BB:CC:DD:EE:FF"]) == 1
    assert expected in capsys.readouterr().err


def test_timed_notification_has_time_of_day(monkeypatch, capsys):
    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 11, 28, 14, 5, 9, 730000)

    monkeypatch.setattr(cli, "datetime", FixedClock)
    cli.print_timed_notification(bytes.fromhex("aa 02 00 ac"))
    assert capsys.readouterr().out == "14:05:09.7 <- ack       aa 02 00 ac\n"
