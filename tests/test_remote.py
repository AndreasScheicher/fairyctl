import pytest

from fairyctl import menu, remote
from fairyctl.protocol import Mode, Status


def ours(brightness=70, timer=0, on=True):
    return Status(on=on, mode=Mode.SCENE, timer=timer, scene=remote.OURS, brightness=brightness)


def test_brightness_down_and_up_are_left_and_right():
    reader = remote.Reader(70)
    assert reader.press(ours(55)) == menu.LEFT
    assert reader.press(ours(70)) == menu.RIGHT


def test_an_unchanged_status_is_ok():
    reader = remote.Reader(70)
    assert reader.press(ours(70)) == menu.OK


def test_a_new_stream_brightness_is_the_new_reference():
    reader = remote.Reader(70)
    reader.press(ours(85))
    reader.brightness = remote.HOME_BRIGHTNESS
    assert reader.press(ours(85)) == menu.RIGHT


def test_power_off_and_on():
    reader = remote.Reader()
    assert reader.press(ours(on=False)) == remote.OFF
    assert reader.press(ours()) == remote.ON
    assert reader.press(ours()) == menu.OK


def test_timer_buttons_are_told_apart_from_ok():
    reader = remote.Reader()
    reader.press(ours())
    assert reader.press(ours(timer=14)) == remote.TIMER
    assert reader.press(ours(timer=14)) == menu.OK


@pytest.mark.parametrize(("scene", "category"), [(1, "Christmas"), (200, "Earth"), (64, "Life")])
def test_shortcuts_by_scene(scene, category):
    status = Status(on=True, mode=Mode.SCENE, timer=0, scene=scene, brightness=70)
    assert remote.Reader().press(status) == category
    assert not remote.ours(status)


def test_palette_music_and_unknown_scenes():
    reader = remote.Reader()
    assert reader.press(Status(True, Mode.COLOUR, 0, hue=0, saturation=0)) == remote.PALETTE
    assert reader.press(Status(True, Mode.MUSIC, 0)) == remote.MUSIC
    assert reader.press(Status(True, Mode.SCENE, 0, scene=99, brightness=70)) is None


def test_every_shortcut_opens_a_real_category():
    from fairyctl import icons
    from fairyctl.scenes import live

    categories = {s.group for s in live.SCENES.values()} | {icons.FAVOURITES}
    assert set(remote.SHORTCUTS.values()) | {remote.PALETTE, remote.MUSIC} <= categories


def test_steer_stops_for_off_restarts_for_on_and_resets_after_brightness():
    groups = {"a": "Earth", "b": "Earth"}
    the_menu = menu.Menu(
        menu.strip(groups), lambda name: (lambda step: [[(0, 0, 0)] * 20] * 20, 1), 0
    )
    reader = remote.Reader(70)
    assert remote.steer(the_menu, reader, ours(70, on=False), 1) == (remote.OFF, remote.STOP)
    assert remote.steer(the_menu, reader, ours(70), 2) == (remote.ON, remote.RESTART)
    assert remote.steer(the_menu, reader, ours(85), 3) == (menu.RIGHT, remote.RESET)
    assert reader.brightness == remote.HOME_BRIGHTNESS  # what the reset sets it back to
    assert remote.steer(the_menu, reader, ours(55), 4) == (menu.LEFT, remote.RESET)
    assert remote.steer(the_menu, reader, ours(70), 5) == (menu.OK, remote.KEEP)
    assert the_menu.browsing  # right, left, then OK opened the menu


def test_the_reset_is_the_begin_packet_at_home_brightness():
    assert bytes.fromhex("aa d0 04 00 46 64 00 28") == remote.RESET_PACKET
