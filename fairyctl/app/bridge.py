"""What the web app calls from JavaScript, via Pyodide. JSON strings in and out.

Python builds every packet, so the page only writes bytes over Web Bluetooth and
waits the given pauses. Pixels go to the page as the colours the curtain really
shows, each frame one hex string of 400 RRGGBB values (row by row).

Two kinds of things to show: loops (the catalog), uploaded once and played by the
light on its own, and live scenes, which Python draws frame by frame while the page
streams them (fairyctl.streaming decides what to send and when).
"""

from __future__ import annotations

import dataclasses
import json
import random
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlencode

from fairyctl import catalog, drawing, flags, games, protocol, streaming
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games import engine
from fairyctl.render import as_shown
from fairyctl.scenes import currents, globe, live, notes, quakes, satellites, sky, tides, weather
from fairyctl.scenes.knobs import Settings

LIVE_WEATHER = "weather/live"

# The app's Top section: a first look at the best of everything, live and loops.
TOP = (
    "live/nightside",
    "live/globe",
    "live/clouds",
    "live/satellites",
    "live/quakes",
    "live/nukes",
    "live/currents",
    "live/warming",
    "live/pendulum",
    "live/schrodinger",
    "live/mandelbrot",
    "live/blackhole",
    "live/aurora",
    "live/otto",
    "live/jansen",
    "live/turing",
    "live/orbitals",
    "live/julia",
    "live/fourier",
    "live/pond",
    "live/doppler",
    "live/teleport",
    "live/snowfall",
    "ambient/fire",
    "quantum/cat",
    "holiday/dance",
    "live/earth",
)

# The frames last drawn for each id, so an upload sends exactly what the page shows.
_frames: dict[str, catalog.Frames] = {}
# Live scenes running for the page, by a key the page picks (a card, the detail sheet).
_live: dict[str, live.Timeline] = {}  # open live scenes by key...
_step_of: dict[str, int] = {}  # ...and the step each preview has reached, for live_next
# Each scene's knobs, shared by its card, its detail sheet and its stream.
_settings: dict[str, Settings] = {}
_session: streaming.Session | None = None
_streamed: curtain.Grid | None = None  # the last picture the stream sent
_play: engine.Play | None = None
# The weather the page fetched last, and its flag, for the live weather scene.
_weather: dict[str, weather.Weather | str | None] = {"now": None, "flag": None}
# The space station's track the page fetched last, for the ISS scene.
_iss: dict[str, sky.Track | None] = {"track": None}
# The sea levels the page fetched last, for the tide scene.
_tide: dict[str, tides.Tide | None] = {"levels": None}
# The weather all over the Earth the page fetched last, for the globe.
_world: dict[str, globe.Globe | None] = {"weather": None}
# The last month's earthquakes the page fetched last.
_quakes: dict[str, tuple[quakes.Quake, ...] | None] = {"list": None}
# The ocean currents the page fetched last.
_ocean: dict[str, currents.Currents | None] = {"currents": None}
# The satellites' orbits the page fetched last, by CelesTrak group.
_orbits: dict[str, tuple[satellites.Orbit, ...]] = {}


def light_settings() -> str:
    """The GATT characteristics and the choices the page offers."""
    return json.dumps(
        {
            "write": hf.WRITE_CHAR,
            "notify": hf.NOTIFY_CHAR,
            "effects": [effect.name.lower() for effect in curtain.Effect],
            "flags": sorted(flags.FLAGS),
            "presets": [hf.PRESET_MIN, hf.PRESET_MAX],
            "weather_query": weather.query(0, 0),
            "weather_url": weather.API_URL,
            "top": TOP,
        }
    )


def items() -> str:
    """Every catalog item without its frames, which item_frames draws when they're
    needed: drawing them all at once would hold the page up for seconds."""
    return json.dumps(
        [
            {
                "id": item.id,
                "group": item.group,
                "name": item.name,
                "speed": item.speed,
                "brightness": item.brightness,
                "learn": notes.BACKGROUND.get(item.id, ""),
            }
            for item in catalog.ITEMS.values()
        ]
    )


def item_frames(item_id: str, today: str) -> str:
    """A catalog item's frames as shown colours, for an ISO date such as '2026-12-01'."""
    frames = catalog.ITEMS[item_id].frames(date.fromisoformat(today))
    _frames[item_id] = frames
    return json.dumps([_pixels(grid) for grid in frames])


def live_weather(data: str, flag: str = "") -> str:
    """The weather scene for an Open-Meteo reply that the page fetched itself. The
    live weather scene draws from it too, from now on."""
    now = weather.parse(json.loads(data))
    _weather.update(now=now, flag=flag or None)
    frames = weather.frames(now, flag=flag or None)
    item = catalog.Item(LIVE_WEATHER, "Weather", "live", lambda _: frames, weather.SPEED)
    return json.dumps(_describe(LIVE_WEATHER, item, frames))


def open_drawing(text: str) -> str:
    """Check a drawing (a file, a share link, the library) and unpack it for the editor:
    the drawing in its tidy form, and each frame as 400 pixel bytes, row by row."""
    art = drawing.loads(text)
    return json.dumps({"drawing": art.to_json(), "pixels": [list(f) for f in art.frames]})


def save_drawing(name: str, speed: int, by: str, frames: str) -> str:
    """The editor's frames (JSON lists of 400 pixel bytes) as a drawing file's text."""
    pixels = tuple(tuple(frame) for frame in json.loads(frames))
    return drawing.Drawing(name, pixels, speed, by.strip()).dumps()


def library_drawing(name: str) -> str:
    """A library drawing's file, to edit a copy of it."""
    return (drawing.LIBRARY / f"{name}.json").read_text(encoding="utf-8")


def drawing_item(text: str, item_id: str, group: str) -> str:
    """A drawing as a gallery item that can be uploaded, like the catalog's."""
    art = drawing.loads(text)
    frames = art.grids()
    speed = art.speed if len(frames) > 1 else 100
    item = catalog.Item(item_id, group, art.name, lambda _: frames, speed)
    return json.dumps(_describe(item_id, item, frames))


def upload(item_id: str, brightness: int, speed: int, effect: str = "still") -> str:
    """The packets for an item drawn before, as [[hex, pause in seconds], ...]."""
    frames = _frames[item_id]
    steps = catalog.upload(frames, brightness, speed, curtain.Effect[effect.upper()])
    return _steps(steps)


def command(name: str, hue: int = 0, saturation: int = 100, brightness: int = 100) -> str:
    """A simple light command. Saturation and brightness are percentages."""
    level = hf.snap_brightness(brightness * 10)
    packets = {
        "on": lambda: hf.power(True),
        "off": lambda: hf.power(False),
        "color": lambda: hf.color(hue, saturation * 10, level),
        "preset": lambda: hf.preset(hue, level),  # `hue` carries the preset number
    }
    return _steps([(packets[name](), 0.0)])


def live_scenes() -> str:
    """Every live scene, with its group, what it shows and its pace."""
    return json.dumps(
        [
            {
                "id": f"live/{name}",
                "name": name,
                "group": scene.group,
                "about": scene.about,
                "learn": notes.BACKGROUND.get(f"live/{name}", ""),
                "knobs": [dataclasses.asdict(knob) for knob in scene.knobs],
                "fps": scene.fps,
                "brightness": scene.brightness,
                "clock": scene.clock,
                "feed": scene.feed,
            }
            for name, scene in live.SCENES.items()
        ]
    )


def live_open(key: str, name: str, seed: int, home: str = "", utc_offset: int = 0) -> None:
    """Start a live scene's frames under `key`. `home` is JSON [latitude, longitude]
    or empty; `utc_offset` is the browser's in minutes, as Pyodide's clock is UTC."""
    zone = timezone(timedelta(minutes=utc_offset))
    place = tuple(json.loads(home)) if home else None
    _step_of[key] = 0
    _live[key] = live.timeline(
        name,
        seed,
        settings=_settings_of(name),
        home=place,
        now=lambda: datetime.now(zone),
        weather=lambda: _weather["now"],
        flag=_weather["flag"],
        iss=lambda: _iss["track"],
        tide=lambda: _tide["levels"],
        world_weather=lambda: _world["weather"],
        earthquakes=lambda: _quakes["list"],
        ocean=lambda: _ocean["currents"],
        orbits=lambda: tuple(o for group in _orbits.values() for o in group) or None,
    )


def _settings_of(name: str) -> Settings:
    return _settings.setdefault(name, Settings())


def live_knob(name: str, knob: str, value: float | None = None) -> None:
    """Turn a scene's knob (None: back to auto). Every preview and stream of the
    scene follows it from its next step."""
    found = {k.name: k for k in live.SCENES[name].knobs}
    if knob not in found:
        raise ValueError(f"{name} has no knob {knob!r}")
    _settings_of(name).turn(found[knob], value)


def live_knobs(name: str) -> str:
    """A scene's knobs as they stand: those turned, and the values last used (an
    untouched knob's moving on its own shows here)."""
    settings = _settings_of(name)
    return json.dumps({"chosen": settings.chosen, "used": settings.used})


def iss_request(now: float) -> str:
    """The URL for the space station's positions from `now` (seconds since 1970)."""
    return f"{sky.ISS_URL}?{urlencode(sky.iss_query(now))}"


def iss_update(data: str) -> None:
    """The positions the page fetched from that URL, for the ISS scene."""
    _iss["track"] = sky.parse_track(json.loads(data))


def tide_request(latitude: float, longitude: float) -> str:
    """The URL for the sea levels nearest the weather's place."""
    return f"{tides.TIDE_URL}?{urlencode(tides.tide_query(latitude, longitude))}"


def tide_update(data: str) -> None:
    """The sea levels the page fetched from that URL, for the tide scene."""
    _tide["levels"] = tides.parse_tide(json.loads(data))


def globe_request() -> str:
    """The URL for the weather at every map pixel, yesterday to tomorrow."""
    return f"{globe.GLOBE_URL}?{urlencode(globe.globe_query())}"


def globe_update(data: str) -> None:
    """The weather the page fetched from that URL, for the globe."""
    _world["weather"] = globe.parse_globe(json.loads(data))


def quakes_request() -> str:
    """The URL for the last month's earthquakes."""
    return quakes.QUAKES_URL


def quakes_update(data: str) -> None:
    """The earthquakes the page fetched from that URL."""
    _quakes["list"] = quakes.parse_quakes(json.loads(data))


def currents_request() -> str:
    """The URL for the last week's ocean currents at every sea pixel."""
    return f"{currents.CURRENTS_URL}?{urlencode(currents.currents_query())}"


def currents_update(data: str) -> None:
    """The currents the page fetched from that URL."""
    _ocean["currents"] = currents.parse_currents(json.loads(data))


def satellites_requests() -> str:
    """[[group, URL], ...] for the satellites' orbits, a request per group."""
    return json.dumps(
        [
            [group, f"{satellites.SATELLITES_URL}?{urlencode(satellites.satellites_query(group))}"]
            for group in satellites.GROUPS
        ]
    )


def satellites_update(group: str, data: str) -> None:
    """One group's orbits the page fetched. CelesTrak answers in plain words instead
    when the same address asks again within two hours."""
    try:
        elements = json.loads(data)
    except json.JSONDecodeError:
        raise ValueError(f"CelesTrak sent no {group} orbits: {data.strip()[:80]}") from None
    _orbits[group] = satellites.parse_orbits(elements, group)


def live_next(key: str) -> str:
    """The next frame of a live scene, a step on from the last, as shown colours."""
    step = _step_of[key]
    _step_of[key] += 1
    return _pixels(_live[key](step))


def live_close(key: str) -> None:
    _live.pop(key, None)
    _step_of.pop(key, None)


def stream_begin(brightness: int, now: float) -> str:
    """Start streaming: the packets that open a live session. `now` is in seconds,
    on any clock the page keeps using for this stream."""
    global _session, _streamed
    _session, _streamed = streaming.Session(now), None
    return _steps(curtain.live_begin(brightness))


def stream_frame(key: str, now: float, step: float) -> str:
    """A live scene's picture `step` steps in (fractions too; see live.Timeline):
    its colours for the preview and the packets to send now. None while the light
    is still busy. If the scene hasn't moved on since the last picture sent (a
    stepped scene between its steps), only packets: more of that picture if the
    light is still behind it, else none."""
    global _streamed
    if _session is None:
        raise RuntimeError("no stream: call stream_begin first")
    if not _session.ready(now):
        return json.dumps({"packets": []})
    grid = _live[key](step)
    if grid is _streamed:  # the same picture: send more of it if the light is behind
        packets = _session.packets(grid, now) if _session.behind else []
        return json.dumps({"packets": [p.hex() for p in packets]})
    _streamed = grid
    packets = _session.packets(grid, now)
    return json.dumps({"pixels": _pixels(grid), "packets": [p.hex() for p in packets]})


def stream_notified(hex_bytes: str, now: float) -> None:
    """Every notification while streaming: the light's info replies set the pace."""
    if _session is not None:
        _session.notified(bytes.fromhex(hex_bytes), now)


def stream_end(brightness: int) -> str:
    """Stop streaming: the packets that close the session, leaving the last frame up."""
    global _session, _streamed
    _session, _streamed = None, None
    return _steps(curtain.live_end(brightness))


def game_list() -> str:
    """Every game, with what it is, how to play it and its pace."""
    return json.dumps(
        [
            {
                "name": name,
                "about": info.about,
                "controls": info.controls,
                "touch": info.touch,
                "touch_help": info.touch_help,
                "fps": info.fps,
            }
            for name, info in games.GAMES.items()
        ]
    )


def game_open(name: str, seed: int, best: int = 0) -> str:
    """Start a game (the best score so far shows after each round); its first picture."""
    global _play
    _play = engine.Play(games.GAMES[name], random.Random(seed), best)
    return _pixels(_play.game.draw())


def game_tick(pressed: str, held: str, now: float) -> str:
    """Play a tick. `pressed` is a JSON list of the buttons pressed since the last
    tick, in order, and `held` those down now. While streaming (stream_begin), the
    packets to send now come too."""
    if _play is None:
        raise RuntimeError("no game: call game_open first")
    keys = engine.Input(tuple(json.loads(pressed)), frozenset(json.loads(held)))
    grid = _play.tick(keys)
    packets = _session.packets(grid, now) if _session else []
    return json.dumps(
        {
            "pixels": _pixels(grid),
            "packets": [p.hex() for p in packets],
            "score": _play.score,
            "best": _play.best,
            "over": _play.over,
        }
    )


def describe(hex_bytes: str) -> str:
    """A notification from the light, for the log."""
    return str(protocol.parse_notification(bytes.fromhex(hex_bytes)))


def _describe(item_id: str, item: catalog.Item, frames: catalog.Frames) -> dict:
    _frames[item_id] = frames
    return {
        "id": item_id,
        "group": item.group,
        "name": item.name,
        "speed": item.speed,
        "brightness": item.brightness,
        "frames": [_pixels(grid) for grid in frames],
    }


def _pixels(grid: curtain.Grid) -> str:
    return "".join(bytes(as_shown(rgb)).hex() for row in grid for rgb in row)


def _steps(steps: list[tuple[bytes, float]]) -> str:
    return json.dumps([[packet.hex(), pause] for packet, pause in steps])
