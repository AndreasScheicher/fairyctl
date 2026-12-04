import json
import subprocess
import sys
import zipfile

import pytest

from fairyctl import catalog, games, protocol, streaming
from fairyctl.app import bridge, server
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import advent, ambient, currents, globe, holiday, live, notes, quakes, tides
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


def test_items_are_listed_without_drawing_them():
    items = json.loads(bridge.items())
    assert [item["id"] for item in items] == list(catalog.ITEMS)
    assert all("frames" not in item for item in items)


def test_item_frames_are_400_shown_colours_each():
    for item_id in catalog.ITEMS:
        frames = json.loads(bridge.item_frames(item_id, DAY))
        assert 1 <= len(frames) <= curtain.ANIMATION_SLOTS
        assert all(len(frame) == 400 * 6 for frame in frames)


def test_item_frames_follow_the_given_date():
    wreath = json.loads(bridge.item_frames("advent/wreath", DAY))
    expected = advent.wreath(advent.date.fromisoformat(DAY))
    assert wreath[0] == bridge._pixels(expected[0])


def test_upload_returns_the_packets_as_hex_with_pauses():
    bridge.item_frames("ambient/fire", DAY)
    steps = json.loads(bridge.upload("ambient/fire", 70, 60))
    expected = curtain.frames_upload(ambient.frames("fire"), 70, 60)
    assert steps == [[packet.hex(), pause] for packet, pause in expected]


def test_top_lists_real_scenes_and_loops_once():
    known = server.ids()
    assert all(item_id in known for item_id in bridge.TOP)
    assert len(set(bridge.TOP)) == len(bridge.TOP)
    assert json.loads(bridge.light_settings())["top"] == list(bridge.TOP)


def test_every_live_scene_and_science_loop_has_its_background():
    science = [i for i in catalog.ITEMS if i.split("/")[0] in ("physics", "quantum")]
    for item_id in [*science, *(f"live/{name}" for name in live.SCENES)]:
        assert notes.BACKGROUND.get(item_id), f"{item_id} has no background in notes.py"
    assert set(notes.BACKGROUND) <= set(server.ids())  # none for scenes since removed
    scenes = json.loads(bridge.live_scenes())
    assert all(scene["learn"] == notes.BACKGROUND[scene["id"]] for scene in scenes)


def test_upload_of_a_picture_uses_the_effect():
    bridge.item_frames("test/rainbow", DAY)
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


def test_globe_and_quakes_draw_what_the_page_fetched():
    assert bridge.globe_request().startswith(globe.GLOBE_URL)
    assert bridge.quakes_request() == quakes.QUAKES_URL
    start = 1_800_000_000
    hourly = {"time": [start, start + 3600], "cloud_cover": [100, 100],
              "precipitation": [0, 0], "temperature_2m": [5, 6],
              "wind_speed_10m": [3, 3], "wind_direction_10m": [270, 270],
              "wind_speed_250hPa": [30, 30], "wind_direction_250hPa": [270, 270]}  # fmt: skip
    bridge.globe_update(json.dumps([{"hourly": hourly}] * len(globe.POINTS)))
    feature = {"properties": {"mag": 5.5, "time": start * 1000},
               "geometry": {"coordinates": [140.0, 35.0, 20.0]}}  # fmt: skip
    bridge.quakes_update(json.dumps({"features": [feature]}))
    assert bridge._world["weather"] is not None and len(bridge._quakes["list"]) == 1
    for name in ("globe", "quakes"):
        bridge.live_open(name, name, 0)
        assert len(bridge.live_next(name)) == 400 * 6
        bridge.live_close(name)


def test_toggle_knobs_reach_the_page():
    scene = next(s for s in json.loads(bridge.live_scenes()) if s["id"] == "live/globe")
    assert {k["name"] for k in scene["knobs"] if k["toggle"]} >= {"clouds", "night", "jet"}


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
    assert not (tmp_path / server.LATEST_NAME).exists()  # only with --since


def test_latest_is_what_was_added_in_the_apps_order():
    today = server.date(2026, 12, 2)
    new = server.latest(["a/1", "live/x", "a/2"], ["a/1"], None, today)
    assert new == {"date": "2026-12-02", "ids": ["live/x", "a/2"]}


def test_latest_keeps_the_previous_list_when_nothing_was_added():
    today = server.date(2026, 12, 2)
    previous = {"date": "2026-11-20", "ids": ["live/x", "live/gone"]}
    kept = server.latest(["a/1", "live/x"], ["a/1", "live/x"], previous, today)
    assert kept == {"date": "2026-11-20", "ids": ["live/x"]}
    assert server.latest(["a/1"], ["a/1"], previous, today) is None
    assert server.latest(["a/1"], ["a/1"], None, today) is None


def test_latest_counts_reworked_ids_as_new():
    today = server.date(2026, 12, 4)
    new = server.latest(["a/1", "a/2", "a/3"], ["a/1", "a/2"], None, today, {"a/1"})
    assert new == {"date": "2026-12-04", "ids": ["a/1", "a/3"]}


def test_revised_ids_exist_and_are_dated():
    assert set(server.REVISED) <= set(server.ids())
    assert all(server.date.fromisoformat(day) for day in server.REVISED.values())


def test_known_at_a_git_ref_lists_that_versions_scenes():
    if subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True).returncode:
        pytest.skip("not in a git checkout")
    old, revised = server.known_at("HEAD")
    assert "live/pendulum" in old and "ambient/fire" in old
    assert isinstance(revised, dict)


def test_build_since_a_ref_writes_latest_or_keeps_the_previous(tmp_path):
    if subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True).returncode:
        pytest.skip("not in a git checkout")
    previous = tmp_path / "previous.json"
    previous.write_text(json.dumps({"date": "2026-11-20", "ids": ["live/pendulum"]}))
    site = tmp_path / "site"
    server.build(site, since="no-such-ref", previous=previous)  # can't tell: keep it
    assert json.loads((site / server.LATEST_NAME).read_text())["ids"] == ["live/pendulum"]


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


def test_currents_and_satellites_draw_what_the_page_fetched():
    assert bridge.currents_request().startswith(currents.CURRENTS_URL)
    hourly = {"ocean_current_velocity": [1.0], "ocean_current_direction": [90]}
    bridge.currents_update(json.dumps([{"hourly": hourly}] * len(currents.SEA)))
    groups = dict(json.loads(bridge.satellites_requests()))
    assert "starlink" in groups and "FORMAT=json" in groups["gps-ops"]
    element = {"OBJECT_NAME": "ISS (ZARYA)", "EPOCH": "2026-12-03T00:00:00",
               "MEAN_MOTION": 15.5, "ECCENTRICITY": 0.0005, "INCLINATION": 51.6,
               "RA_OF_ASC_NODE": 0, "ARG_OF_PERICENTER": 0, "MEAN_ANOMALY": 0}  # fmt: skip
    bridge.satellites_update("stations", json.dumps([element]))
    with pytest.raises(ValueError, match="CelesTrak sent no starlink"):
        bridge.satellites_update("starlink", "GP data has not updated since your last download")
    for name in ("currents", "satellites"):
        bridge.live_open(name, name, 0)
        assert len(bridge.live_next(name)) == 400 * 6
        bridge.live_close(name)


def test_menu_runs_through_the_bridge():
    bridge.menu_open(5, now=0.0)
    first = json.loads(bridge.menu_frame(0.0))
    assert len(first["pixels"]) == 400 * 6 and not first["browsing"]
    bridge.menu_press("ok", 1.0)
    bridge.menu_press("right", 1.5)
    shown = json.loads(bridge.menu_frame(2.0))
    assert shown["browsing"] and shown["label"] != first["label"]
    bridge.menu_jump("Christmas", 2.5)
    assert json.loads(bridge.menu_frame(3.0))["label"] == "Christmas"
    bridge.menu_corners(True, True)
    assert json.loads(bridge.menu_frame(3.1))["corners"] == {"weather": True, "tram": True}
    bridge.menu_press("ok", 3.5)  # into Christmas, once it can't be a double click
    bridge.menu_frame(4.5)
    bridge.menu_press("ok", 5.0)  # and play its first scene
    assert not json.loads(bridge.menu_frame(6.0))["browsing"]


def test_menu_streams_and_the_remote_steers_it():
    bridge.menu_open(5, now=0.0)
    begin = json.loads(bridge.menu_stream_begin(0.0))
    assert begin and all(len(step) == 2 for step in begin)
    assert json.loads(bridge.menu_stream_frame(0.1))["packets"]  # the first frame, whole
    assert json.loads(bridge.menu_stream_frame(0.2, send=False))["packets"] == []
    dimmer = protocol.frame(0x01, bytes.fromhex("00 00 00 01 02 c9 00 37"))  # 55 %
    note = json.loads(bridge.menu_notified(dimmer.hex(), 1.0))
    assert note["pressed"] == "left" and note["action"] == "reset"
    assert note["packets"] == ["aad0040046640028"]
    santa = protocol.frame(0x01, bytes.fromhex("00 00 00 01 02 01 00 37"))
    note = json.loads(bridge.menu_notified(santa.hex(), 2.0))
    assert note["pressed"] == "Christmas" and note["action"] == "restart"
    assert json.loads(bridge.menu_frame(2.5))["label"] == "Christmas"
    assert json.loads(bridge.menu_notified("aa0200ac", 3.0)) == {"action": "keep"}
    bridge.stream_end(70)
