"""The games and their engine, played by tests with made-up button presses."""

import random

import pytest

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games import GAMES, blocks, bricks, keyboard, leap, pong, snake
from fairyctl.games.engine import (
    BUTTONS,
    DOWN,
    LEFT,
    NOTHING,
    RIGHT,
    UP,
    A,
    B,
    Controller,
    GameInfo,
    Input,
    Play,
    score_card,
)
from fairyctl.render import OFF, WHITE


def press(*buttons: str) -> Input:
    return Input(buttons, frozenset(buttons))


def hold(*buttons: str) -> Input:
    return Input((), frozenset(buttons))


# Engine -------------------------------------------------------------------------------


def test_controller_keeps_presses_in_order_until_read():
    controller = Controller()
    controller.press(UP)
    controller.press(LEFT)
    controller.release(UP)
    assert controller.read() == Input((UP, LEFT), frozenset({LEFT}))
    assert controller.read() == Input((), frozenset({LEFT}))


def test_input_refuses_unknown_buttons():
    with pytest.raises(ValueError, match="start"):
        Input(("start",))


class Ending:
    """A game that ends on its first tick."""

    def __init__(self, score: int) -> None:
        self.score = score
        self.over = False

    def step(self, keys: Input) -> None:
        self.over = True

    def draw(self) -> list:
        return [[WHITE] * 20 for _ in range(20)]


ENDING = GameInfo(lambda rng: Ending(7), fps=2, about="", controls="")


def test_play_shows_the_end_then_the_score_then_starts_again():
    play = Play(ENDING, random.Random(1), best=5)
    assert play.tick(NOTHING) == Ending(7).draw()  # the round ends
    assert play.over and play.best == 7
    for _ in range(ENDING.fps):
        assert play.tick(press(A)) == Ending(7).draw()  # it stays a moment, even if pressed
    assert play.tick(NOTHING) == score_card(7, 7)
    assert play.tick(NOTHING) == score_card(7, 7)  # until a button is pressed
    play.tick(press(A))
    assert not play.over


def test_play_keeps_a_better_best():
    play = Play(ENDING, random.Random(1), best=10)
    play.tick(NOTHING)
    assert play.best == 10


def test_score_card_fits_big_scores():
    for score in (0, 42, 9999, 123456):
        grid = score_card(score, 99999)
        assert len(grid) == 20 and all(len(row) == 20 for row in grid)


@pytest.mark.parametrize("name", list(GAMES))
def test_every_game_runs_and_keeps_the_stream_light(name):
    """A thousand ticks of random buttons: valid pictures, and few pixels change."""
    rng = random.Random(7)
    play = Play(GAMES[name], random.Random(3))
    previous = None
    changes = []
    for _ in range(1000):
        pressed = tuple(b for b in BUTTONS if rng.random() < 0.05)
        held = frozenset(b for b in BUTTONS if rng.random() < 0.3)
        grid = play.tick(Input(pressed, held))
        pixels = curtain.pixel_bytes(grid)
        if previous is not None and not play.over:
            changes.append(len(curtain.changed_pixels(previous, pixels)))
        previous = pixels
    assert sum(changes) / len(changes) < 8
    assert sorted(changes)[len(changes) * 99 // 100] <= curtain.PIXELS_PER_PACKET


# Snake ----------------------------------------------------------------------------------


def run_snake(game: snake.Snake, keys: Input = NOTHING) -> None:
    """One whole move."""
    game.step(keys)
    while game.clock:
        game.step(NOTHING)


def test_snake_moves_turns_and_never_reverses():
    game = snake.Snake(random.Random(1))
    head = game.body[0]
    run_snake(game)
    assert game.body[0] == (head[0] + 1, head[1])
    run_snake(game, press(LEFT))  # straight back: ignored
    assert game.heading == snake.STEPS[RIGHT]
    run_snake(game, press(UP))
    assert game.heading == snake.STEPS[UP]


def test_snake_eats_and_grows():
    game = snake.Snake(random.Random(1))
    x, y = game.body[0]
    game.apple = (x + 1, y)
    run_snake(game)
    assert game.score == 1
    length = len(game.body)
    run_snake(game)
    assert len(game.body) == length + 1


def test_snake_wraps_round_the_edges():
    game = snake.Snake(random.Random(1))
    game.body = snake.deque([(19, 5), (18, 5), (17, 5)])
    run_snake(game)
    assert game.body[0] == (0, 5)


def test_snake_dies_biting_itself():
    game = snake.Snake(random.Random(1))
    game.body = snake.deque([(5, 5), (4, 5), (4, 6), (5, 6), (6, 6), (6, 5)])
    game.heading = snake.STEPS[UP]
    run_snake(game, press(DOWN))  # can't reverse, so it goes on up
    assert not game.over
    game.body = snake.deque([(5, 5), (5, 4), (4, 4), (4, 5), (4, 6), (5, 6), (6, 6)])
    game.heading = snake.STEPS[RIGHT]
    run_snake(game, press(DOWN))
    assert game.over


# Blocks ---------------------------------------------------------------------------------


def test_turning_a_shape_four_times_brings_it_back():
    for rows, _ in blocks.SHAPES.values():
        turned = rows
        for _ in range(4):
            turned = blocks.turned(turned)
        assert turned == rows
        assert len(blocks.cells(blocks.turned(rows))) == 4


def test_blocks_slide_and_stop_at_the_walls():
    game = blocks.Blocks(random.Random(1))
    for _ in range(12):
        game.step(press(LEFT))
    assert game.x == 0
    for _ in range(12):
        game.step(press(RIGHT))
    assert game.x + len(game.rows[0]) == blocks.WIDTH


def test_a_full_row_flashes_and_clears():
    game = blocks.Blocks(random.Random(1))
    bottom = blocks.HEIGHT - 1
    game.board[bottom] = [(255, 0, 0)] * (blocks.WIDTH - 1) + [None]
    game.rows, game.colour = ["#", "#", "#", "#"], (0, 0, 255)  # an upright I
    game.x, game.y = blocks.WIDTH - 1, 0
    game.step(press(B))  # drop
    assert game.flashing == [bottom]
    assert game.draw()[bottom][0] in (WHITE, (255, 0, 0))
    for _ in range(blocks.FLASH_TICKS):
        game.step(NOTHING)
    assert game.score == 1
    assert game.board[bottom][: blocks.WIDTH - 1] == [None] * (blocks.WIDTH - 1)
    assert game.board[bottom][-1] == (0, 0, 255)  # the rest of the I fell a row


def test_holding_down_drops_faster():
    slow, fast = blocks.Blocks(random.Random(1)), blocks.Blocks(random.Random(1))
    for _ in range(6):
        slow.step(NOTHING)
        fast.step(hold(DOWN))
    assert fast.y > slow.y


def test_blocks_end_when_the_well_is_full():
    game = blocks.Blocks(random.Random(1))
    for y in range(blocks.HEIGHT):
        game.board[y] = [None] + [(255, 0, 0)] * (blocks.WIDTH - 1)  # no full rows
    game.step(press(B))
    assert game.over


def test_shapes_come_in_bags_of_all_seven():
    game = blocks.Blocks(random.Random(1))
    game.bag = []
    assert sorted(game._draw_from_bag() for _ in range(7)) == sorted(blocks.SHAPES)


# Leap -------------------------------------------------------------------------------------


def test_the_hero_stands_on_the_ground_and_runs():
    game = leap.Leap(random.Random(1))
    y = game.y
    for _ in range(10):
        game.step(hold(RIGHT))
    assert game.y == y and game.on_ground
    assert game.x == pytest.approx(leap.START + 10 * leap.WALK)
    assert game.score == 3


def test_a_held_jump_goes_higher_than_a_tap():
    def peak(keys_after: Input) -> float:
        game = leap.Leap(random.Random(1))
        game.step(press(A))
        top = game.y
        for _ in range(20):
            game.step(keys_after)
            top = min(top, game.y)
        return top

    assert peak(hold(A)) < peak(NOTHING) - 2


def test_falling_into_a_gap_ends_the_run():
    game = leap.Leap(random.Random(1))
    game.columns[4:8] = [" " * leap.SIZE] * 4
    for _ in range(40):
        game.step(hold(RIGHT))
        if game.over:
            break
    assert game.over


def test_landing_on_a_crawler_squashes_it_and_walking_into_one_ends_the_run():
    game = leap.Leap(random.Random(1))
    crawler = leap.Crawler(game.x, game.ground - 2)
    game.crawlers = [crawler]
    game.y = crawler.y - leap.HERO_H - 0.5
    game.vy = 0.5
    game.step(NOTHING)
    assert not crawler.alive and not game.over
    assert game.score == leap.STOMP_POINTS

    game = leap.Leap(random.Random(1))
    game.crawlers = [leap.Crawler(game.x + 1.5, game.ground - 2)]
    game.step(NOTHING)
    assert game.over


def test_coins_score():
    game = leap.Leap(random.Random(1))
    game.coins = {(leap.START, game.ground - 2)}
    game.step(NOTHING)
    assert game.score == leap.COIN_POINTS and not game.coins


def test_the_land_goes_on_and_the_camera_follows():
    game = leap.Leap(random.Random(2))
    assert game.tile(500, leap.SIZE - 1) in (leap.EMPTY, leap.DIRT, leap.STONE)
    assert len(game.columns) > 500
    game.x = 100.0
    game.step(NOTHING)
    assert game.camera == 100 - leap.CAMERA_LEAD


def test_the_hero_cant_walk_back_off_the_screen():
    game = leap.Leap(random.Random(1))
    for _ in range(30):
        game.step(hold(LEFT))
    assert game.x >= game.camera


# Bricks ------------------------------------------------------------------------------------


def test_the_ball_waits_on_the_paddle_until_launched():
    game = bricks.Bricks(random.Random(1))
    game.step(hold(LEFT))
    assert game.waiting and game.x == game.paddle + bricks.PADDLE_W / 2
    game.step(press(A))
    assert not game.waiting and game.vy < 0


def test_breaking_a_brick_scores_and_bounces():
    game = bricks.Bricks(random.Random(1))
    game.waiting = False
    bottom_row = bricks.BRICK_TOP + len(bricks.BRICK_COLOURS) - 1
    game.x, game.y, game.vx, game.vy = 5.5, bottom_row + 1.1, 0.0, -0.35
    game.step(NOTHING)
    assert game.score == 1 and game.vy > 0
    assert (2, bottom_row) not in game.bricks


def test_the_paddle_edge_sends_the_ball_sideways():
    game = bricks.Bricks(random.Random(1))
    game.waiting = False
    game.x, game.y, game.vx, game.vy = game.paddle + 0.2, bricks.PADDLE_Y - 0.2, 0.0, 0.35
    game.step(NOTHING)
    assert game.vy < 0 and game.vx < -0.2


def test_missing_the_ball_costs_one_and_the_last_ends_the_game():
    game = bricks.Bricks(random.Random(1))
    game.paddle = 0
    for balls_left in range(bricks.BALLS - 1, -1, -1):
        game.waiting = False
        game.x, game.y, game.vx, game.vy = 15.5, 19.8, 0.0, 0.35
        game.step(NOTHING)
        assert game.balls == balls_left
    assert game.over


# Pong ---------------------------------------------------------------------------------------


def test_the_player_paddle_moves_and_stays_on_the_field():
    game = pong.Pong(random.Random(1))
    for _ in range(50):
        game.step(hold(UP))
    assert game.player == pong.TOP
    for _ in range(50):
        game.step(hold(DOWN))
    assert game.player == pong.SIZE - pong.PADDLE_H


def test_the_paddle_returns_the_ball_and_a_miss_scores():
    game = pong.Pong(random.Random(1))
    game.wait = 0
    game.player = 8.0
    game.x, game.y, game.vx, game.vy = 0.8, 10.0, -0.4, 0.0
    game.step(NOTHING)
    assert game.vx > 0 and game.lost == 0
    game.player = 1.0
    game.x, game.y, game.vx, game.vy = 0.3, 15.0, -0.4, 0.0
    game.step(NOTHING)
    assert game.lost == 1 and game.wait == pong.SERVE_WAIT


def test_pong_ends_at_seven():
    game = pong.Pong(random.Random(1))
    game.score = pong.WINNING - 1
    game.wait, game.computer = 0, 1.0
    game.x, game.y, game.vx, game.vy = 19.8, 15.0, 0.4, 0.0
    game.step(NOTHING)
    assert game.over and game.score == pong.WINNING


# The terminal keyboard -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "windows", "expected"),
    [
        ("\x1b[A\x1b[D x", False, [UP, LEFT, A, B]),
        ("\x1bOC", False, [RIGHT]),
        ("\xe0H\x00Pwasd", True, [UP, DOWN, UP, LEFT, DOWN, RIGHT]),
        ("\x1b[5~", False, []),  # page up: not a button
    ],
)
def test_terminal_keys_become_buttons(text, windows, expected):
    assert keyboard.buttons(text, windows) == expected


def test_q_quits():
    with pytest.raises(keyboard.Quit):
        keyboard.buttons("dq")


def test_repeats_count_as_held_until_they_stop():
    keys = keyboard.HeldKeys()
    assert keys.read([RIGHT], now=0.0) == Input((RIGHT,), frozenset({RIGHT}))
    assert keys.read([], now=0.3) == hold(RIGHT)  # before repeats start
    assert keys.read([RIGHT, RIGHT], now=0.5).pressed == (RIGHT,)  # repeats begin, once
    assert keys.read([RIGHT], now=0.53) == hold(RIGHT)  # then steady repeats aren't presses
    assert keys.read([], now=1.2) == NOTHING  # let go
    assert keys.read([A], now=1.3).pressed == (A,)
    assert keys.read([A], now=1.6).pressed == (A,)  # tapped again


def test_pictures_are_full_curtain_grids():
    for name, info in GAMES.items():
        grid = info.make(random.Random(1)).draw()
        assert len(grid) == 20 and all(len(row) == 20 for row in grid), name
        assert any(rgb != OFF for row in grid for rgb in row), name
