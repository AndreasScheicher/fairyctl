"""earthview: the Earth on the flat map or a turning globe."""

import pytest

from fairyctl.scenes import daynight, earthview
from fairyctl.scenes.knobs import Settings


def test_the_flat_view_is_the_day_and_night_map():
    view = earthview.flat()
    assert len(view.spots) == 20 * daynight.MAP_ROWS
    assert view.pixel(51.5, 0) == daynight.pixel_of((51.5, 0))


@pytest.mark.parametrize(
    ("turn", "seen", "hidden"), [(0, (0, 10), (0, 180)), (180, (0, 180), (0, 0))]
)
def test_the_globe_shows_the_side_facing_us(turn, seen, hidden):
    view = earthview.Globe(turn, 0, earthview.LARGE)
    assert view.pixel(*seen) is not None and view.pixel(*hidden) is None
    assert view.pixel(0, turn) == (10, 10)  # the longitude we face is in the middle


def test_north_is_up_east_is_right_and_tilt_shows_the_pole():
    view = earthview.Globe(0, 0, earthview.LARGE)
    (nx, ny), (ex, ey) = view.pixel(45, 0), view.pixel(0, 45)
    assert ny < 10 and nx == 10 and ex > 10 and ey == 10
    assert earthview.Globe(0, 60, earthview.LARGE).pixel(89, 180) is not None  # over the pole


def test_a_point_in_orbit_shows_beside_the_earth_but_not_behind_it():
    view = earthview.Globe(0, 0, earthview.SMALL)
    assert view.above((0.0, 1.05, 0.0)) is not None  # off the eastern rim
    assert view.above((-1.05, 0.0, 0.0)) is None  # straight behind


def test_spots_know_their_surface():
    view = earthview.Globe(20, 0, earthview.LARGE)
    kinds = {s.kind for s in view.spots}
    assert {".", "1", "8"} <= kinds  # Africa: sea, the Sahara and the rainforest


def test_turning_spins_on_auto_and_holds_where_turned():
    turning = earthview.Turning(10.0)
    settings = Settings()
    turning.view(settings)
    turning.view(settings)
    assert settings.used["turn"] == pytest.approx(10 - earthview.SPIN)
    settings.chosen["turn"] = 90.0
    turning.view(settings)
    turning.view(settings)
    assert settings.used["turn"] == 90.0
    assert turning.view(Settings(flat=1)).flat


def test_the_globe_turns_east_so_places_move_right():
    turning = earthview.Turning(0.0, earthview.LARGE)
    before = turning.view(Settings()).pixel(0, 0)
    for _ in range(10):
        after = turning.view(Settings()).pixel(0, 0)
    assert after[0] > before[0]


def test_sample_is_between_the_pixel_centres():
    field = tuple(float(i % 20) for i in range(20 * daynight.MAP_ROWS))
    lat, lon = daynight.PIXELS[3][4][1]
    assert earthview.sample(field, lat, lon) == pytest.approx(4)
    assert earthview.sample(field, lat, lon + 9) == pytest.approx(4.5)
