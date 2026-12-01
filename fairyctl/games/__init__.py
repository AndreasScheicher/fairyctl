"""Games to play on the curtain, streamed live: `fairyctl play`, or the web app's
Games section with the keyboard, a touch pad on phones, or a gamepad.

Each game is pure Python (see engine.py), registered here with its pace and how
to play it.
"""

from __future__ import annotations

from datetime import date

from fairyctl.games import blocks, bricks, invaders, leap, pong, snake
from fairyctl.games.engine import GameInfo
from fairyctl.scenes import advent

GAMES: dict[str, GameInfo] = {
    "snake": GameInfo(
        snake.Snake,
        snake.FPS,
        "Eat the apples and grow, but don't bite yourself",
        "Arrows steer. The edges wrap round.",
        "swipe",
        "Swipe anywhere to turn.",
    ),
    "blocks": GameInfo(
        blocks.Blocks,
        blocks.FPS,
        "Falling shapes: fill a row to clear it",
        "Left and right move, up or A turns, down falls faster, B drops.",
        "drag-x",
        "Drag sideways to move, down to lower. Tap turns, flick down drops.",
    ),
    "leap": GameInfo(
        leap.Leap,
        leap.FPS,
        "Run and jump through an endless land made up as you go",
        "Left and right run, up or A jumps (hold for higher). Land on crawlers.",
        "pad",
        "Left and right run, A jumps: hold it for higher.",
    ),
    "invaders": GameInfo(
        invaders.Invaders,
        invaders.FPS,
        "Shoot the marching aliens before they land",
        "Left and right move, up, A or B fires. Hide behind the shields.",
        "drag-x",
        "Drag sideways to move; it fires while your finger is down.",
    ),
    "bricks": GameInfo(
        bricks.Bricks,
        bricks.FPS,
        "Bounce the ball to break the wall of bricks",
        "Left and right move the paddle, up or A launches the ball.",
        "drag-x",
        "Drag sideways to move the paddle, tap to launch the ball.",
    ),
    "pong": GameInfo(
        pong.Pong,
        pong.FPS,
        "Pong against the computer, first to 7",
        "Up and down move your paddle, the green one on the left.",
        "drag-y",
        "Drag up and down to move your paddle.",
    ),
    "advent": GameInfo(
        lambda _: advent.Calendar(date.today()),
        advent.CALENDAR_FPS,
        "Today's door of the Advent calendar: what is behind it?",
        "A (space) opens the door.",
    ),
}
