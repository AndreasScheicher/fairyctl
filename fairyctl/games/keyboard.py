"""Keys from a terminal, to play games from the command line.

A terminal reports key presses and their auto-repeats, but never a key being let
go. So HeldKeys counts a key as held until no repeat has come for HOLD seconds,
which is longer than the usual delay before repeats start. Games that need a key
held (running in Leap) are a little sluggish to stop; the web app gets real key
releases from the browser.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fairyctl.games.engine import DOWN, LEFT, RIGHT, UP, A, B, Controller, Input

HOLD = 0.55  # seconds
REPEAT_GAP = 0.1  # seconds: steady auto-repeats come faster than this, taps slower

# Letters and the like, for both kinds of terminal.
LETTERS = {
    "w": UP, "a": LEFT, "s": DOWN, "d": RIGHT,
    " ": A, "z": A, "\r": A, "\n": A, "x": B,
}  # fmt: skip
WINDOWS_ARROWS = {"H": UP, "P": DOWN, "K": LEFT, "M": RIGHT}  # after "\x00" or "\xe0"
ANSI_ARROWS = {"A": UP, "B": DOWN, "D": LEFT, "C": RIGHT}  # after "\x1b[" or "\x1bO"
QUIT = {"q", "\x03"}  # q, or Ctrl+C where the terminal passes it on as a key


class Quit(Exception):
    """The player pressed q."""


def buttons(text: str, windows: bool = False) -> list[str]:
    """The buttons in what a terminal sent, in order. Raises Quit for q or Ctrl+C."""
    found = []
    i = 0
    while i < len(text):
        char = text[i].lower()
        if char in QUIT:
            raise Quit
        if windows and char in ("\x00", "\xe0") and i + 1 < len(text):
            found.extend([WINDOWS_ARROWS[text[i + 1]]] if text[i + 1] in WINDOWS_ARROWS else [])
            i += 2
            continue
        if not windows and text[i : i + 2] in ("\x1b[", "\x1bO") and i + 2 < len(text):
            found.extend([ANSI_ARROWS[text[i + 2]]] if text[i + 2] in ANSI_ARROWS else [])
            i += 3
            continue
        if char in LETTERS:
            found.append(LETTERS[char])
        i += 1
    return found


class HeldKeys:
    """Turns a terminal's presses and repeats into each tick's Input. A key that
    comes again quickly is a repeat (still held); after a pause, a new press."""

    def __init__(self) -> None:
        self.controller = Controller()
        self.last_seen: dict[str, float] = {}

    def read(self, pressed: list[str], now: float) -> Input:
        for button in pressed:
            if now - self.last_seen.get(button, -HOLD) > REPEAT_GAP:
                self.controller.press(button)
            self.last_seen[button] = now
        for button, seen in list(self.last_seen.items()):
            if now - seen > HOLD:
                self.controller.release(button)
                del self.last_seen[button]
        return self.controller.read()


@contextmanager
def terminal() -> Iterator[Callable[[], list[str]]]:
    """Puts the terminal in a mode that reads keys at once without showing them, and
    yields a function that returns what was typed since it was last called."""
    if sys.platform == "win32":
        import msvcrt

        def typed_windows() -> str:
            chars = []
            while msvcrt.kbhit():
                chars.append(msvcrt.getwch())
            return "".join(chars)

        yield lambda: buttons(typed_windows(), windows=True)
        return

    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    tty.setcbreak(fd)  # Ctrl+C still interrupts

    def typed_posix() -> str:
        chars = b""
        while select.select([fd], [], [], 0)[0]:
            chars += os.read(fd, 64)
        return chars.decode(errors="ignore")

    try:
        yield lambda: buttons(typed_posix())
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
