"""live: endless scenes for streaming."""

import itertools
import random

import pytest

from fairyctl import streaming
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import ambient, daynight, live

RANDOM = [name for name, scene in live.SCENES.items() if not (scene.clock or scene.feed)]
CONTINUOUS = [name for name in RANDOM if isinstance(live.SCENES[name].frames, live.Continuous)]
SMOOTH = [name for name in CONTINUOUS if "smooth" in live.SCENES[name].frames.make.__qualname__]


def take(name, count, seed=1, **kw):
    return list(itertools.islice(live.frames(name, seed, **kw), count))


@pytest.mark.parametrize("name", RANDOM)
def test_scenes_draw_valid_frames_that_keep_changing(name):
    frames = take(name, 120)
    for grid in frames:
        curtain.pixel_bytes(grid)  # raises unless 20x20 of valid colours
    assert len({str(grid) for grid in frames}) > 20


# Working through the numbers in order, or real data, with no chance in them.
DETERMINISTIC = {"sieve", "busybeaver", "warming", "nukes"}


@pytest.mark.parametrize("name", [n for n in RANDOM if n not in SMOOTH and n not in DETERMINISTIC])
def test_scenes_repeat_for_the_same_seed(name):
    # Some start the same way every time (an algorithm's first gates), so look a while.
    assert take(name, 150, seed=7) == take(name, 150, seed=7)
    assert take(name, 150, seed=7) != take(name, 150, seed=8)


def test_smooth_loops_pass_through_the_loop_frames_and_close():

    frames = list(itertools.islice(live.smooth(ambient.spiral, 32)(random.Random()), 33))
    assert frames[4] == ambient.spiral(1)  # 32 per loop: every 4th is a frame of the 8
    assert frames[32] == frames[0]
    assert frames[1] not in (frames[0], frames[4])


GROUPS = {
    "Earth", "Space", "Physics", "Quantum", "Maths", "Computing", "Machines", "Life", "Christmas",
    "Ambient",
}  # fmt: skip


def test_every_scene_says_what_it_shows():
    for scene in live.SCENES.values():
        assert scene.group in GROUPS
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


def test_lorenz_tail_shades_smoothly_from_yellow_to_blue():
    grid = take("lorenz", 300)[-1]
    assert len({p for row in grid for p in row} - {OFF, WHITE}) >= 15


@pytest.mark.parametrize(
    ("lat", "lon", "kinds"),
    [
        (23, 10, "012"),  # the Sahara
        (0, -150, "."),  # the Pacific
        (72, -40, "i"),  # Greenland's ice sheet
        (-80, 0, "i"),  # Antarctica
        (-10, -55, "789"),  # the Amazon
        (50, 10, "6789"),  # Germany
        (-28, 128, "012"),  # the Great Victoria Desert
        (67, -100, "t"),  # Canada's Arctic tundra
    ],
)
def test_earth_map_knows_famous_places(lat, lon, kinds):
    assert live._surface(lat, lon) in kinds


def test_earth_map_is_a_full_grid():
    from fairyctl.scenes import earth_map

    assert len(earth_map.MAP) == 180 // earth_map.STEP
    assert {len(row) for row in earth_map.MAP} == {360 // earth_map.STEP}
    assert set("".join(earth_map.MAP)) == set(".it0123456789")


def test_earth_has_north_up_and_east_on_the_right():
    samples = live._earth_samples()
    top, right = samples[1 * live.SIZE + 10], samples[10 * live.SIZE + 18]
    assert all(lat > 55 for lat, _ in top)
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


def test_earth_is_round_with_an_icy_arctic():
    widths = [sum(p != OFF for p in row) for row in take("earth", 1, seed=3)[0]]
    assert widths[0] == widths[-1] <= 8  # the outer rows hold only the top of the disc
    assert widths == widths[::-1] and max(widths) == live.SIZE
    assert live._surface(85, 0) == "i"


def test_aurora_has_substorms_with_pink_edges():
    frames = take("aurora", 3000)
    assert any(live.AURORA_PINK in row for grid in frames for row in grid)
    calm = sum(not any(live.AURORA_PINK in row for row in grid) for grid in frames)
    assert calm > len(frames) / 2  # mostly calm green


def test_aquarium_water_is_blue_and_deepens():
    for grid in take("aquarium", 50):
        assert sum(p == live.water_colour(y) for y, row in enumerate(grid) for p in row) > 200
    top, bottom = (curtain.pixel_byte(*live.water_colour(y)) for y in (0, live.SIZE - 1))
    assert bottom - top >= 15  # at least 30 degrees bluer at the bottom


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
            if p == WHITE and x + y < 4  # the top-left corner: always space
        ]
        for g in frames
    ]
    places = {spot for frame in spots for spot in frame}
    assert len(places) > 2
    # No star stays lit for long.
    for spot in places:
        lit = [spot in frame for frame in spots]
        longest = max(len(list(run)) for on, run in itertools.groupby(lit) if on)
        assert longest <= live.STAR_FRAMES[1]


def test_aurora_moves_calmly():
    frames = [g for g in take("aurora", 2000) if not any(live.AURORA_PINK in r for r in g)]
    pixels = [curtain.pixel_bytes(g) for g in frames]
    changes = [  # the ones that show: a stream holds back the rest
        sum(streaming.distance(a, b) >= streaming.SUBTLE for a, b in zip(f, g, strict=True))
        for f, g in zip(pixels, pixels[1:], strict=False)
    ]
    assert sum(changes) / len(changes) < 3  # a few pixels a frame, no flicker


def test_aurora_shades_from_green_towards_yellow_up_the_rays():
    hues = {curtain.pixel_byte(*p) for g in take("aurora", 300) for row in g for p in row}
    shades = range(live.AURORA_SHADES[1] // 2, live.AURORA_SHADES[0] // 2 + 1)
    assert len(hues & set(shades)) >= 3


def test_night_side_is_lit_by_the_real_sun():
    from datetime import UTC, datetime

    frames = take("nightside", 5, now=lambda: datetime(2026, 12, 21, 12, tzinfo=UTC))
    # It starts over midnight: the side facing us is in night colours and lights...
    middle = {p for row in frames[0][4:16] for p in row[4:16]}
    night = {daynight.night_colour(k) for k in ".it0123456789"}
    assert middle <= night | {daynight.CITY_LIGHTS}
    assert {daynight.NIGHT_SEA, daynight.CITY_LIGHTS} <= middle
    # ...while the South Pole, in December, has the Sun all day.
    assert any(p != OFF for p in frames[0][-1])


def test_city_pixels_face_us_or_hide_round_the_back():
    assert live.city_pixel((0, 0), 0) == (10, 10)
    assert live.city_pixel((0, 180), 0) is None
    x, _ = live.city_pixel((0, 60), 0)
    assert x > 10  # east of the centre is on the right


def test_wreath_follows_the_date():
    from datetime import datetime

    third = take("wreath", 60, now=lambda: datetime(2026, 12, 13, 18))  # third Advent
    before = take("wreath", 60, now=lambda: datetime(2026, 11, 20, 18))
    burning = sum(any(live.advent.ORANGE in row for row in g) for g in third)
    assert burning > 45  # flames, nearly always with an orange tip (a draught can press them)
    assert not any(live.advent.ORANGE in row for g in before for row in g)  # none before


def test_weather_scene_waits_for_the_weather_then_draws_it():
    from fairyctl.scenes.weather_scenarios import SCENARIOS

    assert take("weather", 1) == [live.weather_live.waiting(1)]
    frames = take("weather", 60, weather=lambda: SCENARIOS["downpour"])
    assert len({str(g) for g in frames}) > 20


def test_star_trails_wheel_round_a_still_pole_star():
    frames = take("startrails", 200)
    x, y = map(round, live.POLE)
    assert all(g[y][x] == WHITE for g in frames)
    assert frames[0] != frames[100]
    edge = live.SIZE - live.HILL[0]
    assert all(g[edge][0] == live.HILL_COLOUR and g[-1][0] == OFF for g in frames)  # in front


def counting():
    """Frames that say which step they are: the step's number in the top-left pixel."""
    for n in itertools.count():
        yield [[(n, 0, 0)] + [OFF] * 19] + [[OFF] * 20 for _ in range(19)]


def test_a_stepped_timeline_shows_the_latest_step_and_keeps_it():
    at = live.stepped(counting())
    first = at(0.5)
    assert at(0.9) is first  # no new step yet: the very same picture
    assert at(3.2)[0][0] == (3, 0, 0)  # steps 1 and 2 ran, though never shown


def test_a_stepped_timeline_that_falls_far_behind_slows_down():
    at = live.stepped(counting())
    assert at(100)[0][0] == (live.CATCH_UP, 0, 0)
    assert at(101)[0][0] == (live.CATCH_UP + 1, 0, 0)  # on from there, not racing


@pytest.mark.parametrize("name", ["julia", "mandelbrot", "spiral", "blackhole"])
def test_continuous_scenes_draw_between_steps(name):
    at = live.timeline(name, seed=1)
    assert len({str(at(s)) for s in (100, 100.5, 101)}) == 3


def test_continuous_frames_are_the_timeline_at_whole_steps():
    frames = take("mandelbrot", 3, seed=4)
    at = live.timeline("mandelbrot", seed=4)
    assert frames == [at(0), at(1), at(2)]
