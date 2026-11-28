"""CLI tests that never open a Bluetooth connection."""

import pytest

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
