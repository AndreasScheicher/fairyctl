"""CLI tests that never open a Bluetooth connection."""

import functools
import itertools
import random
import textwrap
from datetime import datetime, timedelta

import pytest
from bleak.exc import BleakDeviceNotFoundError

from fairyctl import cli, games
from fairyctl.games import engine


@pytest.fixture(autouse=True)
def no_bluetooth(monkeypatch, tmp_path):
    def fail(*args, **kwargs):
        raise AssertionError("test tried to connect to a light")

    monkeypatch.setattr(cli, "Light", fail)
    monkeypatch.delenv(cli.ADDRESS_ENV, raising=False)
    # Never read the real user's config file.
    monkeypatch.setenv(cli.config.CONFIG_ENV, str(tmp_path / "missing.toml"))


def test_missing_address_is_an_error(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["on"])
    assert exc.value.code == 2
    assert cli.ADDRESS_ENV in capsys.readouterr().err


def test_address_from_environment(monkeypatch):
    monkeypatch.setenv(cli.ADDRESS_ENV, "AA:BB:CC:DD:EE:FF")
    assert cli.default_address() == "AA:BB:CC:DD:EE:FF"


def test_address_from_config_file(monkeypatch, tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('address = "11:22:33:44:55:66"')
    monkeypatch.setenv(cli.config.CONFIG_ENV, str(path))
    assert cli.default_address() == "11:22:33:44:55:66"
    monkeypatch.setenv(cli.ADDRESS_ENV, "AA:BB:CC:DD:EE:FF")
    assert cli.default_address() == "AA:BB:CC:DD:EE:FF"  # the environment wins


def test_command_line_address_wins():
    args = cli.build_parser("11:22:33:44:55:66").parse_args(["off", "-a", "AA:BB:CC:DD:EE:FF"])
    assert args.address == "AA:BB:CC:DD:EE:FF"


def test_broken_config_is_reported(monkeypatch, tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text("address = ")
    monkeypatch.setenv(cli.config.CONFIG_ENV, str(path))
    assert cli.main(["off"]) == 2
    assert "Config error" in capsys.readouterr().err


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


def test_short_hex_truncates_long_packets():
    assert cli.short_hex(bytes.fromhex("aa 02 00 ac")) == "aa 02 00 ac"
    assert cli.short_hex(bytes(242)).endswith(" ... (242 bytes)")


class RecordingLight:
    """Stands in for Light: records sent packets and reports a fixed MTU."""

    mtu = 247
    sent: list = []

    def __init__(self, *args, **kwargs):
        RecordingLight.sent = []

    @property
    def mtu_size(self):
        return RecordingLight.mtu

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        pass

    async def send(self, packet):
        RecordingLight.sent.append(packet)

    def watch(self, handler):
        return lambda: None

    async def send_steps(self, steps):
        for packet, _pause in steps:
            await self.send(packet)


@pytest.fixture
def recording_light(monkeypatch):
    async def no_sleep(_seconds):
        pass

    monkeypatch.setattr(cli, "Light", RecordingLight)
    monkeypatch.setattr(cli.asyncio, "sleep", no_sleep)
    RecordingLight.mtu = 247
    return RecordingLight


def test_picture_is_not_sent_without_confirmation(capsys):
    # stdin is not a terminal under pytest, and the autouse fixture forbids connecting.
    assert cli.main(["picture", "orientation", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    assert "Not sent." in capsys.readouterr().out


def test_picture_sends_the_whole_upload(recording_light):
    assert cli.main(["picture", "rainbow", "--yes", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    expected = [packet for packet, _ in cli.curtain.picture_upload(cli.patterns.rainbow())]
    assert recording_light.sent == expected


def test_picture_refuses_small_mtu(recording_light, capsys):
    recording_light.mtu = 23
    assert cli.main(["picture", "rainbow", "--yes", "-a", "AA:BB:CC:DD:EE:FF"]) == 1
    assert recording_light.sent == []
    assert "MTU is 23" in capsys.readouterr().err


def test_animation_is_not_sent_without_confirmation(capsys):
    assert cli.main(["animation", "heartbeat", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    assert "Not sent." in capsys.readouterr().out


def test_animation_sends_the_whole_upload(recording_light):
    assert cli.main(["animation", "heartbeat", "--yes", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    expected = [packet for packet, _ in cli.curtain.animation_upload(*cli.patterns.heartbeat())]
    assert recording_light.sent == expected


@pytest.fixture
def scene_config(monkeypatch, tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        textwrap.dedent(
            """
            [weather]
            latitude = 52.0
            longitude = 4.0

            [weather.places.rome]
            latitude = 41.9
            longitude = 12.5
            flag = "it"

            [tram]
            stop = "30001234"
            """
        )
    )
    monkeypatch.setenv(cli.config.CONFIG_ENV, str(path))


def fake_weather(latitude, longitude):
    assert (latitude, longitude) in {(52.0, 4.0), (41.9, 12.5)}
    return cli.weather.Weather(7.6, 3.2, 9.1, 64, 61, True, (40, 75), (7.6, 8.1))


def fake_departures(stop):
    assert stop == "30001234"
    soon = datetime.now() + timedelta(minutes=5)
    return [cli.tram.Departure("3", "Centrum", soon)]


@pytest.mark.parametrize(("command", "pictures"), [("weather", 8), ("tram", 1), ("dashboard", 2)])
def test_scene_preview_needs_no_light(monkeypatch, capsys, scene_config, command, pictures):
    monkeypatch.setattr(cli.weather, "fetch", fake_weather)
    monkeypatch.setattr(cli.tram, "fetch", fake_departures)
    assert cli.main([command, "--preview"]) == 0
    assert capsys.readouterr().out.count("┘") == pictures


def test_weather_is_uploaded_as_an_animation(monkeypatch, recording_light, scene_config):
    monkeypatch.setattr(cli.weather, "fetch", fake_weather)
    assert cli.main(["weather", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    frames = cli.weather.frames(fake_weather(52.0, 4.0))
    speed = cli.weather.SPEED
    steps = cli.curtain.frames_upload(frames, speed=speed)
    assert recording_light.sent == [p for p, _ in steps]


def test_scene_speed_can_be_changed(monkeypatch, recording_light, scene_config):
    monkeypatch.setattr(cli.weather, "fetch", fake_weather)
    assert cli.main(["weather", "-s", "70", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    frames = cli.weather.frames(fake_weather(52.0, 4.0))
    assert recording_light.sent == [p for p, _ in cli.curtain.frames_upload(frames, speed=70)]


def test_weather_for_another_place_shows_its_flag(monkeypatch, capsys, scene_config):
    fetched = []
    monkeypatch.setattr(
        cli.weather, "fetch", lambda *where: fetched.append(where) or fake_weather(*where)
    )
    monkeypatch.setattr(cli.render, "preview", lambda grid: str(grid[1][15:]))
    assert cli.main(["weather", "--place", "rome", "--preview"]) == 0
    assert fetched == [(41.9, 12.5)]
    green, white, red = cli.render.GREEN, cli.render.WHITE, cli.render.RED
    assert str([green, green, white, red, red]) in capsys.readouterr().out


def test_scenarios_need_no_config_or_network(monkeypatch, recording_light):
    monkeypatch.setattr(cli.weather, "fetch", None)  # would fail if called
    assert (
        cli.main(["weather", "--scenario", "snow", "--flag", "is", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    )
    snow = cli.SCENARIOS["snow"]
    frames = cli.weather.frames(snow, flag="is")
    expected = cli.curtain.frames_upload(frames, speed=cli.weather.SPEED)
    assert recording_light.sent == [p for p, _ in expected]


def test_the_flag_can_go_behind_the_clouds(monkeypatch, capsys):
    monkeypatch.setattr(cli.render, "preview", lambda grid: "x")
    args = ["weather", "--scenario", "partly-cloudy", "--flag", "at", "--flag-behind", "-p"]
    assert cli.main(args) == 0


def test_cycle_fetches_fresh_weather_before_every_upload(
    monkeypatch, capsys, recording_light, scene_config
):
    events = []

    def fetch(latitude, longitude):
        events.append(("fetch", latitude, longitude))
        return fake_weather(latitude, longitude)

    class CountingLight(recording_light):
        async def __aenter__(self):
            events.append(("upload",))
            return self

    monkeypatch.setattr(cli.weather, "fetch", fetch)
    monkeypatch.setattr(cli, "Light", CountingLight)
    monkeypatch.setattr(cli.cycle, "run", functools.partial(cli.cycle.run, rounds=1))
    assert cli.main(["cycle", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    home, rome = (52.0, 4.0), (41.9, 12.5)
    assert events == [
        ("fetch", *home),
        ("upload",),
        ("fetch", *rome),
        ("upload",),
    ]
    out = capsys.readouterr().out
    assert "Showing home, rome, 150 s each" in out
    assert "rome: 8° (feels 3°)" in out


def test_cycle_checks_every_place_before_starting(capsys, scene_config):
    assert cli.main(["cycle", "--places", "home,oslo", "-a", "AA:BB:CC:DD:EE:FF"]) == 2
    assert "[weather.places.oslo]" in capsys.readouterr().err


def test_missing_scene_config_is_reported(capsys):
    assert cli.main(["tram", "--preview"]) == 2
    assert "[tram]" in capsys.readouterr().err


def test_fetch_errors_are_reported(monkeypatch, capsys, scene_config):
    def broken(stop):
        raise cli.FetchError("could not reach v0.ovapi.nl")

    monkeypatch.setattr(cli.tram, "fetch", broken)
    assert cli.main(["tram", "--preview"]) == 1
    assert "Could not fetch data" in capsys.readouterr().err


def test_count_animation_takes_a_frame_number(recording_light):
    assert cli.main(["animation", "count", "-n", "5", "--yes", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    expected = [packet for packet, _ in cli.curtain.frames_upload(cli.patterns.count(5))]
    assert recording_light.sent == expected


def test_frames_only_works_with_count(capsys):
    with pytest.raises(SystemExit):
        cli.main(["animation", "heartbeat", "-n", "5", "-a", "AA:BB:CC:DD:EE:FF"])
    assert "--frames only works" in capsys.readouterr().err


def test_holiday_preview_needs_no_light(capsys):
    assert cli.main(["holiday", "rave", "--preview"]) == 0
    assert capsys.readouterr().out.count("┘") == cli.holiday.FRAMES


def test_holiday_uses_the_scene_speed(recording_light):
    assert cli.main(["holiday", "dance", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    scene = cli.holiday.SCENES["dance"]
    steps = cli.curtain.frames_upload(cli.holiday.frames(scene), speed=scene.speed)
    assert recording_light.sent == [p for p, _ in steps]


def test_ambient_preview_needs_no_light(capsys):
    assert cli.main(["ambient", "matrix", "--preview"]) == 0
    assert capsys.readouterr().out.count("┘") == cli.ambient.FRAMES


def test_ambient_uses_the_scene_speed(recording_light):
    assert cli.main(["ambient", "fire", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    scene = cli.ambient.SCENES["fire"]
    frames = cli.ambient.frames("fire")
    steps = cli.curtain.frames_upload(frames, scene.brightness, scene.speed)
    assert recording_light.sent == [p for p, _ in steps]


def test_ambient_brightness_can_be_overridden(recording_light):
    assert cli.main(["ambient", "matrix", "-b", "80", "-s", "50", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    steps = cli.curtain.frames_upload(cli.ambient.frames("matrix"), 80, 50)
    assert recording_light.sent == [p for p, _ in steps]


def test_advent_preview_needs_no_light(capsys):
    assert cli.main(["advent", "--date", "2026-12-24", "--preview"]) == 0
    assert capsys.readouterr().out.count("┘") == cli.advent.FRAMES


def test_advent_calendar_is_played_with_the_keys(monkeypatch):
    played = []

    async def play_game(args, name, info):
        played.append(info.make(None))

    monkeypatch.setattr(cli, "play_game", play_game)
    assert cli.main(["advent", "calendar", "--date", "2026-12-24", "--preview"]) == 0
    assert played[0].day == 24 and played[0].opening == 0


def test_live_weather_preview_streams_a_scenario(monkeypatch):
    shown = []

    async def preview_stream(frames, fps):
        shown.extend(next(frames) for _ in range(5))

    monkeypatch.setattr(cli, "preview_stream", preview_stream)
    assert cli.main(["weather", "--live", "--scenario", "snow", "--preview"]) == 0
    assert len(shown) == 5


def test_advent_uses_the_scene_speed_and_date(recording_light):
    assert cli.main(["advent", "-d", "2026-12-06", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    frames = cli.advent.wreath(cli.date(2026, 12, 6))
    steps = cli.curtain.frames_upload(frames, speed=cli.advent.WREATH_SPEED)
    assert recording_light.sent == [p for p, _ in steps]


def test_stream_lists_items_without_a_light(capsys):
    assert cli.main(["stream"]) == 0
    assert "ambient/fire" in capsys.readouterr().out


def test_show_lists_loops_without_a_light(capsys):
    assert cli.main(["show"]) == 0
    assert "quantum/kerr" in capsys.readouterr().out


def test_show_uploads_any_loop_at_its_own_speed(recording_light):
    item = cli.catalog.ITEMS["physics/vortex"]
    assert cli.main(["show", "physics/vortex", "-a", "AA:BB:CC:DD:EE:FF"]) == 0
    steps = cli.curtain.frames_upload(item.frames(), item.brightness, item.speed)
    assert recording_light.sent == [p for p, _ in steps]


def test_show_unknown_item_is_an_error(capsys):
    with pytest.raises(SystemExit):
        cli.main(["show", "nope/nothing", "-a", "AA:BB:CC:DD:EE:FF"])
    assert "no item" in capsys.readouterr().err


def test_stream_unknown_item_is_an_error(capsys):
    with pytest.raises(SystemExit):
        cli.main(["stream", "nope/nothing", "-a", "AA:BB:CC:DD:EE:FF"])
    assert "no item" in capsys.readouterr().err


def test_stream_plays_for_the_given_time(recording_light):
    argv = ["stream", "test/heartbeat", "--fps", "4", "--seconds", "2", "-a", "AA:BB:CC:DD:EE:FF"]
    assert cli.main(argv) == 0
    begin = [packet for packet, _ in cli.curtain.live_begin()]
    end = [packet for packet, _ in cli.curtain.live_end()]
    assert recording_light.sent[:4] == begin
    assert recording_light.sent[-2:] == end


def test_stream_lists_live_scenes(capsys):
    assert cli.main(["stream"]) == 0
    assert "live/pond" in capsys.readouterr().out


def test_stream_plays_a_live_scene(recording_light):
    argv = ["stream", "live/life", "--seconds", "1", "-a", "AA:BB:CC:DD:EE:FF"]
    assert cli.main(argv) == 0
    assert len(recording_light.sent) > 4 + 2


def test_stream_preview_needs_no_light(monkeypatch, capsys):
    async def no_sleep(_seconds):
        pass

    monkeypatch.setattr(cli.asyncio, "sleep", no_sleep)
    assert cli.main(["stream", "live/pond", "--preview", "--seconds", "0.3"]) == 0
    assert capsys.readouterr().out.count("┘") == 3  # 0.3 s at the pond's 10 fps


def test_play_without_a_name_lists_the_games(capsys):
    assert cli.main(["play"]) == 0
    out = capsys.readouterr().out
    assert all(name in out for name in games.GAMES)


def test_play_needs_a_known_game(capsys):
    with pytest.raises(SystemExit):
        cli.main(["play", "chess", "--preview"])
    assert "invalid choice" in capsys.readouterr().err


def test_game_frames_play_the_typed_keys_and_report_each_end():
    typed = iter([["up"], [], []])
    ended = []
    info = engine.GameInfo(lambda rng: _Ending(), fps=1, about="", controls="")
    frames = cli.game_frames(
        info, lambda: next(typed), random.Random(1), itertools.count().__next__, ended.append
    )
    next(frames)
    assert len(ended) == 1 and ended[0].over
    next(frames)
    assert len(ended) == 1  # once a round


class _Ending:
    """A game that ends on its first tick."""

    score = 3
    over = False

    def step(self, keys):
        assert keys.pressed == ("up",)
        self.over = True

    def draw(self):
        return [[(0, 0, 0)] * 20 for _ in range(20)]
