import pytest

from fairyctl.render import WHITE
from fairyctl.scenes import holiday

TRUNK = holiday.COLOURS["t"]
SKY = holiday.COLOURS["."]


@pytest.mark.parametrize("name", list(holiday.SCENES))
def test_every_scene_is_eight_full_frames(name):
    frames = holiday.frames(holiday.SCENES[name])
    assert len(frames) == holiday.FRAMES
    for grid in frames:
        assert len(grid) == holiday.SIZE
        assert all(len(row) == holiday.SIZE for row in grid)


def test_art_is_twenty_by_twenty_with_known_colours():
    for art in (holiday.TREE, holiday.SNOWMAN):
        assert len(art.rows) == holiday.SIZE
        for row in art.rows:
            assert len(row) == holiday.SIZE
            assert set(row) <= set(holiday.COLOURS)


def test_lone_white_pixels_are_flakes_but_snow_on_branches_is_not():
    flakes = holiday.flakes(holiday.TREE)
    assert (1, 0) in flakes
    assert (8, 5) not in flakes  # white, but next to the tree
    assert all(y < holiday.TREE.ground for _, y in flakes)


def test_the_sprite_has_the_tree_but_not_the_sky_or_flakes():
    sprite = {(x, y) for x, y, _ in holiday.sprite(holiday.TREE)}
    assert (10, 17) in sprite  # trunk
    assert (10, 0) in sprite  # star
    assert (0, 0) not in sprite  # sky
    assert (1, 0) not in sprite  # flake


def test_snow_falls_one_row_per_frame_and_loops():
    art = holiday.TREE
    first = holiday.falling_snow(art, 0)
    assert {(x, y + 1) for x, y in first if y + 1 < art.ground - 1} <= holiday.falling_snow(art, 1)
    assert holiday.falling_snow(art, holiday.FRAMES) == first


@pytest.mark.parametrize("step", range(holiday.FRAMES))
def test_snowflakes_never_touch(step):
    snow = holiday.falling_snow(holiday.TREE, step)
    for x, y in snow:
        neighbours = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - {(x, y)}
        assert not neighbours & snow


def test_snow_stays_off_the_row_above_the_ground():
    art = holiday.TREE
    for step in range(holiday.FRAMES):
        assert all(y < art.ground - 1 for _, y in holiday.falling_snow(art, step))


@pytest.mark.parametrize("name", list(holiday.SCENES))
def test_nothing_moves_more_than_a_pixel_per_frame(name):
    scene = holiday.SCENES[name]
    for y in range(scene.art.ground):
        shifts = [holiday.shift(scene, y, step) for step in range(holiday.FRAMES)]
        following = shifts[1:] + shifts[:1]  # the last frame runs back into the first
        for (x1, y1), (x2, y2) in zip(shifts, following, strict=True):
            assert abs(x2 - x1) <= 1 and abs(y2 - y1) <= 1, (y, shifts)


def test_the_calm_tree_keeps_its_trunk_and_ground():
    grid = holiday.frame(holiday.SCENES["tree"], 0)
    assert grid[17][9:12] == [TRUNK] * 3
    assert grid[18] == [WHITE] * holiday.SIZE


def test_sway_moves_the_top_but_not_the_trunk():
    scene = holiday.SCENES["sway"]
    still, leaning = holiday.frame(scene, 0), holiday.frame(scene, 2)  # sway peaks at 2
    assert leaning[17][9:12] == [TRUNK] * 3
    assert SKY not in still[2][9:12]  # the lowest row of the star, whatever its colour
    assert SKY not in leaning[2][11:14]
    assert leaning[2][9] == SKY


def test_hop_lifts_the_trunk_off_the_ground():
    grid = holiday.frame(holiday.SCENES["hop"], 3)  # the top of the hop
    assert grid[14][10] == TRUNK
    assert grid[17][10] == SKY


def test_the_rave_recolours_the_ground():
    scene = holiday.SCENES["rave"]
    assert holiday.frame(scene, 1)[19] != holiday.frame(scene, 2)[19]


def test_the_snowman_blinks_in_the_last_frame_only():
    scene = holiday.SCENES["snowman"]
    eyes = [(8, 6), (10, 6)]
    for step in range(holiday.FRAMES):
        lit = [holiday.frame(scene, step)[y][x] == WHITE for x, y in eyes]
        assert lit == [step == holiday.FRAMES - 1] * 2
