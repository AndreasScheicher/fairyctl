from datetime import date

import pytest

from fairyctl.render import WHITE
from fairyctl.scenes import advent


@pytest.mark.parametrize(
    ("year", "first"),
    [(2022, 27), (2023, 3), (2024, 1), (2025, 30), (2026, 29)],
)
def test_first_advent_is_four_sundays_before_christmas(year, first):
    day = advent.first_advent(year)
    assert day.isoweekday() == 7
    assert day == date(year, 11 if first > 20 else 12, first)


@pytest.mark.parametrize(
    ("today", "lit"),
    [
        (date(2026, 11, 28), 0),  # the Saturday before
        (date(2026, 11, 29), 1),
        (date(2026, 12, 5), 1),
        (date(2026, 12, 6), 2),
        (date(2026, 12, 13), 3),
        (date(2026, 12, 20), 4),
        (date(2026, 12, 31), 4),
        (date(2027, 1, 6), 0),
    ],
)
def test_one_more_candle_each_sunday(today, lit):
    assert advent.candles_lit(today) == lit


@pytest.mark.parametrize(
    ("today", "opened"),
    [
        (date(2026, 11, 30), 0),
        (date(2026, 12, 1), 1),
        (date(2026, 12, 24), 24),
        (date(2026, 12, 27), 24),
        (date(2027, 1, 2), 0),
    ],
)
def test_one_door_a_day_in_december(today, opened):
    assert advent.doors_open(today) == opened


@pytest.mark.parametrize("name", list(advent.SCENES))
@pytest.mark.parametrize("today", [date(2026, 11, 1), date(2026, 12, 9), date(2026, 12, 24)])
def test_scenes_are_eight_full_frames(name, today):
    draw, _ = advent.SCENES[name]
    frames = draw(today)
    assert len(frames) == advent.FRAMES
    for grid in frames:
        assert len(grid) == 20
        assert all(len(row) == 20 for row in grid)


def flame_pixels(grid):
    return sum(rgb in (WHITE, advent.GOLD, advent.ORANGE) for row in grid[:10] for rgb in row)


def test_no_flames_before_advent_and_more_with_each_candle():
    counts = [
        sum(flame_pixels(advent.wreath_frame(lit, step)) for step in range(advent.FRAMES))
        for lit in range(advent.CANDLES + 1)
    ]
    stars_only = counts[0]
    assert stars_only > 0  # the stars twinkle even before Advent
    assert counts == sorted(counts) and len(set(counts)) == len(counts)


@pytest.mark.parametrize("step", range(advent.FRAMES))
def test_flames_move_at_most_a_pixel_per_frame(step):
    for start in range(advent.FRAMES):
        tip, height = advent.FLICKER[(start + step) % advent.FRAMES]
        next_tip, next_height = advent.FLICKER[(start + step + 1) % advent.FRAMES]
        assert abs(tip - next_tip) <= 1 and abs(height - next_height) <= 1


def test_surprises_fit_the_doorway():
    for surprise in advent.SURPRISES:
        assert len(surprise) == advent.DOOR_HEIGHT - 2
        assert all(len(row) == advent.DOOR_WIDTH - 3 for row in surprise)
        assert set("".join(surprise)) <= set(advent.PALETTE) | {".", "T"}


def doorway(grid):
    top, left = advent.DOOR_TOP + 1, advent.DOOR_LEFT + 2
    return [row[left : advent.DOOR_LEFT + advent.DOOR_WIDTH - 1] for row in grid[top:-6]]


def test_the_door_opens_on_today_and_stays_shut_before_december():
    door = {advent.RED, advent.GOLD}  # the panel and its knob
    closed = advent.calendar_frame(0, advent.FRAMES - 1)
    assert {rgb for row in doorway(closed) for rgb in row} == door
    opened = advent.calendar_frame(5, advent.FRAMES - 1)  # a white snowflake
    assert {rgb for row in doorway(opened) for rgb in row} - door


def test_progress_lights_count_the_open_doors():
    grid = advent.calendar_frame(14, 1)  # odd frame: today's light is off-blink (red)
    lights = [grid[y][advent.PROGRESS_LEFT + x] for y in advent.PROGRESS_ROWS for x in range(12)]
    assert lights == [advent.GOLD] * 13 + [advent.RED] * 11
