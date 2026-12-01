"""Everything a 20x20 curtain can show, in one list: the drawings library, test
patterns and every scene.

Pure Python without Bluetooth, so it also runs in the browser (see fairyctl.app).
Scenes that need live data (the weather, the tram) aren't listed here; the weather's
made-up scenarios are.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date

from fairyctl import drawing, patterns
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.scenes import advent, ambient, holiday, physics, quantum, weather
from fairyctl.scenes.weather_scenarios import SCENARIOS

Frames = Sequence[curtain.Grid]


@dataclass(frozen=True)
class Item:
    """Something to show. One frame is a still picture; more are an animation."""

    id: str  # "group/name"
    group: str
    name: str
    draw: Callable[[date], Frames]
    speed: int  # percent: how fast frames switch, or a still picture's effect speed
    brightness: int = 100  # percent

    def frames(self, today: date | None = None) -> Frames:
        return self.draw(today or date.today())


def _items() -> list[Item]:
    items: list[Item] = []

    def add(group: str, name: str, draw: Callable[[date], Frames], speed: int, **kw) -> None:
        items.append(Item(f"{group.lower()}/{name}", group, name, draw, speed, **kw))

    for name, art in drawing.load_folder(drawing.LIBRARY).items():
        speed = art.speed if len(art.frames) > 1 else 100
        items.append(
            Item(f"drawings/{name}", "Drawings", art.name, lambda _, a=art: a.grids(), speed)
        )
    for name, scene in ambient.SCENES.items():
        groups = {physics.__name__: "Physics", quantum.__name__: "Quantum"}
        group = groups.get(scene.draw.__module__, "Ambient")
        add(
            group,
            name,
            lambda _, n=name: ambient.frames(n),
            scene.speed,
            brightness=scene.brightness,
        )
    for name, scene in holiday.SCENES.items():
        add("Holiday", name, lambda _, s=scene: holiday.frames(s), scene.speed)
    for name, (draw, speed) in advent.SCENES.items():
        add("Advent", name, draw, speed)
    for name, now in SCENARIOS.items():
        add("Weather", name, lambda _, w=now: weather.frames(w), weather.SPEED)
    for name, picture in patterns.PATTERNS.items():
        add("Test", name, lambda _, p=picture: [p()], 100)
    for name, animation in patterns.ANIMATIONS.items():
        add("Test", name, lambda _, a=animation: list(a()), 0)
    return items


ITEMS: dict[str, Item] = {item.id: item for item in _items()}


def upload(
    frames: Frames,
    brightness: int = 100,
    speed: int = 0,
    effect: curtain.Effect = curtain.Effect.STILL,
) -> list[tuple[bytes, float]]:
    """The packets (each with its pause after) to show one picture or animate several."""
    if len(frames) == 1:
        return curtain.picture_upload(frames[0], effect, brightness, speed)
    return curtain.frames_upload(frames, brightness, speed)
