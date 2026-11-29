import pytest

from fairyctl import flags


@pytest.mark.parametrize("code", sorted(flags.FLAGS))
def test_flags_are_5_by_3_in_known_colours(code):
    rows = flags.flag(code)
    assert len(rows) == flags.HEIGHT
    assert all(len(row) == flags.WIDTH for row in rows)
    assert set("".join(rows)) <= set(flags.PALETTE)


def test_codes_ignore_case():
    assert flags.flag("AT") == flags.flag("at")


def test_unknown_codes_list_the_known_ones():
    with pytest.raises(ValueError, match="at, br"):
        flags.flag("xx")
