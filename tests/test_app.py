import json
import subprocess
import sys
import zipfile

import pytest

from fairyctl import catalog, games, streaming
from fairyctl.app import bridge, server
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import advent, ambient, holiday, live, tides
from fairyctl.scenes.weather_scenarios import SCENARIOS

DAY = "2026-12-06"  # the second Advent Sunday's eve


def test_catalog_lists_every_scene_and_pattern():
    names = {item.name for item in catalog.ITEMS.values()}
    for registry in (ambient.SCENES, holiday.SCENES, advent.SCENES, SCENARIOS):
        assert set(registry) <= names
    assert {"rainbow", "orientation", "heartbeat", "count"} <= names


def test_physics_scenes_get_their_own_group():
    assert catalog.ITEMS["physics/lorenz"].group == "Physics"
    assert catalog.ITEMS["ambient/fire"].group == "Ambient"


def test_upload_is_a_picture_for_one_frame_and_an_animation_for_more():
    picture = catalog.ITEMS["test/rainbow"].frames()
    animation = catalog.ITEMS["test/heartbeat"].frames()
    assert catalog.upload(picture, 100, 100) == curtain.picture_upload(picture[0])
    assert catalog.upload(animation, 80, 30) == curtain.frames_upload(animation, 80, 30)


def test_items_send_every_frame_as_400_shown_colours():
    items = json.loads(bridge.items(DAY))
    assert len(items) == len(catalog.ITEMS)
    for item in items:
        assert 1 <= len(item["frames"]) <= curtain.ANIMATION_SLOTS
        assert all(len(frame) == 400 * 6 for frame in item["frames"])


def test_items_follow_the_given_date():
    wreath = next(i for i in json.loads(bridge.items(DAY)) if i["id"] == "advent/wreath")
    expected = advent.wreath(advent.date.fromisoformat(DAY))
    assert wreath["frames"][0] == bridge._pixels(expected[0])


def test_upload_returns_the_packets_as_hex_with_pauses():
    bridge.items(DAY)
    steps = json.loads(bridge.upload("ambient/fire", 70, 60))
    expected = curtain.frames_upload(ambient.frames("fire"), 70, 60)
    assert steps == [[packet.hex(), pause] for packet, pause in expected]


def test_upload_of_a_picture_uses_the_effect():
    bridge.items(DAY)
    steps = json.loads(bridge.upload("test/rainbow", 100, 50, "blink"))
    mode = curtain.diy_mode(curtain.DIY_ACTION_SHOW, curtain.Effect.BLINK, 100, 50)
    assert steps[-1][0] == mode.hex()


@pytest.mark.parametrize(
    ("args", "packet"),
    [
        (("on",), hf.power(True)),
        (("off",), hf.power(False)),
        (("color", 240, 50, 70), hf.color(240, 500, 700)),
        (("preset", 3, 100, 40), hf.preset(3, 400)),
    ],
)
def test_commands_match_the_driver(args, packet):
    assert json.loads(bridge.command(*args)) == [[packet.hex(), 0.0]]


def test_live_weather_is_drawn_and_can_be_uploaded():
    data = {
        "latitude": 10.0,
        "current": {
            "time": "2026-11-30T12:00",
            "temperature_2m": 4.2,
            "apparent_temperature": 1.0,
            "wind_speed_10m": 3.0,
            "cloud_cover": 40,
            "weather_code": 2,
            "is_day": 1,
        },
        "hourly": {"precipitation_probability": [0, 10, 20], "temperature_2m": [4, 5, 6]},
    }
    item = json.loads(bridge.live_weather(json.dumps(data), "nl"))
    assert item["id"] == bridge.LIVE_WEATHER
    assert len(item["frames"]) == 8
    assert json.loads(bridge.upload(bridge.LIVE_WEATHER, 100, 75))


def test_live_scenes_are_listed_with_what_they_show():
    scenes = json.loads(bridge.live_scenes())
    assert [s["id"] for s in scenes] == [f"live/{name}" for name in live.SCENES]
    assert all(s["about"] and s["fps"] > 0 for s in scenes)


def test_live_previews_draw_frame_after_frame():
    bridge.live_open("card", "pendulum", 3)
    frames = [bridge.live_next("card") for _ in range(5)]
    assert all(len(f) == 400 * 6 for f in frames)
    assert len(set(frames)) > 1
    bridge.live_close("card")
    assert "card" not in bridge._live


def test_clock_scenes_use_the_browsers_offset():
    bridge.live_open("a", "daynight", 0, "[52.4, 4.9]", utc_offset=0)
    bridge.live_open("b", "daynight", 0, "[52.4, 4.9]", utc_offset=180)
    assert bridge.live_next("a") != bridge.live_next("b")  # the clock differs by 3 h


def test_tide_scene_draws_the_levels_the_page_fetched():
    url = bridge.tide_request(1.5, 2.5)
    assert url.startswith(tides.TIDE_URL) and "cell_selection=sea" in url
    start = 1_800_000_000
    data = {"hourly": {"time": [start + 3600 * h for h in range(24)],
                       "sea_level_height_msl": [h % 12 / 10 for h in range(24)]}}  # fmt: skip
    bridge.tide_update(json.dumps(data))
    bridge.live_open("tide", "tides", 0, "[1.5, 2.5]")
    assert bridge._tide["levels"] is not None
    assert len(bridge.live_next("tide")) == 400 * 6
    bridge.live_close("tide")


def test_stream_sends_the_live_session_and_only_changes():
    begin = json.loads(bridge.stream_begin(80, now=0))
    assert [bytes.fromhex(h) for h, _ in begin] == [p for p, _ in curtain.live_begin(80)]
    bridge.live_open("detail", "lorenz", 1)
    first = json.loads(bridge.stream_frame("detail", now=0.5, step=0))
    assert len(first["pixels"]) == 400 * 6
    assert len(first["packets"]) == 6  # the whole picture at first
    later = json.loads(bridge.stream_frame("detail", now=60, step=1))
    assert len(later["packets"]) <= 2  # then a few pixels, and a probe
    bridge.stream_notified((streaming.INFO_REPLY + bytes(6)).hex(), now=60.1)
    end = json.loads(bridge.stream_end(80))
    assert [bytes.fromhex(h) for h, _ in end] == [p for p, _ in curtain.live_end(80)]


def test_describe_reads_an_ack():
    assert bridge.describe("aa0200ac").startswith("ack")


def test_bridge_imports_without_bleak():
    # In the browser there is no bleak, so nothing the page imports may need it.
    code = "import sys; sys.modules['bleak'] = None; import fairyctl.app.bridge"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_build_writes_the_page_and_the_package(tmp_path):
    server.build(tmp_path)
    assert (tmp_path / "index.html").is_file()
    assert (tmp_path / "app.js").is_file()
    with zipfile.ZipFile(tmp_path / server.ZIP_NAME) as archive:
        names = archive.namelist()
    assert "fairyctl/app/bridge.py" in names
    assert "fairyctl/scenes/ambient.py" in names
    assert not any("__pycache__" in name for name in names)


def test_game_list_has_every_game_with_its_controls():
    listed = json.loads(bridge.game_list())
    assert [g["name"] for g in listed] == list(games.GAMES)
    assert all(g["fps"] > 0 and g["controls"] and g["about"] for g in listed)


def test_a_game_plays_in_the_page_and_streams_once_asked():
    assert len(bridge.game_open("snake", 1, best=4)) == 400 * 6
    tick = json.loads(bridge.game_tick('["up"]', '["up"]', now=0))
    assert tick["packets"] == [] and tick["best"] == 4 and not tick["over"]
    bridge.stream_begin(100, now=0)
    tick = json.loads(bridge.game_tick("[]", "[]", now=0.5))
    assert len(tick["packets"]) == 6  # the whole picture first, then only changes
    bridge.stream_end(100)


def test_game_tick_refuses_unknown_buttons():
    bridge.game_open("pong", 1)
    with pytest.raises(ValueError, match="start"):
        bridge.game_tick('["start"]', "[]", now=0)


def test_stream_draws_nothing_while_a_stepped_scene_waits_or_the_light_is_busy():
    bridge.stream_begin(100, now=0)
    bridge.live_open("detail", "life", 1)  # steps: no picture between them
    first = json.loads(bridge.stream_frame("detail", now=0, step=0))
    assert "pixels" in first
    busy = json.loads(bridge.stream_frame("detail", now=0.01, step=1))  # six packets out
    assert busy == {"packets": []}
    waiting = json.loads(bridge.stream_frame("detail", now=60, step=0.5))  # step 0 still
    assert waiting == {"packets": []}
    assert "pixels" in json.loads(bridge.stream_frame("detail", now=61, step=1))
    bridge.stream_end(100)
