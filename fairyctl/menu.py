"""The remote's menu: every live scene in one carousel, steered with three buttons.

The light's own remote has three buttons that leave our picture alone (see
docs/protocol.md): brightness - and + (LEFT and RIGHT here) and the 4-way arrows
(OK). While a scene plays, LEFT and RIGHT switch to the scene before or after it
and OK opens the menu. The menu is one long strip of cards, each category's own card
(its icon) followed by its scenes: the selected card plays in the middle at 10x10
and its neighbours peek in from the sides at 6x6, each in a frame of its
category's colour that slides and grows with it. The selected category's icon is on
top and a bar at the bottom shows how far into the category you are. OK plays the
selected scene; a category card's OK steps into it. A double click of OK goes up a
level: to the categories (the settings first, where OK switches the weather and
tram corners on and off), and from there out of the menu. Left alone for
BROWSE_TIMEOUT, the menu closes again.

Pure: the scenes come from a function that opens one by name, and every picture is
asked for by the time in seconds (`at`), so the same menu runs in the browser, in
tests and, streamed, on the light.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from fairyctl import icons
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.icons import TRAM, WEATHER
from fairyctl.render import OFF, SMALL, WHITE, Canvas, hue
from fairyctl.scenes import tram, weather
from fairyctl.scenes.live import Timeline

LEFT, RIGHT, OK = "left", "right", "ok"
BUTTONS = (LEFT, RIGHT, OK)

SIZE = curtain.CURTAIN_COLUMNS
BIG, SMALL_CARD = 10, 6  # the selected card's side and its neighbours', inside their frames
SPACING = 11  # pixels between the centres of neighbouring cards
CENTRE = (9.5, 11.5)  # the middle of the selected card
ICON_TOP, BAR_ROW = 0, 19

SLIDE = 0.5  # seconds a step through the carousel takes
ZOOM = 0.6  # seconds to shrink a scene into the menu, or grow it back
WIPE = 0.7  # seconds for a new scene to sweep in over the old one
BROWSE_TIMEOUT = 15.0  # seconds without a press before the menu closes
SNAPSHOT_STEPS = 6  # a neighbour shows its scene this many steps in, standing still

Opener = Callable[[str], tuple[Timeline, float]]  # a scene's timeline and steps a second


@dataclass(frozen=True)
class Card:
    group: str
    scene: str | None = None  # None: the category's own card, showing its icon
    option: str | None = None  # a setting's card (icons.WEATHER, icons.TRAM)


def strip(groups: Mapping[str, str], favourites: Sequence[str] = ()) -> tuple[Card, ...]:
    """The carousel: favourites first, then each category (in the order the scenes
    come) with its scenes. `groups` maps each scene's name to its category."""
    cards = []
    if favourites:
        cards.append(Card(icons.FAVOURITES))
        cards.extend(Card(icons.FAVOURITES, name) for name in favourites)
    for group in dict.fromkeys(groups.values()):
        cards.append(Card(group))
        cards.extend(Card(group, name) for name, g in groups.items() if g == group)
    return tuple(cards)


def shrink(grid: curtain.Grid, side: int) -> list[list[curtain.RGB]]:
    """A picture made smaller: each new pixel takes the commonest colour of the
    pixels it covers, but a lit one wins over off if a quarter of them are lit, so
    thin lines and small dots survive."""
    height, width = len(grid), len(grid[0])
    out = []
    for y in range(side):
        rows = range(y * height // side, max((y + 1) * height // side, y * height // side + 1))
        row = []
        for x in range(side):
            cols = range(x * width // side, max((x + 1) * width // side, x * width // side + 1))
            seen = Counter(grid[sy][sx] for sy in rows for sx in cols)
            lit = [(n, c) for c, n in seen.items() if c != OFF]
            share = sum(n for n, _ in lit) / (len(rows) * len(cols))
            row.append(max(lit)[1] if lit and share >= 0.25 else OFF)
        out.append(row)
    return out


def ease(share: float) -> float:
    """0 to 1, starting and ending gently."""
    share = min(max(share, 0.0), 1.0)
    return share * share * (3 - 2 * share)


# The corners: the weather and the next tram over a playing scene ------------------

WEATHER_GLYPHS = {
    "sun": ([".#.", "###", ".#."], hue(55)),
    "moon": (["##.", "#..", "##."], hue(55)),
    "cloud": ([".#.", "###", "..."], WHITE),
    "rain": (["#.#", "#.#", ".#."], hue(230)),
    "snow": (["#.#", ".#.", "#.#"], WHITE),
    "thunder": (["..#", ".#.", "#.."], hue(55)),
}


def sky(now: weather.Weather) -> str:
    """Which glyph sums up the weather: the sky, or what falls from it."""
    if now.code in weather.THUNDER_CODES:
        return "thunder"
    if now.code in weather.SNOW_CODES:
        return "snow"
    if now.code in weather.PRECIPITATION_CODES:
        return "rain"
    if now.cloud_cover >= 60 or now.code in weather.FOG_CODES:
        return "cloud"
    return "sun" if now.is_day else "moon"


def weather_corner(canvas: Canvas, now: weather.Weather) -> None:
    """Top left: a glyph for the sky and the temperature, on black."""
    rows, colour = WEATHER_GLYPHS[sky(now)]
    text = str(round(now.temperature))
    width = 4 + SMALL.width(text)
    canvas.fill(0, 0, width + 1, 6, OFF)
    canvas.bitmap(0, 1, rows, {"#": colour})
    canvas.text(4, 0, text, WHITE)


def tram_corner(canvas: Canvas, departure: tram.Departure, now: datetime) -> None:
    """Top right: the minutes to the next tram, in its line's colour, on black."""
    text = str(max(departure.minutes(now), 0)) if departure.minutes(now) < 100 else "--"
    left = SIZE - SMALL.width(text)
    canvas.fill(left - 1, 0, SIZE - left + 1, 6, OFF)
    canvas.text(left, 0, text, tram.line_colour(departure.line))


@dataclass
class Corners:
    """What the corners can show (functions that give the latest data, or None) and
    whether they do: the menu's settings switch them on and off."""

    weather: Callable[[], weather.Weather | None] | None = None
    tram: Callable[[], tuple[tram.Departure | None, datetime]] | None = None
    show: dict[str, bool] = field(default_factory=lambda: {WEATHER: False, TRAM: False})

    def draw(self, grid: curtain.Grid) -> curtain.Grid:
        now = self.weather() if self.weather and self.show[WEATHER] else None
        departure, clock = self.tram() if self.tram and self.show[TRAM] else (None, None)
        if now is None and departure is None:
            return grid
        canvas = Canvas()
        for y, row in enumerate(grid):
            for x, colour in enumerate(row):
                canvas.set(x, y, colour)
        if now is not None:
            weather_corner(canvas, now)
        if departure is not None and clock is not None:
            tram_corner(canvas, departure, clock)
        return canvas.grid()


# The menu --------------------------------------------------------------------------

SCENES, CATEGORIES, SETTINGS = "scenes", "categories", "settings"  # its levels, deepest first
DOUBLE = 0.6  # seconds within which a second OK makes a double click: a level up
LEVEL_WIPE = 0.5  # seconds for another level to sweep in, from the top going up
ON_COLOUR, OFF_COLOUR = hue(120), hue(0)  # a setting's frame


class Menu:
    """The menu over a strip of cards (see `strip`), playing one of its scenes.

    Three levels: the scenes (the strip), the categories with the settings first,
    and the settings. A double click of OK goes a level up (from the categories it
    closes the menu), so a single click in the menu waits DOUBLE seconds before it
    acts; while a scene plays, OK opens the menu at once."""

    def __init__(
        self,
        cards: Sequence[Card],
        open_scene: Opener,
        now: float,
        playing: str | None = None,
        corners: Corners | None = None,
    ) -> None:
        if not any(card.scene for card in cards):
            raise ValueError("the menu needs at least one scene")
        self.cards = tuple(cards)
        self.corners = corners or Corners()
        self.strips = {
            SCENES: self.cards,
            CATEGORIES: (Card(icons.SETTINGS),) + tuple(c for c in self.cards if c.scene is None),
            SETTINGS: tuple(Card(icons.SETTINGS, option=o) for o in (WEATHER, TRAM)),
        }
        self._open_scene = open_scene
        self._running: dict[str, tuple[Timeline, float, float]] = {}  # timeline, pace, start
        self._snapshots: dict[str, curtain.Grid] = {}
        first = next(i for i, c in enumerate(self.cards) if c.scene)
        found = [i for i, c in enumerate(self.cards) if c.scene and c.scene == playing]
        self.playing = found[0] if found else first
        self.level: str | None = None  # None while a scene plays
        self.index = {SCENES: self.playing, CATEGORIES: 0, SETTINGS: 0}
        self._last_press = now
        self._pending: tuple[float, Callable[[float], None] | None] | None = None
        self._slide_from, self._slide_start = 0.0, -math.inf
        self._zoom_start = -math.inf
        self._wipe: tuple[int, float, int] | None = None  # old scene, start, direction
        self._shift: tuple[curtain.Grid, float, int] | None = None  # old picture, start, way
        self._last_picture: curtain.Grid | None = None

    @property
    def browsing(self) -> bool:
        return self.level is not None

    @property
    def selected(self) -> int:
        return self.index[self.level or SCENES]

    # Buttons ------------------------------------------------------------------

    def press(self, button: str, now: float) -> None:
        if button not in BUTTONS:
            raise ValueError(f"unknown button {button!r}")
        self._last_press = now
        if button == OK:
            if self._pending is not None and now - self._pending[0] <= DOUBLE:
                self._pending = None
                self._up(now)
            elif self.level is None:
                self._open(now)
                self._pending = (now, None)  # a quick second click goes up a level
            else:
                self._flush(now, force=True)
                self._pending = (now, self._activate)
            return
        self._flush(now, force=True)
        step = 1 if button == RIGHT else -1
        if self.level is None:
            self._switch(self._next_scene(self.playing, step), now, wipe=step)
        else:
            self._move(step, now)

    def jump(self, group: str, now: float) -> None:
        """Open the menu at a category's card (a shortcut button on the remote)."""
        found = [i for i, c in enumerate(self.cards) if c.group == group and c.scene is None]
        if not found:
            raise ValueError(f"no category {group!r}")
        self._last_press = now
        self._pending = None
        if self.level is None:
            self._open(now)
        elif self.level != SCENES:
            self._go(SCENES, now, down=True)
        self._slide_from, self._slide_start = self._position(now), now
        self.index[SCENES] = found[0]

    def toggle(self, option: str) -> None:
        """Switch a corner (WEATHER or TRAM) on or off."""
        self.corners.show[option] = not self.corners.show[option]

    def _flush(self, now: float, force: bool) -> None:
        """A single click acts once no second one can come, or another button does."""
        if self._pending is not None and (force or now - self._pending[0] > DOUBLE):
            action = self._pending[1]
            self._pending = None
            if action is not None:
                action(now)

    def _activate(self, now: float) -> None:
        """A single OK in the menu: pick the selected card."""
        card = self.strips[self.level or SCENES][self.selected]
        if self.level == SCENES:
            if card.scene is None:  # a category's card: step into it
                self._move(1, now)
            else:
                self._switch(self.selected, now)
                self._close(now)
        elif self.level == CATEGORIES:
            if card.group == icons.SETTINGS:
                self._go(SETTINGS, now, down=True)
            else:
                category = self.cards.index(card)
                self.index[SCENES] = self._next_scene(category, 1)
                self._go(SCENES, now, down=True)
        elif self.level == SETTINGS and card.option:
            self.toggle(card.option)

    def _up(self, now: float) -> None:
        if self.level == SCENES:
            group = self.cards[self.selected].group
            found = [i for i, c in enumerate(self.strips[CATEGORIES]) if c.group == group]
            self.index[CATEGORIES] = found[0] if found else 0
            self._go(CATEGORIES, now, down=False)
        elif self.level == SETTINGS:
            self.index[CATEGORIES] = 0
            self._go(CATEGORIES, now, down=False)
        elif self.level == CATEGORIES:
            self._close(now)

    def _open(self, now: float) -> None:
        self.level = SCENES
        self.index[SCENES] = self.playing
        self._zoom_start = now
        self._slide_from, self._slide_start = float(self.playing), -math.inf

    def _close(self, now: float) -> None:
        self.level = None
        self._zoom_start = now

    def _go(self, level: str, now: float, down: bool) -> None:
        """Another level, sweeping in over the last picture."""
        if self._last_picture is not None:
            self._shift = (self._last_picture, now, 1 if down else -1)
        self.level = level
        self._slide_from, self._slide_start = float(self.selected), -math.inf

    def _move(self, step: int, now: float) -> None:
        self._slide_from, self._slide_start = self._position(now), now
        level = self.level or SCENES
        self.index[level] = (self.index[level] + step) % len(self.strips[level])

    def _switch(self, index: int, now: float, wipe: int = 0) -> None:
        """Play another scene; `wipe` 1 sweeps it in from the left, -1 from the right."""
        if index == self.playing:
            return
        old = self.cards[self.playing].scene
        self._wipe = (self.playing, now, wipe) if wipe else None
        self.playing = index
        if old and old != self.cards[index].scene and not wipe:
            self._running.pop(old, None)

    def _next_scene(self, index: int, step: int) -> int:
        while True:
            index = (index + step) % len(self.cards)
            if self.cards[index].scene:
                return index

    # Pictures -----------------------------------------------------------------

    def at(self, now: float) -> curtain.Grid:
        """The picture at `now` (seconds, the clock the presses used)."""
        self._flush(now, force=False)
        if self.level is not None and now - self._last_press > BROWSE_TIMEOUT:
            self._close(now)
        zoom = ease((now - self._zoom_start) / ZOOM)
        if self.level is None and zoom >= 1:
            picture = self.corners.draw(self._playing_picture(now))
        else:
            share = zoom if self.level is not None else 1 - zoom  # 0 full screen, 1 menu
            picture = self._menu_picture(now, share)
        if self._shift is not None:
            old, start, way = self._shift
            sweep = (now - start) / LEVEL_WIPE
            if sweep >= 1:
                self._shift = None
            else:
                rows = round(ease(sweep) * SIZE)
                if way < 0:  # up a level: the new one comes down from the top
                    picture = picture[:rows] + old[rows:]
                else:
                    picture = old[: SIZE - rows] + picture[SIZE - rows :]
        self._last_picture = picture
        return picture

    def _scene(self, name: str, now: float) -> curtain.Grid:
        if name not in self._running:
            timeline, pace = self._open_scene(name)
            self._running[name] = (timeline, pace, now)
        timeline, pace, start = self._running[name]
        picture = timeline(max(now - start, 0.0) * pace)
        self._snapshots[name] = picture
        return picture

    def _snapshot(self, card: Card) -> curtain.Grid:
        if card.option is not None:
            return _icon_picture(card.option)
        if card.scene is None:
            return _icon_picture(card.group)
        if card.scene not in self._snapshots:
            timeline, _ = self._open_scene(card.scene)
            for step in range(SNAPSHOT_STEPS + 1):  # stepped scenes must go step by step
                picture = timeline(step)
            self._snapshots[card.scene] = picture
        return self._snapshots[card.scene]

    def _playing_picture(self, now: float) -> curtain.Grid:
        name = self.cards[self.playing].scene
        assert name is not None
        new = self._scene(name, now)
        if self._wipe is None:
            return new
        old_index, start, way = self._wipe
        sweep = (now - start) / WIPE
        old_name = self.cards[old_index].scene
        if sweep >= 1 or old_name is None:
            if old_name and old_name != name:
                self._running.pop(old_name, None)
            self._wipe = None
            return new
        old = self._scene(old_name, now)
        edge = round(ease(sweep) * SIZE)
        if way < 0:  # back: the new scene comes in from the right
            edge = SIZE - edge
            return [o[:edge] + n[edge:] for n, o in zip(new, old, strict=True)]
        return [n[:edge] + o[edge:] for n, o in zip(new, old, strict=True)]

    def _position(self, now: float) -> float:
        """Where the carousel is, in cards: the selected card's index once it settles."""
        share = ease((now - self._slide_start) / SLIDE)
        target = float(self.selected)
        start = self._slide_from
        count = len(self.strips[self.level or SCENES])
        if abs(target - start) > count / 2:  # wrapped round the end: go the short way
            start += count if target > start else -count
        return start + (target - start) * share

    def _frame_colour(self, card: Card) -> curtain.RGB:
        if card.option is not None:
            return ON_COLOUR if self.corners.show[card.option] else OFF_COLOUR
        return icons.COLOURS.get(card.group, WHITE)

    def _menu_picture(self, now: float, share: float) -> curtain.Grid:
        canvas = Canvas()
        if share >= 1:
            self._carousel(canvas, self._position(now), now)
        else:  # zooming: the playing scene between full screen and the middle
            side = round(SIZE + (BIG - SIZE) * share)
            cx = (SIZE - 1) / 2 + (CENTRE[0] - (SIZE - 1) / 2) * share
            cy = (SIZE - 1) / 2 + (CENTRE[1] - (SIZE - 1) / 2) * share
            playing = self.cards[self.playing]
            assert playing.scene is not None
            frame = self._frame_colour(playing) if side < SIZE else None
            _paste(canvas, shrink(self._scene(playing.scene, now), side), cx, cy, frame)
        if share > 0.5 and self.level is not None:
            card = self.strips[self.level][self.selected]
            if self.level == SCENES:
                icon = icons.SMALL.get(card.group, icons.MENU)
            else:
                icon = icons.SMALL[icons.SETTINGS] if self.level == SETTINGS else icons.MENU
            canvas.bitmap((SIZE - len(icon[0])) // 2, ICON_TOP, icon, icons.PALETTE)
            self._bar(canvas, card)
        return canvas.grid()

    def _carousel(self, canvas: Canvas, position: float, now: float) -> None:
        strip = self.strips[self.level or SCENES]
        count = len(strip)
        keep = {self.cards[self.playing].scene}
        if self.level == SCENES:
            keep.add(strip[round(position) % count].scene)
        for name in [n for n in self._running if n not in keep]:
            del self._running[name]  # scrolled past: it starts afresh if it comes back
        places = [i - position for i in range(math.floor(position) - 2, math.floor(position) + 3)]
        for place in sorted(places, key=abs, reverse=True):  # the middle one on top
            if abs(place) > 1.6 or (count == 1 and round(place) != 0):
                continue
            card = strip[round(position + place) % count]
            side = round(BIG - (BIG - SMALL_CARD) * min(abs(place), 1))
            if abs(place) < 0.5 and card.scene:
                picture = self._scene(card.scene, now)
            else:
                picture = self._snapshot(card)
            cx = CENTRE[0] + place * SPACING
            _paste(canvas, shrink(picture, side), cx, CENTRE[1], self._frame_colour(card))

    def _bar(self, canvas: Canvas, card: Card) -> None:
        """How far along the selected card is (in the scenes, within its category):
        a white pixel on a dotted line."""
        if self.level == SCENES:
            members = [i for i, c in enumerate(self.cards) if c.group == card.group]
        else:
            members = list(range(len(self.strips[self.level or SCENES])))
        share = members.index(self.selected) / max(len(members) - 1, 1)
        colour = self._frame_colour(card)
        marker = round(share * (SIZE - 1))
        for x in range(SIZE):
            on = x % 2 == 0 or x == marker
            canvas.set(x, BAR_ROW, (WHITE if x == marker else colour) if on else OFF)

    def label(self) -> str:
        """What is selected (in the menu) or playing, in words, for a screen beside it."""
        if self.level is None:
            card = self.cards[self.playing]
        else:
            card = self.strips[self.level][self.selected]
        if card.option is not None:
            return f"Settings: {card.option} {'on' if self.corners.show[card.option] else 'off'}"
        if self.level == CATEGORIES:
            return f"Categories: {card.group}"
        return card.group if card.scene is None else f"{card.group}: {card.scene}"


def _icon_picture(name: str) -> curtain.Grid:
    """A big icon in the middle of an empty 20x20 picture, so it shrinks like a scene.
    Scaled up 2x, as shrink halves a 20x20 picture into the 10x10 card."""
    rows = icons.BIG.get(name)
    canvas = Canvas()
    if rows:
        for y, row in enumerate(rows):
            for x, char in enumerate(row):
                if char != ".":
                    canvas.fill(2 * x, 2 * y, 2, 2, icons.PALETTE[char])
    return canvas.grid()


def _paste(
    canvas: Canvas,
    picture: Sequence[Sequence[curtain.RGB]],
    cx: float,
    cy: float,
    frame: curtain.RGB | None = None,
) -> None:
    """Put a square picture with its middle at (cx, cy), clipped at the edges, in a
    frame of that colour if one is given."""
    side = len(picture)
    left = round(cx - (side - 1) / 2)
    top = round(cy - (side - 1) / 2)
    canvas.fill(left - 1, top - 1, side + 2, side + 2, OFF)
    if frame is not None:
        for i in range(-1, side + 1):
            for x, y in ((left + i, top - 1), (left + i, top + side), (left - 1, top + i)):
                canvas.set(x, y, frame)
            canvas.set(left + side, top + i, frame)
    for y, row in enumerate(picture):
        for x, colour in enumerate(row):
            if colour != OFF:
                canvas.set(left + x, top + y, colour)
