"""engines: engines in cross-section, drawn at any moment of their cycle."""

import math

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import WHITE, hue
from fairyctl.scenes import engines

DRAWINGS = [
    engines.otto,
    engines.diesel,
    engines.two_stroke,
    engines.wankel,
    engines.inline_four,
    engines.radial,
    engines.jet,
    engines.stirling,
    engines.steam,
    engines.rocket,
    engines.boxer,
    engines.v_twin,
]


@pytest.mark.parametrize("draw", DRAWINGS)
def test_engines_loop_seamlessly(draw):
    for t in (0, 1.3, 4, 7.9):
        curtain.pixel_bytes(draw(t))  # raises unless 20x20 of valid colours
    assert draw(0) == draw(engines.LOOP)
    assert draw(0) != draw(engines.LOOP / 4)


def test_piston_travel_runs_the_stroke_and_dwells_at_the_bottom():
    assert engines.piston_travel(0, 3, 7) == pytest.approx(0)
    assert engines.piston_travel(180, 3, 7) == pytest.approx(6)
    # The rod's swing: a quarter turn takes the piston more than halfway down.
    assert engines.piston_travel(90, 3, 7) > 3
    assert engines.piston_travel(90, 3, 7) == pytest.approx(engines.piston_travel(270, 3, 7))


def test_squeezing_heats_the_charge_and_diesels_squeeze_hotter():
    otto, diesel = engines.OTTO, engines.DIESEL
    assert otto.fresh(180, 1) == pytest.approx(engines.INTAKE_K)
    assert otto.fresh(359, 0) > 2 * engines.INTAKE_K  # by squeezing alone
    assert diesel.fresh(359, 0) > otto.fresh(359, 0) + 150


def test_burnt_gas_cools_as_it_expands_then_blows_down():
    otto = engines.OTTO
    assert otto.burnt(360, 0) == pytest.approx(otto.peak)
    assert otto.burnt(450, 0.5) < otto.burnt(400, 0.2)
    assert otto.burnt(720, 0) == pytest.approx(engines.EXHAUST_K)
    assert otto.burning(300) is None
    assert otto.burning(otto.ignition + otto.burn / 2) == pytest.approx(0.5)


def test_heat_runs_from_blue_to_yellow():
    assert engines.heat_colour(300) == hue(230)
    assert engines.heat_colour(5000) == hue(55)


def test_the_spark_lights_the_top_of_the_cylinder():
    spark = engines.OTTO.ignition / 720 * engines.LOOP
    under_plug = engines.otto(spark)[engines.HEAD_ROW + 1][9]
    assert under_plug == WHITE
    assert engines.otto(0)[engines.HEAD_ROW + 1][9] == engines.heat_colour(engines.INTAKE_K)


def test_two_stroke_opens_the_exhaust_before_the_transfer_port():
    exhaust = engines._opening_angle(engines.EXHAUST_PORT[0])
    transfer = engines._opening_angle(engines.TRANSFER_PORT[0])
    assert 60 < exhaust < transfer < 120


@pytest.mark.parametrize("turn", [0, 17, 45, 90, 200, 333])
def test_wankel_rotor_tips_stay_on_the_housing(turn):
    for tip in engines.rotor_tips(turn):
        nearest = min(
            math.dist(tip, engines.housing_point(math.tau * i / 3600)) for i in range(3600)
        )
        assert nearest < 0.01


def _firing_order(cycles_at, step, count):
    """The cylinders (numbered from 1) in the order they reach firing top dead centre."""
    fired = []
    for i in range(count):
        cycles = cycles_at(i * step)
        fired += [n for n, c in enumerate(cycles, start=1) if abs(c - 360) < 1e-6]
    return fired


def test_inline_four_fires_1_3_4_2():
    # Starting when the first cylinder fires, half a turn of the crank at a time.
    assert _firing_order(lambda d: engines.inline_cycles(d + 360), 180, 4) == [1, 3, 4, 2]


def test_radial_fires_every_other_cylinder_evenly():
    step = 720 / engines.RADIAL_CYLINDERS
    assert _firing_order(engines.radial_cycles, step, 7) == [1, 3, 5, 7, 2, 4, 6]


def test_steam_is_let_in_then_expands_then_exhausts():
    assert engines._steam_end(10) == engines.LIVE_STEAM
    assert engines._steam_end(engines.CUT_OFF + 20) not in (
        engines.LIVE_STEAM,
        engines.EXHAUST_STEAM,
    )
    assert engines._steam_end(250) == engines.EXHAUST_STEAM


def test_rocket_gas_speeds_up_past_the_throat_and_cools():
    throat = engines.NOZZLE[2][0]
    assert engines._along(engines.NOZZLE_SPEED, throat + 0.5) == pytest.approx(1.0)  # Mach 1
    assert engines._along(engines.NOZZLE_SPEED, 15) > 1.5
    assert engines._along(engines.NOZZLE_HEAT, 15) < engines._along(engines.NOZZLE_HEAT, 5)


def _gaps(engine):
    """The crank degrees between one bang and the next, over a cycle."""
    bangs = sorted(ago for ago, _ in engines._bangs(engine, 0) if ago < 720)
    return [round(b - a, 6) for a, b in zip(bangs, bangs[1:] + [bangs[0] + 720], strict=True)]


def test_boxer_fires_evenly_and_its_pistons_mirror_each_other():
    assert sorted(_gaps(engines.BOXER)) == [360, 360]
    for degrees in (0, 77, 200):
        left, right = engines.twin_cycles(engines.BOXER, degrees)
        assert (right - left) % 720 == pytest.approx(360)  # the same stroke, a turn apart


def test_v_twin_fires_unevenly():
    assert sorted(_gaps(engines.V_TWIN)) == [315, 405]
