import random
from datetime import datetime, timedelta

import pytest

from fairyctl import icons, menu
from fairyctl.menu import LEFT, OK, RIGHT, Card, Menu
from fairyctl.render import OFF, WHITE, hue
from fairyctl.scenes import live, tram, weather

GROUPS = {"a1": "A", "a2": "A", "b1": "B"}
RED, GREEN = hue(0), hue(120)


def fake_opener(opened=None):
    """Scenes that light the pixel (step mod 20, 0) of a colour per scene."""

    def open_scene(name):
        if opened is not None:
            opened.append(name)
        colour = hue(len(name) * 40 + int(name[-1]) * 90)

        def at(step):
            grid = [[OFF] * 20 for _ in range(20)]
            grid[0][int(step) % 20] = colour
            return grid

        return at, 10.0

    return open_scene


def make(playing=None, **kw):
    return Menu(menu.strip(GROUPS, kw.pop("favourites", ())), fake_opener(), 0.0, playing, **kw)


def test_strip_puts_each_category_card_before_its_scenes():
    assert menu.strip(GROUPS, ["b1"]) == (
        Card(icons.FAVOURITES),
        Card(icons.FAVOURITES, "b1"),
        Card("A"),
        Card("A", "a1"),
        Card("A", "a2"),
        Card("B"),
        Card("B", "b1"),
    )


def test_starts_playing_the_first_scene_unless_told():
    assert make().label() == "A: a1"
    assert make("b1").label() == "B: b1"


def test_left_and_right_switch_scenes_skipping_categories_and_wrapping():
    m = make()
    m.press(RIGHT, 1)
    assert m.label() == "A: a2"
    m.press(RIGHT, 2)
    assert m.label() == "B: b1"
    m.press(RIGHT, 3)
    assert m.label() == "A: a1"
    m.press(LEFT, 4)
    assert m.label() == "B: b1"
    assert not m.browsing


def test_ok_opens_the_menu_at_the_playing_scene_and_plays_the_selected_one():
    m = make()
    m.press(OK, 1)
    assert m.browsing and m.label() == "A: a1"
    m.press(RIGHT, 2)
    m.press(RIGHT, 3)  # past a2 to B's card
    assert m.label() == "B"
    m.press(OK, 4)  # a category steps into its first scene...
    assert m.label() == "B"
    m.at(4 + menu.DOUBLE + 0.1)  # ...once no second click can make it a double
    assert m.browsing and m.label() == "B: b1"
    m.press(OK, 6)
    m.at(7)
    assert not m.browsing and m.label() == "B: b1"


def test_another_button_makes_a_waiting_click_act_at_once():
    m = make()
    m.press(OK, 1)
    m.press(RIGHT, 2)  # to a2
    m.press(OK, 3)
    m.press(LEFT, 3.2)  # the OK plays a2 first, then LEFT switches back
    assert not m.browsing and m.label() == "A: a1"


def test_double_click_goes_up_to_the_categories_and_out():
    m = make()
    m.press(OK, 1)
    m.press(OK, 1.3)  # from a playing scene: open, then straight up
    assert m.level == menu.CATEGORIES and m.label() == "Categories: A"
    m.press(RIGHT, 3)
    assert m.label() == "Categories: B"
    m.press(OK, 4)
    m.at(5)
    assert m.level == menu.SCENES and m.label() == "B: b1"
    m.press(OK, 6)
    m.press(OK, 6.2)
    assert m.level == menu.CATEGORIES
    m.press(OK, 8)
    m.press(OK, 8.2)
    assert not m.browsing


def test_settings_switch_the_corners():
    m = make()
    m.press(OK, 1)
    m.press(OK, 1.3)
    m.press(LEFT, 3)  # the categories start with the settings
    assert m.label() == "Categories: Settings"
    m.press(OK, 4)
    m.at(5)
    assert m.level == menu.SETTINGS and m.label() == "Settings: weather off"
    m.press(OK, 6)
    m.at(7)
    assert m.corners.show[icons.WEATHER] and m.label() == "Settings: weather on"
    m.press(RIGHT, 8)
    m.press(OK, 9)
    m.at(10)
    assert m.corners.show[icons.TRAM]
    m.press(OK, 11)
    m.press(OK, 11.2)
    assert m.level == menu.CATEGORIES and m.label() == "Categories: Settings"


def test_a_setting_is_framed_green_when_on_and_red_when_off():
    m = make()
    m.press(OK, 1)
    m.press(OK, 1.3)
    m.press(LEFT, 3)
    m.press(OK, 4)
    assert m.at(6)[6][4] == menu.OFF_COLOUR
    m.press(OK, 7)
    assert m.at(9)[6][4] == menu.ON_COLOUR


def test_previous_and_next_sweep_in_from_opposite_sides():
    def halfway(button):
        m = make()
        m.at(0)
        m.press(button, 1)
        return m.at(1 + menu.WIPE / 2)

    after_right, after_left = halfway(RIGHT), halfway(LEFT)
    assert after_right != after_left


def test_the_menu_closes_on_its_own_and_keeps_what_played():
    m = make()
    m.press(OK, 1)
    m.press(RIGHT, 2)
    m.at(2 + menu.BROWSE_TIMEOUT - 1)
    assert m.browsing
    m.at(2 + menu.BROWSE_TIMEOUT + 1)
    assert not m.browsing and m.label() == "A: a1"


def test_jump_opens_the_menu_at_a_category():
    m = make()
    m.jump("B", 1)
    assert m.browsing and m.label() == "B"
    with pytest.raises(ValueError):
        m.jump("nope", 2)


def test_unknown_button_and_empty_strip_are_refused():
    with pytest.raises(ValueError):
        make().press("up", 1)
    with pytest.raises(ValueError):
        Menu([Card("A")], fake_opener(), 0.0)


def test_every_picture_is_20_by_20_whatever_is_pressed():
    rng = random.Random(3)
    m = make(favourites=["a2"])
    now = 0.0
    for _ in range(300):
        now += rng.choice([0.05, 0.1, 0.3, 2.0])
        if rng.random() < 0.3:
            m.press(rng.choice(menu.BUTTONS), now)
        grid = m.at(now)
        assert len(grid) == 20 and all(len(row) == 20 for row in grid)


def test_a_settled_menu_shows_the_frame_icon_and_bar():
    m = make()
    m.press(OK, 1)
    grid = m.at(5)
    colour = icons.COLOURS.get("A", WHITE)
    assert grid[6][4] == colour and grid[17][15] == colour  # the frame round 10x10
    assert grid[8][2] == colour  # the frame of the next card, peeking in
    assert WHITE in grid[menu.BAR_ROW]


def test_playing_shows_the_scene_itself():
    m = make()
    m.at(0.0)  # a scene starts when it's first shown
    assert m.at(1.0)[0][10] != OFF  # step 10 at 10 steps a second


def test_scenes_scrolled_past_stop_running():
    opened = []
    m = Menu(menu.strip(GROUPS), fake_opener(opened), 0.0)
    m.at(0.5)
    m.press(OK, 1)
    for i in range(4):
        m.press(RIGHT, 2 + i)
        m.at(2.5 + i)
    assert len(m._running) <= 2


def test_shrink_keeps_small_details():
    grid = [[OFF] * 20 for _ in range(20)]
    grid[3][7] = RED
    small = menu.shrink(grid, 10)
    assert len(small) == 10 and small[1][3] == RED
    assert sum(c != OFF for row in menu.shrink(grid, 6) for c in row) <= 1


def test_shrink_takes_the_commonest_colour():
    grid = [[GREEN] * 20 for _ in range(20)]
    grid[0][0] = RED
    assert menu.shrink(grid, 10)[0][0] == GREEN


CATEGORIES = [*dict.fromkeys(s.group for s in live.SCENES.values()), icons.FAVOURITES]


@pytest.mark.parametrize("group", CATEGORIES)
def test_every_category_has_icons_and_a_colour(group):
    big, small = icons.BIG[group], icons.SMALL[group]
    assert len(big) == 10 and all(len(row) == 10 for row in big)
    assert len(small) == 5 and all(len(row) == 6 for row in small)
    assert set("".join(big + small)) <= set(icons.PALETTE) | {"."}
    assert group in icons.COLOURS


def made_up_weather(code=0, cloud=0, day=True, temperature=12.4):
    return weather.Weather(temperature, temperature, 2, cloud, code, day)


@pytest.mark.parametrize(
    ("code", "cloud", "day", "glyph"),
    [
        (0, 0, True, "sun"),
        (0, 0, False, "moon"),
        (3, 90, True, "cloud"),
        (61, 90, True, "rain"),
        (73, 90, True, "snow"),
        (95, 90, True, "thunder"),
        (45, 10, True, "cloud"),
    ],
)
def test_sky_glyph(code, cloud, day, glyph):
    assert menu.sky(made_up_weather(code, cloud, day)) == glyph


def test_corners_draw_weather_and_tram_over_the_scene():
    clock = datetime(2026, 1, 1, 8, 0)
    departure = tram.Departure("7", "Somewhere", clock + timedelta(minutes=3))
    corners = menu.Corners(weather=lambda: made_up_weather(), tram=lambda: (departure, clock))
    assert corners.draw([[GREEN] * 20 for _ in range(20)]) == [[GREEN] * 20 for _ in range(20)]
    corners.show = {icons.WEATHER: True, icons.TRAM: True}
    grid = corners.draw([[GREEN] * 20 for _ in range(20)])
    assert grid[0][0] == OFF  # the black behind the glyph
    assert grid[2][1] == menu.WEATHER_GLYPHS["sun"][1]
    assert tram.line_colour("7") in grid[0][16:]
    assert grid[10][10] == GREEN


def test_corners_without_data_leave_the_scene_alone():
    corners = menu.Corners(weather=lambda: None, tram=lambda: (None, datetime(2026, 1, 1)))
    grid = [[GREEN] * 20 for _ in range(20)]
    assert corners.draw(grid) == grid
