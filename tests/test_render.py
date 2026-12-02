import pytest

from fairyctl import render
from fairyctl.render import BIG, SMALL, WHITE, Canvas


def lit(grid):
    return {(x, y) for y, row in enumerate(grid) for x, rgb in enumerate(row) if rgb != render.OFF}


@pytest.mark.parametrize("font", [SMALL, BIG])
def test_glyphs_have_the_font_height_and_one_width(font):
    for char, rows in font.glyphs.items():
        assert len(rows) == font.height, char
        assert len({len(row) for row in rows}) == 1, char


def test_text_width():
    assert SMALL.width("") == 0
    assert SMALL.width("1") == 3
    assert SMALL.width("12") == 7  # 3 + 1 gap + 3
    assert BIG.width("12'") == 11  # 4 + 1 + 4 + 1 + 1


def test_unknown_character_is_an_error():
    with pytest.raises(ValueError, match="no glyph"):
        SMALL.width("x")


def test_text_draws_at_position():
    canvas = Canvas()
    assert canvas.text(1, 2, "1", WHITE) == 3
    assert lit(canvas.grid()) == {(2, 2), (1, 3), (2, 3), (2, 4), (2, 5), (1, 6), (2, 6), (3, 6)}


def test_text_right_ends_at_the_given_column():
    canvas = Canvas()
    left = canvas.text_right(19, 0, "12", WHITE)
    assert left == 13
    assert max(x for x, _ in lit(canvas.grid())) == 19


def test_drawing_outside_the_canvas_is_clipped():
    canvas = Canvas()
    canvas.fill(18, 18, 5, 5, WHITE)
    assert lit(canvas.grid()) == {(18, 18), (19, 18), (18, 19), (19, 19)}


def test_bitmap_palette_and_transparency():
    canvas = Canvas()
    canvas.fill(0, 0, 2, 1, render.RED)
    canvas.bitmap(0, 0, [".b"], {"b": render.BLUE})
    grid = canvas.grid()
    assert grid[0][0] == render.RED  # '.' leaves the pixel alone
    assert grid[0][1] == render.BLUE


def test_as_shown_matches_the_curtain():
    assert render.as_shown((0, 0, 0)) == render.OFF
    assert render.as_shown((250, 250, 250)) == WHITE
    assert render.as_shown((255, 0, 0)) == (255, 0, 0)


def test_preview_has_one_line_per_row_plus_a_border():
    canvas = Canvas()
    canvas.set(0, 0, render.RED)
    lines = render.preview(canvas.grid()).splitlines()
    assert len(lines) == 21
    assert lines[0].startswith("\x1b[38;2;255;0;0m██")
    assert lines[1] == " " * 40 + "│"


def test_between_steps_evenly_from_one_hue_to_another():
    assert render.between(240, 180, 0, 4) == render.hue(240)
    assert render.between(240, 180, 1, 4) == render.hue(180)
    assert render.between(240, 180, 0.5, 4) == render.hue(200)  # 1.5 rounds to step 2 of 0-3
    assert render.between(240, 180, 0.3, 4) == render.hue(220)
    assert render.between(240, 180, -3, 4) == render.hue(240)  # clamped
    assert render.between(240, 180, 9, 4) == render.hue(180)
