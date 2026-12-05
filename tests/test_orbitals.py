"""orbitals: hydrogen's orbitals from measurements."""

import random

import pytest

from fairyctl.render import OFF, WHITE
from fairyctl.scenes import orbitals as o


def test_laguerre_and_legendre_match_known_polynomials():
    assert o.laguerre(1, 1, 2.0) == pytest.approx(2 - 2.0)  # L_1^1(x) = 2 - x
    assert o.laguerre(2, 1, 1.0) == pytest.approx((1 - 6 + 6) / 2)  # (x^2 - 6x + 6) / 2
    assert o.legendre(2, 0, 0.5) == pytest.approx((3 * 0.25 - 1) / 2)
    assert o.legendre(2, 1, 0.5) == pytest.approx(3 * 0.5 * (1 - 0.25) ** 0.5)


def test_nodes_are_where_the_theory_puts_them():
    assert o.psi(2, 0, 0, 2.0, 0.0) == pytest.approx(0, abs=1e-12)  # 2s: the sphere r = 2
    assert o.psi(2, 1, 0, 3.0, 0.0) == pytest.approx(0, abs=1e-12)  # 2p_z: the xy plane
    assert o.psi(3, 2, 1, 0.0, 3.0) == pytest.approx(0, abs=1e-12)  # 3d_xz: the z axis
    assert o.psi(2, 1, 0, 0.0, 2.0) == pytest.approx(-o.psi(2, 1, 0, 0.0, -2.0))


def test_the_1s_density_peaks_in_the_middle():
    density = o.density(1, 0, 0)
    peak = density.index(max(density))
    assert max(density) == 1
    assert abs(peak % o.SIZE - o.CENTRE) <= 0.5 and abs(peak // o.SIZE - o.CENTRE) <= 0.5


def test_the_2p_cloud_is_dark_in_its_nodal_plane():
    density = o.density(2, 1, 0)

    def rows(top, bottom):
        return sum(density[top * o.SIZE : bottom * o.SIZE])

    assert rows(10, 12) < rows(5, 7) / 5  # the nucleus is between rows 10 and 11


def test_each_frame_measures_a_few_times():
    first = next(o.orbitals(random.Random(1)))
    found = sum(p == WHITE for row in first for p in row)
    assert 1 <= found <= o.MEASUREMENTS
    assert sum(p not in (OFF, o.LABEL) for row in first for p in row) == found


def test_the_orbitals_name_is_in_the_corner():
    assert [o.name(orbital) for orbital in o.ORBITALS[:3]] == ["1s", "2s", "2p"]
    grid = o._cloud([1] * (o.SIZE * o.SIZE), [], (3, 2, 0))
    corner = {p for row in grid[:5] for p in row[:7]}
    assert corner == {o.LABEL, o.OFF}
