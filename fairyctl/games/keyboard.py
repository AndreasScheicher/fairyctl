"""Keys from a terminal, to play games from the command line.

On Windows, KeyState reads which keys are really down (GetAsyncKeyState), so
holding and letting go work as in the web app; it only listens while the window the
game started in is in front.

Elsewhere a terminal only reports key presses and their auto-repeats, never a key
being let go. So HeldKeys counts a tap as a press only, and a key as held only while
its steady repeats keep coming: held down, a key presses once, again when the
repeats start (about half a second later), and is then held until they stop.
"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fairyctl.games.engine import DOWN, LEFT, NOTHING, RIGHT, UP, A, B, Input

REPEAT_GAP = 0.1  # seconds: steady auto-repeats come faster than this, taps slower
HOLD = 0.15  # seconds without a repeat before a held key counts as let go

# Letters and the like, for both kinds of terminal.
LETTERS = {
    "w": UP, "a": LEFT, "s": DOWN, "d": RIGHT,
    " ": A, "z": A, "\r": A, "\n": A, "x": B,
}  # fmt: skip
WINDOWS_ARROWS = {"H": UP, "P": DOWN, "K": LEFT, "M": RIGHT}  # after "\x00" or "\xe0"
ANSI_ARROWS = {"A": UP, "B": DOWN, "D": LEFT, "C": RIGHT}  # after "\x1b[" or "\x1bO"
QUIT = {"q", "\x03"}  # q, or Ctrl+C where the terminal passes it on as a key
# Windows virtual-key codes: the arrows, then letters, space and Enter.
VIRTUAL_KEYS = {
    0x26: UP, 0x28: DOWN, 0x25: LEFT, 0x27: RIGHT,
    ord("W"): UP, ord("S"): DOWN, ord("A"): LEFT, ord("D"): RIGHT,
    0x20: A, ord("Z"): A, 0x0D: A, ord("X"): B,
}  # fmt: skip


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
    """Turns a terminal's presses and repeats into each tick's Input."""

    def __init__(self) -> None:
        self.last_seen: dict[str, float] = {}
        self.held: set[str] = set()

    def read(self, typed: list[str], now: float) -> Input:
        pressed = []
        for button in typed:
            last = self.last_seen.get(button)
            if last is not None and now - last <= REPEAT_GAP:
                self.held.add(button)  # steady repeats: it's being held
            elif button not in self.held and button not in pressed:
                pressed.append(button)
            self.last_seen[button] = now
        self.held = {b for b in self.held if now - self.last_seen[b] <= HOLD}
        return Input(tuple(pressed), frozenset(self.held))


class KeyState:
    """Each tick's Input from the keys really down. `key` gives a virtual key's
    (down now, pressed since last asked) and `in_front` whether to listen at all."""

    def __init__(
        self, key: Callable[[int], tuple[bool, bool]], in_front: Callable[[], bool]
    ) -> None:
        self.key = key
        self.in_front = in_front
        self.held: set[str] = set()
        for code in VIRTUAL_KEYS:
            key(code)  # forget presses from before the game, such as Enter

    def read(self) -> Input:
        if not self.in_front():
            self.held = set()
            return NOTHING
        down: set[str] = set()
        pressed: list[str] = []
        for code, button in VIRTUAL_KEYS.items():
            is_down, was_pressed = self.key(code)
            if is_down:
                down.add(button)
            new = (is_down or was_pressed) and button not in self.held
            if new and button not in pressed:
                pressed.append(button)  # a tap between two ticks counts too
        self.held = down
        return Input(tuple(pressed), frozenset(down))


@contextmanager
def terminal() -> Iterator[Callable[[], Input]]:
    """Puts the terminal in a mode that reads keys at once without showing them, and
    yields a function that returns each tick's Input. Raises Quit for q."""
    if sys.platform == "win32":
        import msvcrt

        def typed_windows() -> str:
            chars = []
            while msvcrt.kbhit():
                chars.append(msvcrt.getwch())
            return "".join(chars)

        state = windows_key_state()
        if state is None:
            held = HeldKeys()
            yield lambda: held.read(buttons(typed_windows(), windows=True), time.monotonic())
            return

        def read_windows() -> Input:
            buttons(typed_windows(), windows=True)  # for q, and so keys don't pile up
            return state.read()

        yield read_windows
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

    held = HeldKeys()
    try:
        yield lambda: held.read(buttons(typed_posix()), time.monotonic())
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def windows_key_state() -> KeyState | None:
    """KeyState on GetAsyncKeyState, listening while the window in front now stays in
    front (the terminal the game was started from); None if that can't be had."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        window = user32.GetForegroundWindow()
    except (ImportError, AttributeError, OSError):
        return None
    if not window:
        return None

    def key(code: int) -> tuple[bool, bool]:
        state = user32.GetAsyncKeyState(code)
        return bool(state & 0x8000), bool(state & 1)

    return KeyState(key, lambda: user32.GetForegroundWindow() == window)
