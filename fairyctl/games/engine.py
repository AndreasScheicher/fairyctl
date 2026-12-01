"""The game engine: games are pure Python, so the command line and the web app run
the same code, and tests can play them without a light or a keyboard.

A game advances one tick at a time at its own fixed pace (GameInfo.fps). Each tick
it gets the buttons pressed since the last tick and those held down right now, and
draws a 20x20 picture. Streaming sends only the pixels that change, so a game
should keep most of the picture still between ticks: a black background, solid
colours, and no scrolling texture.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import BIG, SMALL, WHITE, YELLOW, Canvas

UP, DOWN, LEFT, RIGHT, A, B = "up", "down", "left", "right", "a", "b"
BUTTONS = (UP, DOWN, LEFT, RIGHT, A, B)
SIZE = curtain.CURTAIN_COLUMNS


@dataclass(frozen=True)
class Input:
    """The buttons for one tick: pressed since the last tick (in order, even if let
    go again in between), and held down right now."""

    pressed: tuple[str, ...] = ()
    held: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        unknown = (set(self.pressed) | self.held) - set(BUTTONS)
        if unknown:
            raise ValueError(f"unknown buttons: {', '.join(sorted(unknown))}")

    def any_pressed(self) -> bool:
        return bool(self.pressed)


NOTHING = Input()


class Controller:
    """Collects button presses and releases between ticks."""

    def __init__(self) -> None:
        self._pressed: list[str] = []
        self._held: set[str] = set()

    def press(self, button: str) -> None:
        self._pressed.append(button)
        self._held.add(button)

    def release(self, button: str) -> None:
        self._held.discard(button)

    def read(self) -> Input:
        """This tick's input; the presses are then forgotten."""
        keys = Input(tuple(self._pressed), frozenset(self._held))
        self._pressed.clear()
        return keys


class Repeat:
    """Steps for a pair of buttons, such as left and right: one step for each press,
    and while one is held, another every `every` ticks once it has been held for
    `delay` ticks. Without the delay, a tap long enough to span a few ticks would
    move several steps."""

    def __init__(self, back: str, forth: str, delay: int, every: int) -> None:
        self.back, self.forth = back, forth
        self.delay, self.every = delay, every
        self.held_for = 0

    def step(self, keys: Input) -> int:
        """How many steps forth (negative: back). Presses add up, so a finger dragged
        fast across a touch screen can move several steps in a tick."""
        pressed = [b for b in keys.pressed if b in (self.back, self.forth)]
        if pressed:
            self.held_for = 0
            return pressed.count(self.forth) - pressed.count(self.back)
        held = [b for b in (self.back, self.forth) if b in keys.held]
        if len(held) != 1:
            self.held_for = 0
            return 0
        self.held_for += 1
        repeating = self.held_for >= self.delay and (self.held_for - self.delay) % self.every == 0
        return (-1 if held[0] == self.back else 1) if repeating else 0


class Game(Protocol):
    score: int
    over: bool

    def step(self, keys: Input) -> None: ...

    def draw(self) -> curtain.Grid: ...


@dataclass(frozen=True)
class GameInfo:
    """A game's maker (given a random.Random), its pace, and how to play it: with
    buttons (`controls`), and on a touch screen (`touch`, explained by `touch_help`).

    Touch screens turn gestures into the same buttons (see the web app's app.js):
    "pad" shows a d-pad with A and B; "swipe" makes each swipe an arrow press;
    "drag-x" makes a finger dragged sideways press left or right once per pixel's
    width on the screen (and down for each pixel down), a tap press A, a quick
    flick down press B, and holds A while the finger is down; "drag-y" is the same
    with up and down.
    """

    make: Callable[[random.Random], Game]
    fps: float
    about: str
    controls: str
    touch: str = "pad"
    touch_help: str = ""

    def __post_init__(self) -> None:
        if self.touch not in TOUCH_MODES:
            raise ValueError(f"touch must be one of {', '.join(TOUCH_MODES)}")


TOUCH_MODES = ("pad", "swipe", "drag-x", "drag-y")


CROWN = ["#.#.#", "#####", "#####"]


def score_card(score: int, best: int) -> curtain.Grid:
    """The score in big digits, and the best so far under a small crown."""
    canvas = Canvas()
    text = str(score)
    font = BIG if BIG.width(text) <= SIZE else SMALL
    canvas.text((SIZE - font.width(text)) // 2, 3, text, YELLOW, font)
    best_text = str(best)
    width = len(CROWN[0]) + 2 + SMALL.width(best_text)
    left = (SIZE - width) // 2
    canvas.bitmap(left, 13, CROWN, {"#": YELLOW})
    canvas.text(left + len(CROWN[0]) + 2, 12, best_text, WHITE)
    return canvas.grid()


class Play:
    """Rounds of one game, one after another. When a round ends, its last picture
    stays a moment (so you see what happened), then the score shows until a button
    is pressed, which starts the next round."""

    def __init__(self, info: GameInfo, rng: random.Random, best: int = 0) -> None:
        self.info = info
        self.rng = rng
        self.game = info.make(rng)
        self.best = best
        self._ended = 0  # ticks since the round ended

    @property
    def score(self) -> int:
        return self.game.score

    @property
    def over(self) -> bool:
        return self.game.over

    def tick(self, keys: Input = NOTHING) -> curtain.Grid:
        if not self.game.over:
            self.game.step(keys)
            if self.game.over:
                self.best = max(self.best, self.game.score)
                self._ended = 0
            return self.game.draw()
        self._ended += 1
        if self._ended <= self.info.fps:  # a second to see what happened
            return self.game.draw()
        if keys.any_pressed():
            self.game = self.info.make(self.rng)
            return self.game.draw()
        return score_card(self.game.score, self.best)
