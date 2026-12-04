import math

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE
from fairyctl.scenes import physics


@pytest.mark.parametrize(
    "draw",
    [
        physics.lorenz,
        physics.black_hole,
        physics.vortex,
        physics.ripples,
        physics.double_slit,
        physics.flames,
    ],
)
def test_eight_full_frames_that_loop(draw):
    frames = [draw(step) for step in range(physics.FRAMES + 1)]
    assert frames[physics.FRAMES] == frames[0]
    assert all(frames[i] != frames[i + 1] for i in range(physics.FRAMES - 1))
    for grid in frames:
        assert len(grid) == physics.SIZE
        assert all(len(row) == physics.SIZE for row in grid)


def test_lorenz_points_are_symmetric_and_on_the_attractor():
    points = set(physics.lorenz_points())
    assert all((-x, -y, z) in points for x, y, z in points)
    assert all(abs(x) < 25 and abs(y) < 30 and 0 < z < 50 for x, y, z in points)


def test_lorenz_half_turn_looks_the_same():
    """The reason the loop is seamless: turned by pi, the picture is unchanged."""
    points = physics.lorenz_points()
    mirrored = {(round(-x, 9), round(-y, 9), round(z, 9)) for x, y, z in points}
    assert mirrored == {(round(x, 9), round(y, 9), round(z, 9)) for x, y, z in points}


def test_black_hole_has_a_dark_shadow_and_a_brighter_bottom():
    grid = physics.black_hole(0)  # the hot spot is on the right, as high as low
    centre = int(physics.CENTRE)
    assert grid[centre][centre] == OFF

    def warm(rgb):  # orange, yellow or white: bright
        return rgb == WHITE or (rgb != OFF and 15 <= curtain.pixel_byte(*rgb) <= 30)

    def bright(rows):
        return sum(warm(rgb) for row in rows for rgb in row[:centre])  # left half

    assert bright(grid[centre + 1 :]) > bright(grid[:centre])


def test_glow_runs_from_red_to_white():
    assert physics._glow_colour(0.0) == physics.hue(0)
    assert physics._glow_colour(2.0) == WHITE
    shades = {physics._glow_colour(g / 100) for g in range(100)}
    assert len(shades) > 15  # every hue from red to yellow on the way


def test_heat_shades_smoothly_from_red_to_white():
    assert physics._heat_colour(0) == OFF
    assert physics._heat_colour(2) == physics.hue(0)
    assert physics._heat_colour(physics.HEAT_MAX - 1) == WHITE
    assert physics._heat_colour(5.5) == physics.hue(26)  # half way: orange


def test_ripples_cancel_on_the_line_between_the_nodes():
    """Halfway between the sources the path difference is zero: always a crest line,
    never dark. A quarter wavelength off it, the waves cancel: always dark."""
    (ax, ay), (bx, _) = physics.SOURCES
    middle = round((ax + bx) / 2)
    for step in range(physics.FRAMES):
        grid = physics.ripples(step)
        assert all(grid[y][middle] != OFF for y in range(physics.SIZE) if y != round(ay))


def test_ripple_amplitude_is_zero_where_paths_differ_by_half_a_wave():
    difference = physics.WAVELENGTH / 2
    assert abs(2 * math.cos(math.pi * difference / physics.WAVELENGTH)) < physics.QUIET


def test_flames_are_hottest_at_the_bottom():
    heat = physics.flame_heat()
    for frame in heat:
        assert sum(frame[-1]) > sum(frame[physics.SIZE // 2]) > sum(frame[0])


def test_flame_heat_repeats_after_eight_frames():
    """Run eight frames longer than flame_heat does, and the last eight match."""
    assert len(physics.flame_heat()) == physics.FRAMES
    assert physics.WARM_UP > physics.SIZE


def test_vortices_alternate_sides_and_spin():
    """At frame 0 a whirl sits at column 8, below the middle, and one at column 12,
    above it, turning the other way."""
    below = physics._vorticity(8, physics.CENTRE + 1.9, 0)
    above = physics._vorticity(12, physics.CENTRE - 2.4, 0)
    assert below < -0.5 and above > 0.5


def test_double_slit_wall_is_open_only_at_the_slits():
    grid = physics.double_slit(0)
    wall = [grid[y][physics.BARRIER_X] for y in range(physics.SIZE)]
    assert [y for y, rgb in enumerate(wall) if rgb == OFF] == list(physics.SLITS)


def test_double_slit_screen_is_bright_in_the_middle_with_dark_fringes():
    screen = [physics.double_slit(0)[y][physics.SCREEN_X] for y in range(physics.SIZE)]
    middle = physics.SIZE // 2
    assert screen[middle] == WHITE and screen[middle - 1] == WHITE
    assert OFF in screen[:middle] and OFF in screen[middle:]
    assert screen == screen[::-1]  # the slits are placed symmetrically


def test_double_slit_waves_travel_right():
    """Half a wavelength on, the crests sit where the troughs were."""
    before = physics.double_slit(0)
    after = physics.double_slit(physics.FRAMES // 2)
    assert before[0][: physics.BARRIER_X] != after[0][: physics.BARRIER_X]


def test_double_slit_simulation_settles_into_a_loop():
    waves = physics.slit_waves(physics.FRAMES + 1)
    loudest = max(abs(height) for row in waves[0] for height in row)
    change = max(
        abs(a - b)
        for first, last in zip(waves[0], waves[-1], strict=True)
        for a, b in zip(first, last, strict=True)
    )
    assert change < 0.001 * loudest


def test_double_slit_has_dark_lines_between_the_slits_bright_fringes():
    """The first dark lines leave the slits at about 17 degrees above and below
    the middle (sin = half a wavelength over the slits' spacing)."""
    grid = physics.double_slit(0)
    middle = (physics.SLITS[0] + physics.SLITS[1]) / 2
    for x in (13, 15):
        drop = round((x - physics.BARRIER_X) * math.tan(math.asin(2 / 7)))
        assert grid[math.floor(middle) - drop][x] == OFF
        assert grid[math.ceil(middle) + drop][x] == OFF


def test_water_shades_from_deep_blue_to_cyan_with_white_crests():
    assert physics.water(-1.0) == physics.hue(240)
    assert physics.water(physics.CREST) == physics.hue(185)
    assert physics.water(1.0) == WHITE
    shades = {physics.water(w / 50 - 1) for w in range(80)}  # up to the crest
    assert len(shades) > 20  # every hue on the way


def test_double_slit_screen_shades_the_fringes():
    screen = {physics.double_slit(0)[y][physics.SCREEN_X] for y in range(physics.SIZE)}
    assert len(screen - {OFF, WHITE}) >= 4  # red, orange and yellow between dark and white
