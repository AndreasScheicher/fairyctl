"""live: endless scenes for streaming."""

import itertools
import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import ambient, live

RANDOM = [name for name, scene in live.SCENES.items() if not scene.clock]
SMOOTH = [name for name in RANDOM if "smooth" in live.SCENES[name].frames.__qualname__]


def take(name, count, seed=1):
    return list(itertools.islice(live.frames(name, seed), count))


@pytest.mark.parametrize("name", RANDOM)
def test_scenes_draw_valid_frames_that_keep_changing(name):
    frames = take(name, 120)
    for grid in frames:
        curtain.pixel_bytes(grid)  # raises unless 20x20 of valid colours
    assert len({str(grid) for grid in frames}) > 20


@pytest.mark.parametrize("name", [name for name in RANDOM if name not in SMOOTH])
def test_scenes_repeat_for_the_same_seed(name):
    assert take(name, 10, seed=7) == take(name, 10, seed=7)
    assert take(name, 10, seed=7) != take(name, 10, seed=8)


def test_smooth_loops_pass_through_the_loop_frames_and_close():

    frames = list(itertools.islice(live.smooth(ambient.spiral, 32)(random.Random()), 33))
    assert frames[4] == ambient.spiral(1)  # 32 per loop: every 4th is a frame of the 8
    assert frames[32] == frames[0]
    assert frames[1] not in (frames[0], frames[4])


def test_every_scene_says_what_it_shows():
    for scene in live.SCENES.values():
        assert scene.group in {"Earth", "Physics", "Quantum", "Ambient"}
        assert 10 < len(scene.about) <= 60


def test_life_wraps_round_the_edges():
    blinker = {(19, 5), (0, 5), (1, 5)}  # across the left and right edges
    assert live._wrapped_generation(blinker) == {(0, 4), (0, 5), (0, 6)}


def test_life_newborn_cells_are_white_then_age():
    assert live._life_colour(0) == WHITE
    assert live._life_colour(1) != live._life_colour(10) != WHITE


def test_life_never_goes_dark_for_long():
    lit = [sum(p != OFF for row in g for p in row) for g in take("life", 400)]
    dark_runs = [len(list(run)) for dark, run in itertools.groupby(lit, lambda n: n == 0) if dark]
    assert max(dark_runs, default=0) <= live.LIFE_STALE + 1


def test_pond_drop_keeps_the_level():
    n = 40
    height = [[0.0] * n for _ in range(n)]
    live._drop(height, 20, 20)
    assert abs(sum(map(sum, height))) < 0.1
    assert min(map(min, height)) < -4  # but it does make a dip


def test_pond_still_water_stays_still():
    flat = [[0.5] * 6 for _ in range(6)]
    after = live._wave_step(flat, flat, [[0.01] * 6 for _ in range(6)])
    assert [h for row in after for h in row] == pytest.approx([0.5] * 36)


def test_lorenz_head_is_white():
    assert all(any(WHITE in row for row in grid) for grid in take("lorenz", 30))


@pytest.mark.parametrize(
    ("lat", "lon", "kind"),
    [
        (23, 10, "d"),  # the Sahara
        (0, -150, "."),  # the Pacific
        (72, -40, "i"),  # Greenland's ice sheet
        (-80, 0, "i"),  # Antarctica
        (-10, -55, "#"),  # the Amazon
        (50, 10, "#"),  # Germany
        (-28, 128, "d"),  # the Great Victoria Desert
    ],
)
def test_earth_map_knows_famous_places(lat, lon, kind):
    assert live._surface(lat, lon) == kind


def test_earth_map_is_a_full_grid():
    from fairyctl.scenes import earth_map

    assert len(earth_map.MAP) == 180 // earth_map.STEP
    assert {len(row) for row in earth_map.MAP} == {360 // earth_map.STEP}
    assert set("".join(earth_map.MAP)) == set(".#di")


def test_earth_has_north_up_and_east_on_the_right():
    samples = live._earth_samples()
    top, right = samples[1 * live.SIZE + 10], samples[10 * live.SIZE + 18]
    assert all(lat > 60 for lat, _ in top)
    assert all(lon > 45 for _, lon in right)
    # The ground turns east, so the longitude facing us falls and land moves right.
    assert live.EARTH_TURN > 0


def test_earth_corners_are_space():
    grid = take("earth", 1)[0]
    assert grid[0][0] in (OFF, WHITE)  # black, or a star


def test_pond_rings_run_out_of_the_picture():
    # After one drop and nothing more, the absorbing border leaves the water still.
    n = live.SIZE * live.POND_CELLS + 2 * live.POND_BORDER
    damping = [
        [live._pond_damping(x, n) + live._pond_damping(y, n) for x in range(n)] for y in range(n)
    ]
    now = [[0.0] * n for _ in range(n)]
    before = [row[:] for row in now]
    live._drop(now, n / 2, n / 2)
    for _ in range(400):
        now, before = live._wave_step(now, before, damping), now
    assert max(abs(h) for row in now for h in row) < 0.05


def test_lorenz_view_holds_still():
    # The same path seen twice from a fixed angle draws the same pixels.
    first, second = take("lorenz", 50, seed=3), take("lorenz", 50, seed=3)
    assert first == second


def test_earth_has_space_all_round_and_an_icy_arctic():
    grid = take("earth", 1)[0]
    edges = grid[0] + grid[-1] + [row[0] for row in grid] + [row[-1] for row in grid]
    assert set(edges) <= {OFF, WHITE}  # space or stars: the globe isn't cut off
    assert live._surface(85, 0) == "i"


def test_aurora_has_substorms_with_pink_edges():
    frames = take("aurora", 1000)
    assert any(live.AURORA_PINK in row for grid in frames for row in grid)
    calm = sum(not any(live.AURORA_PINK in row for row in grid) for grid in frames)
    assert calm > len(frames) / 2  # mostly calm green


def test_aquarium_water_is_blue():
    for grid in take("aquarium", 50):
        assert sum(p == live.WATER for row in grid for p in row) > 200


def test_aquarium_fish_stay_in_view():
    rng = random.Random(5)
    rows, palette = live.FISH["clownfish"]
    fish = live._Fish(rows, palette, x=10, y=5, speed=0.45, target_y=5)
    for _ in range(3000):
        live._swim(fish, rng)
        assert -1 <= fish.x <= live.SIZE - len(rows[0]) + 1
        assert 0 <= fish.y <= live.SIZE - 4


def test_earth_equator_runs_across_the_middle():
    samples = live._earth_samples()
    above, below = samples[9 * live.SIZE + 10], samples[10 * live.SIZE + 10]
    assert all(lat > -1 for lat, _ in above) and all(lat < 1 for lat, _ in below)


def test_earth_stars_flash_briefly_in_different_places():
    frames = take("earth", 300)
    spots = [
        [
            (x, y)
            for y, row in enumerate(g)
            for x, p in enumerate(row)
            if p == WHITE and (x in (0, 19) or y in (0, 19) or x + y < 4)
        ]
        for g in frames
    ]
    places = {spot for frame in spots for spot in frame}
    assert len(places) > 10
    # No star stays lit for long.
    for spot in places:
        lit = [spot in frame for frame in spots]
        longest = max(len(list(run)) for on, run in itertools.groupby(lit) if on)
        assert longest <= live.STAR_FRAMES[1]
