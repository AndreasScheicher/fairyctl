"""Knobs: a live scene's parameters that a viewer can turn while it runs.

A scene that has knobs takes a `Settings` after its random.Random and reads each
value whenever it needs it, so a turn takes effect at the next step, without
starting again. A knob nobody has turned is on auto: the scene uses its own value,
which may change as it goes (the Ising model sweeps its temperature). Settings
remembers the value each knob had last, so the app can show it moving.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Knob:
    name: str  # what the scene asks Settings for
    label: str
    low: float
    high: float
    step: float
    unit: str = ""  # shown after the value
    hint: str = ""  # what to try, in a line
    auto: str = ""  # what the scene does with it while nobody has turned it, if it changes
    log: bool = False  # the value is a power of ten: -3 means 0.001


class Settings:
    """The knobs a viewer has turned, for one scene, and the values last used."""

    def __init__(self, **chosen: float) -> None:
        self.chosen: dict[str, float] = dict(chosen)
        self.used: dict[str, float] = {}

    def __call__(self, name: str, auto: float) -> float:
        """The knob's value: the viewer's, or else the scene's own `auto` value."""
        value = self.chosen.get(name, auto)
        self.used[name] = value
        return value

    def turn(self, knob: Knob, value: float | None) -> None:
        """Set a knob within its range, or put it back on auto with None."""
        if value is None:
            self.chosen.pop(knob.name, None)
        else:
            self.chosen[knob.name] = min(max(float(value), knob.low), knob.high)
