"""Command-line interface. Run `fairyctl --help` or `python -m fairyctl --help`."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import io
import itertools
import os
import random
import sys
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import date, datetime
from pathlib import Path

from bleak.exc import BleakDeviceNotFoundError, BleakError

from fairyctl import (
    catalog,
    config,
    cycle,
    display,
    drawing,
    games,
    menu,
    patterns,
    protocol,
    remote,
    render,
)
from fairyctl.device import Light, NotificationHandler, scan
from fairyctl.drivers import hello_fairy as hf
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.games import engine, keyboard
from fairyctl.icons import TRAM, WEATHER
from fairyctl.scenes import (
    advent,
    ambient,
    currents,
    globe,
    holiday,
    live,
    quakes,
    satellites,
    sky,
    tides,
    tram,
    weather,
    weather_live,
)
from fairyctl.scenes.knobs import Settings
from fairyctl.scenes.weather_scenarios import SCENARIOS
from fairyctl.web import FetchError, Refreshing, fetch_json

ADDRESS_ENV = "FAIRYCTL_ADDRESS"
REPLY_WAIT = 0.5  # seconds to wait for ACKs before disconnecting
INFO_WAIT = 2.0  # the info reply may be long, so wait a little more
HEX_PREVIEW = 16  # print at most this many bytes of a long packet
STREAM_FPS = 8  # for `stream` of a catalog item


def print_notification(data: bytes) -> None:
    print(f"<- {protocol.parse_notification(data)}")


def print_timed_notification(data: bytes) -> None:
    """Like print_notification, prefixed with the time of day (to 0.1 s)."""
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-5]
    print(f"{stamp} <- {protocol.parse_notification(data)}")


def short_hex(packet: bytes) -> str:
    if len(packet) <= HEX_PREVIEW:
        return protocol.to_hex(packet)
    return f"{protocol.to_hex(packet[:HEX_PREVIEW])} ... ({len(packet)} bytes)"


def print_sent(packet: bytes) -> None:
    print(f"-> {short_hex(packet)}")


def connect(address: str, on_notification: NotificationHandler = print_notification) -> Light:
    return Light(
        address,
        hf.WRITE_CHAR,
        hf.NOTIFY_CHAR,
        on_notification=on_notification,
        on_send=print_sent,
    )


async def send_packets(address: str, *packets: bytes, wait: float = REPLY_WAIT) -> None:
    async with connect(address) as light:
        for packet in packets:
            await light.send(packet)
        await asyncio.sleep(wait)


def percent(text: str) -> int:
    """argparse type for a whole number from 0 to 100."""
    value = int(text)
    if not 0 <= value <= 100:
        raise argparse.ArgumentTypeError(f"must be between 0 and 100, got {value}")
    return value


def positive(text: str) -> float:
    """argparse type for a number above 0."""
    value = float(text)
    if not value > 0:
        raise argparse.ArgumentTypeError(f"must be above 0, got {text}")
    return value


def percent_to_brightness(percent: int) -> int:
    """Map 0-100 % to the light's 100-1000 scale (rounded, never fully off)."""
    return hf.snap_brightness(percent * 10)


# Commands --------------------------------------------------------------------


async def cmd_scan(args: argparse.Namespace) -> None:
    devices = await scan(args.timeout)
    shown = [d for d in devices if args.all or d.name]
    if not shown:
        print("No devices found.")
    for d in shown:
        marker = "*" if d.name and "fairy" in d.name.lower() else " "
        print(f"{marker} {d.address}  {d.rssi:>4} dBm  {d.name or '?'}")


def print_info(data: bytes) -> None:
    """Print a notification, and decode it if it is the info reply."""
    print_notification(data)
    note = protocol.parse_notification(data)
    if note.kind is protocol.NotificationKind.INFO:
        print(hf.parse_info(note.payload))


async def cmd_info(args: argparse.Namespace) -> None:
    async with connect(args.address, print_info) as light:
        print(f"MTU       {light.mtu_size}")
        await light.send(hf.info_request())
        await asyncio.sleep(INFO_WAIT)


async def cmd_on(args: argparse.Namespace) -> None:
    await send_packets(args.address, hf.power(True))


async def cmd_off(args: argparse.Namespace) -> None:
    await send_packets(args.address, hf.power(False))


async def cmd_color(args: argparse.Namespace) -> None:
    packet = hf.color(args.hue, args.saturation * 10, percent_to_brightness(args.brightness))
    await send_packets(args.address, packet)


async def cmd_rgb(args: argparse.Namespace) -> None:
    hue, saturation, brightness = hf.rgb_to_hsb(args.red, args.green, args.blue)
    if args.brightness is not None:
        brightness = percent_to_brightness(args.brightness)
    await send_packets(args.address, hf.color(hue, saturation, brightness))


async def cmd_preset(args: argparse.Namespace) -> None:
    await send_packets(args.address, hf.preset(args.number, percent_to_brightness(args.brightness)))


async def cmd_demo(args: argparse.Namespace) -> None:
    async with connect(args.address) as light:
        await light.send(hf.power(True))
        for hue in range(0, 360, 30):
            await asyncio.sleep(args.interval)
            await light.send(hf.color(hue))
        for brightness in range(hf.BRIGHTNESS_MAX, 0, -hf.BRIGHTNESS_STEP * 3):
            await asyncio.sleep(args.interval)
            await light.send(hf.color(30, 600, brightness))
        await asyncio.sleep(args.interval)
        await light.send(hf.color(30, 600, hf.BRIGHTNESS_MAX))
        await asyncio.sleep(REPLY_WAIT)


async def cmd_picture(args: argparse.Namespace) -> None:
    grid = patterns.PATTERNS[args.pattern]()
    effect = curtain.Effect[args.effect.upper()]
    steps = curtain.picture_upload(grid, effect, args.brightness, args.speed)
    await upload(args, steps, f"picture '{args.pattern}'")


async def cmd_animation(args: argparse.Namespace) -> None:
    if args.frames is not None:
        if args.pattern != "count":
            raise ValueError("--frames only works with the count animation")
        frames = patterns.count(args.frames)
    else:
        frames = patterns.ANIMATIONS[args.pattern]()
    steps = curtain.frames_upload(frames, args.brightness, args.speed)
    await upload(args, steps, f"animation '{args.pattern}'")


async def upload(args: argparse.Namespace, steps: list[tuple[bytes, float]], what: str) -> None:
    """Send a picture or animation upload after confirming."""
    duration = sum(pause for _, pause in steps)
    question = f"Upload {what} ({len(steps)} packets, about {duration:.1f} s) to {args.address}?"
    if not args.yes and not confirm(question):
        print("Not sent.")
        return
    async with connect(args.address) as light:
        await display.upload(light, steps)
        await asyncio.sleep(REPLY_WAIT)


async def cmd_weather(args: argparse.Namespace) -> None:
    if args.live:
        await stream_frames(args, "the weather", weather_stream(args), weather_live.FPS)
        return
    flag = args.flag
    if args.scenario:
        now = SCENARIOS[args.scenario]
    else:
        place = config.weather_place(args.config, args.place)
        now = await asyncio.to_thread(weather.fetch, place.latitude, place.longitude)
        flag = flag or place.flag
    frames = weather.frames(now, flag=flag, flag_behind=args.flag_behind)
    await show(args, frames)


def weather_stream(args: argparse.Namespace) -> Iterator[curtain.Grid]:
    """The live weather for --scenario, or for the place, fetched fresh every so often."""
    if args.scenario:
        return weather_live.frames(lambda: SCENARIOS[args.scenario], flag=args.flag)
    place = config.weather_place(args.config, getattr(args, "place", None))
    latest = Refreshing(
        lambda: weather.fetch(place.latitude, place.longitude), weather_live.REFRESH
    )
    return weather_live.frames(latest, flag=args.flag or place.flag)


async def stream_frames(
    args: argparse.Namespace, name: str, frames: Iterator[curtain.Grid], fps: float
) -> None:
    """Stream endless frames to the light, or (--preview) play them in the terminal."""
    if args.preview:
        await preview_stream(frames, fps)
        return
    print(f"Streaming {name}. Ctrl+C to stop.", flush=True)
    async with Light(args.address, hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
        await display.play(light, live.stepped(frames), fps, report=print)


async def cmd_holiday(args: argparse.Namespace) -> None:
    scene = holiday.SCENES[args.scene]
    if args.speed is None:
        args.speed = scene.speed
    await show(args, holiday.frames(scene))


async def cmd_ambient(args: argparse.Namespace) -> None:
    scene = ambient.SCENES[args.scene]
    if args.speed is None:
        args.speed = scene.speed
    if args.brightness is None:
        args.brightness = scene.brightness
    await show(args, ambient.frames(args.scene))


async def cmd_show(args: argparse.Namespace) -> None:
    """Upload any loop or picture by its id; the light then plays it on its own."""
    if args.item is None:
        list_loops()
        return
    item = catalog.ITEMS.get(args.item)
    if item is None:
        raise ValueError(f"no item {args.item!r}; run `fairyctl show` to list them")
    if args.speed is None:
        args.speed = item.speed
    if args.brightness is None:
        args.brightness = item.brightness
    await show(args, item.frames())


def list_loops() -> None:
    groups: dict[str, list[str]] = {}
    for item in catalog.ITEMS.values():
        groups.setdefault(item.group, []).append(item.id)
    for group, ids in groups.items():
        print(f"  {group}: {', '.join(ids)}")


async def cmd_stream(args: argparse.Namespace) -> None:
    """Stream a live scene, or loop any catalog item, frame by frame."""
    if args.item is None:
        list_streams()
        return
    if args.item == "live/weather":
        args.scenario, args.flag = None, None
        at, pace, brightness = live.stepped(weather_stream(args)), weather_live.FPS, 100
    else:
        at, pace, brightness = stream_source(args.item, home_point(args.config), args.knob)
    if args.brightness is not None:
        brightness = args.brightness
    if args.preview:
        frames = (at(step * args.speed) for step in itertools.count())
        if args.seconds is not None:
            frames = itertools.islice(frames, max(1, round(args.seconds * pace)))
        await preview_stream(frames, pace)
        return
    print(f"Streaming {args.item} at {args.speed:g}x speed. Ctrl+C to stop.", flush=True)
    light = Light(args.address, hf.WRITE_CHAR, hf.NOTIFY_CHAR)  # quiet: no packet log
    async with light:
        await display.play(
            light, at, pace, args.speed, brightness, seconds=args.seconds, report=print
        )


def list_streams() -> None:
    """Live scenes with what they show, then the loops, which stream round and round."""
    print("Live scenes, endless:")
    for name, scene in live.SCENES.items():
        knobs = f" [knobs: {', '.join(k.name for k in scene.knobs)}]" if scene.knobs else ""
        print(f"  {'live/' + name:18} {scene.group:8} {scene.about}{knobs}")
    print()
    print("Loops, streamed round and round (`fairyctl show` uploads them instead):")
    list_loops()


def stream_source(
    item_id: str, home: tuple[float, float] | None = None, knobs: list[str] | None = None
) -> tuple[live.Timeline, float, int]:
    """(timeline, its steps a second, brightness) for `live/<name>` or a catalog item
    id (a loop, stepped round and round). `knobs` are "name=value" settings."""
    group, _, name = item_id.partition("/")
    if group == "live" and name in live.SCENES:
        scene = live.SCENES[name]
        settings = knob_settings(scene, knobs or [])
        feeds = {}
        wanted = set(scene.feed.split("+"))
        if "iss" in wanted:
            feeds["iss"] = Refreshing(fetch_iss, sky.ISS_REFRESH)
        if "tide" in wanted and home is not None:
            feeds["tide"] = Refreshing(lambda: fetch_tide(home), tides.TIDE_REFRESH)
        if "weather" in wanted and home is not None:
            feeds["weather"] = Refreshing(lambda: weather.fetch(*home), weather_live.REFRESH)
        if "globe" in wanted:
            feeds["world_weather"] = Refreshing(fetch_globe, globe.GLOBE_REFRESH)
        if "quakes" in wanted:
            feeds["earthquakes"] = Refreshing(fetch_quakes, quakes.QUAKES_REFRESH)
        if "currents" in wanted:
            feeds["ocean"] = Refreshing(fetch_currents, currents.CURRENTS_REFRESH)
        if "satellites" in wanted:
            feeds["orbits"] = Refreshing(fetch_orbits, satellites.SATELLITES_REFRESH)
        timeline = live.timeline(name, home=home, settings=settings, **feeds)
        return timeline, scene.fps, scene.brightness
    item = catalog.ITEMS.get(item_id)
    if item is None:
        raise ValueError(f"no item {item_id!r}; run `fairyctl stream` to list them")
    if knobs:
        raise ValueError("only live scenes have knobs")
    return live.stepped(itertools.cycle(item.frames())), STREAM_FPS, item.brightness


def knob_settings(scene: live.LiveScene, turned: list[str]) -> Settings:
    """Settings from "name=value" strings, checked against the scene's knobs."""
    knobs = {k.name: k for k in scene.knobs}
    settings = Settings()
    for text in turned:
        name, _, value = text.partition("=")
        if name not in knobs:
            have = ", ".join(knobs) or "none"
            raise ValueError(f"no knob {name!r} here (knobs: {have})")
        try:
            settings.turn(knobs[name], float(value))
        except ValueError:
            raise ValueError(f"{name} needs a number, as in {name}=1.5") from None
    return settings


def fetch_iss() -> sky.Track:
    """The space station's positions from now on, from wheretheiss.at."""
    return sky.parse_track(fetch_json(sky.ISS_URL, sky.iss_query(time.time())))


def fetch_tide(home: tuple[float, float]) -> tides.Tide:
    """Sea levels at the sea nearest home, from Open-Meteo's marine forecast."""
    return tides.parse_tide(fetch_json(tides.TIDE_URL, tides.tide_query(*home)))


def fetch_globe() -> globe.Globe:
    """The weather at every map pixel, yesterday to tomorrow, from Open-Meteo."""
    return globe.parse_globe(fetch_json(globe.GLOBE_URL, globe.globe_query()))


def fetch_quakes() -> tuple[quakes.Quake, ...]:
    """The last month's earthquakes of magnitude 4.5 or more, from the USGS."""
    return quakes.parse_quakes(fetch_json(quakes.QUAKES_URL))


def fetch_currents() -> currents.Currents:
    """The last week's ocean currents at every sea pixel, from Open-Meteo."""
    return currents.parse_currents(fetch_json(currents.CURRENTS_URL, currents.currents_query()))


def fetch_orbits() -> tuple[satellites.Orbit, ...]:
    """The orbits of the stations, Starlink and GPS, from CelesTrak."""
    return tuple(
        orbit
        for group in satellites.GROUPS
        for orbit in satellites.parse_orbits(
            fetch_json(satellites.SATELLITES_URL, satellites.satellites_query(group)), group
        )
    )


def home_point(settings: dict) -> tuple[float, float] | None:
    """Home from the config's [weather] section, if there is one."""
    try:
        place = config.weather_place(settings)
    except config.ConfigError:
        return None
    return place.latitude, place.longitude


async def preview_stream(frames: Iterable[curtain.Grid], fps: float) -> None:
    """Play frames in the terminal, each drawn over the last."""
    utf8_output()
    up = ""
    for grid in frames:
        picture = render.preview(grid)
        print(up + picture, flush=True)
        up = f"\x1b[{picture.count(chr(10)) + 1}F"  # back to the first line
        await asyncio.sleep(1 / fps)


async def cmd_play(args: argparse.Namespace) -> None:
    """Play a game with the keyboard, streamed to the light or in the terminal."""
    if args.game is None:
        list_games()
        return
    await play_game(args, args.game, games.GAMES[args.game])


async def play_game(args: argparse.Namespace, name: str, info: engine.GameInfo) -> None:
    """Play with the terminal's keys, streamed to the light or (--preview) in the terminal."""
    brightness = 100 if getattr(args, "brightness", None) is None else args.brightness
    print(f"{name}: {info.controls} q quits.", flush=True)
    try:
        with keyboard.terminal() as read_keys:
            on_over = None if args.preview else print_score
            frames = game_frames(info, read_keys, on_over=on_over)
            if args.preview:
                await preview_stream(frames, info.fps)
                return
            light = Light(args.address, hf.WRITE_CHAR, hf.NOTIFY_CHAR)
            async with light:
                await display.stream(light, frames, info.fps, brightness)
    except keyboard.Quit:
        pass


def list_games() -> None:
    print("Games (`fairyctl play <name>`, or the web app's Games section):")
    for name, info in games.GAMES.items():
        print(f"  {name:8} {info.about}")


def print_score(play: engine.Play) -> None:
    print(f"Game over: {play.score} (best {play.best}). Any key plays again.", flush=True)


def game_frames(
    info: engine.GameInfo,
    read_keys: Callable[[], engine.Input],
    rng: random.Random | None = None,
    on_over: Callable[[engine.Play], None] | None = None,
) -> Iterator[curtain.Grid]:
    """A game's pictures, one a tick, played with the keys `read_keys` returns."""
    play = engine.Play(info, rng or random.Random())
    while True:
        was_over = play.over
        grid = play.tick(read_keys())
        if play.over and not was_over and on_over:
            on_over(play)
        yield grid


async def cmd_drawing(args: argparse.Namespace) -> None:
    if args.name is None:
        list_drawings()
        return
    art = find_drawing(args.name)
    if args.speed is None:
        args.speed = art.speed
    await show(args, art.grids())


def find_drawing(name: str) -> drawing.Drawing:
    """A drawing by name, from the private folder or the library, or from a file path."""
    for folder in (config.drawings_folder(), drawing.LIBRARY):
        path = folder / f"{name}.json"
        if path.is_file():
            return drawing.loads(path.read_text(encoding="utf-8"))
    path = Path(name).expanduser()
    if path.is_file():
        return drawing.loads(path.read_text(encoding="utf-8"))
    raise ValueError(f"no drawing {name!r}; run `fairyctl drawing` to list them")


def list_drawings() -> None:
    for title, folder in (
        ("Library", drawing.LIBRARY),
        (f"Private ({config.drawings_folder()})", config.drawings_folder()),
    ):
        names = drawing.load_folder(folder)
        print(f"{title}: {', '.join(names) if names else 'none'}")


async def cmd_advent(args: argparse.Namespace) -> None:
    """The wreath as a loop (or live), or today's calendar door to open with space."""
    today = args.date or date.today()
    if args.scene == "calendar":
        info = games.GAMES["advent"]
        info = dataclasses.replace(info, make=lambda _: advent.Calendar(today))
        await play_game(args, "calendar", info)
        return
    if args.live:
        frames = advent.wreath_live(lambda: today, random.Random())
        await stream_frames(args, "the wreath", frames, live.SCENES["wreath"].fps)
        return
    draw, speed = advent.SCENES[args.scene]
    if args.speed is None:
        args.speed = speed
    await show(args, draw(args.date or date.today()))


async def cmd_cycle(args: argparse.Namespace) -> None:
    """The weather for each place in turn, fetched fresh before every upload."""
    order, seconds = config.cycle_settings(args.config)
    if args.places:
        order = args.places.split(",")
    order = order or cycle.default_order(config.weather_places(args.config))
    seconds = args.seconds or seconds or cycle.SHOW_SECONDS
    places = {
        name: config.weather_place(args.config, None if name == cycle.HOME else name)
        for name in order
    }  # checks them all before starting

    async def show_place(name: str) -> str:
        place = places[name]
        now = await asyncio.to_thread(weather.fetch, place.latitude, place.longitude)
        frames = weather.frames(now, flag=place.flag, flag_behind=args.flag_behind)
        light = Light(args.address, hf.WRITE_CHAR, hf.NOTIFY_CHAR)  # quiet: no packet log
        async with light:
            await display.play_frames(light, frames, speed=args.speed)
            await asyncio.sleep(REPLY_WAIT)
        return summary(now)

    utf8_output()  # for the degree signs, also in a log file
    print(f"Showing {', '.join(order)}, {seconds:.0f} s each. Ctrl+C to stop.", flush=True)
    errors = (FetchError, BleakError, OSError, TimeoutError, display.MtuTooSmallError)
    await cycle.run(show_place, order, seconds, errors=errors)


def summary(now: weather.Weather) -> str:
    rain = max(now.rain_hours, default=0)
    return (
        f"{now.temperature:.0f}° (feels {now.feels_like:.0f}°), Beaufort {now.beaufort}, "
        f"{now.cloud_cover}% clouds, rain up to {rain}% in 10 h"
    )


async def cmd_tram(args: argparse.Namespace) -> None:
    departures = await asyncio.to_thread(tram.fetch, config.tram_stop(args.config))
    await show(args, [tram.picture(departures, datetime.now())])


async def cmd_dashboard(args: argparse.Namespace) -> None:
    """Weather and tram as an animation: the light switches between the two."""
    home = config.weather_place(args.config)
    now, departures = await asyncio.gather(
        asyncio.to_thread(weather.fetch, home.latitude, home.longitude),
        asyncio.to_thread(tram.fetch, config.tram_stop(args.config)),
    )
    weather_picture = weather.frames(now, flag=home.flag)[0]
    await show(args, [weather_picture, tram.picture(departures, datetime.now())])


async def show(args: argparse.Namespace, frames: Sequence[curtain.Grid]) -> None:
    """Show one picture, or animate several, on the light or (with --preview) in the terminal."""
    if args.preview:
        utf8_output()
        for frame in frames:
            print(render.preview(frame))
        return
    async with connect(args.address) as light:
        brightness = getattr(args, "brightness", None) or 100
        if len(frames) == 1:
            await display.show_picture(light, frames[0], brightness=brightness)
        else:
            await display.play_frames(light, frames, brightness, args.speed)
        await asyncio.sleep(REPLY_WAIT)


def utf8_output() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows pipes default to cp1252


async def cmd_app(args: argparse.Namespace) -> None:
    from fairyctl.app import server

    if args.build:
        server.build(args.build, args.since, args.previous_latest)
        print(f"Wrote the web app to {args.build}")
    else:
        server.serve(args.port, open_browser=not args.no_browser, since=args.since)


async def cmd_menu(args: argparse.Namespace) -> None:
    """The menu of live scenes, streamed and steered with the light's own remote."""
    from fairyctl.app.bridge import TOP

    home = home_point(args.config)

    def open_scene(name: str) -> tuple[live.Timeline, float]:
        timeline, pace, _ = stream_source(f"live/{name}", home)
        return timeline, pace

    favourites = [i.removeprefix("live/") for i in TOP if i.removeprefix("live/") in live.SCENES]
    cards = menu.strip({name: s.group for name, s in live.SCENES.items()}, favourites)
    clock = time.perf_counter
    the_menu = menu.Menu(cards, open_scene, clock(), corners=menu_corners(args))
    reader = remote.Reader()
    statuses: asyncio.Queue[protocol.Status] = asyncio.Queue()

    def on_note(data: bytes) -> None:
        status = protocol.parse_notification(data).status
        if status is not None:
            statuses.put_nowait(status)

    light = Light(args.address, hf.WRITE_CHAR, hf.NOTIFY_CHAR, on_notification=on_note)
    task: asyncio.Task | None = None

    async def restart() -> asyncio.Task:
        """Stream the menu afresh, at the brightness the reader expects."""
        nonlocal task
        await stop()
        reader.brightness = remote.HOME_BRIGHTNESS
        task = asyncio.create_task(
            display.play(light, lambda _: the_menu.at(clock()), 1.0, 1.0, remote.HOME_BRIGHTNESS)
        )
        return task

    async def stop() -> None:
        nonlocal task
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            task = None

    print("Streaming the menu. On the remote: brightness - and + step, the 4-way arrows")
    print("open the menu and pick. Ctrl+C to stop.", flush=True)
    async with light:
        await restart()
        while True:
            status = await statuses.get()
            pressed, action = remote.steer(the_menu, reader, status, clock())
            stamp = datetime.now().strftime("%H:%M:%S")
            print(f"{stamp}  {pressed or '-':10} ({status})", flush=True)
            if task is not None and task.done():
                task.result()  # the stream failed: say why
            if action == remote.STOP:
                await stop()
            elif action == remote.RESTART:
                await restart()  # our picture back
            elif action == remote.RESET:
                await light.send(remote.RESET_PACKET)  # the brightness back


def menu_corners(args: argparse.Namespace) -> menu.Corners:
    """The weather and the next tram for the corners, fetched in the background,
    if the config says where. The flags (or the menu's settings) switch them on."""
    corners = menu.Corners(show={WEATHER: args.weather_corner, TRAM: args.tram_corner})
    with contextlib.suppress(config.ConfigError):
        place = config.weather_place(args.config)
        corners.weather = Refreshing(
            lambda: weather.fetch(place.latitude, place.longitude), weather_live.REFRESH
        )
    with contextlib.suppress(config.ConfigError):
        stop = config.tram_stop(args.config)
        departures = Refreshing(lambda: tram.fetch(stop), 60.0)

        def next_tram() -> tuple[tram.Departure | None, datetime]:
            now = datetime.now()
            soon = tram.upcoming(departures() or [], now, 1)
            return (soon[0] if soon else None), now

        corners.tram = next_tram
    return corners


async def cmd_listen(args: argparse.Namespace) -> None:
    async with connect(args.address, print_timed_notification):
        print("Listening for notifications, Ctrl+C to stop.")
        if args.seconds:
            await asyncio.sleep(args.seconds)
        else:
            await asyncio.Event().wait()


async def cmd_raw(args: argparse.Namespace) -> None:
    packet = protocol.from_hex(" ".join(args.hex))
    if args.checksum:
        packet += bytes([protocol.checksum(packet)])
    if not args.yes and not confirm(f"Send {protocol.to_hex(packet)} to {args.address}?"):
        print("Not sent.")
        return
    await send_packets(args.address, packet)


def confirm(question: str) -> bool:
    if not sys.stdin.isatty():
        print("Refusing to send without a terminal to confirm; pass --yes.", file=sys.stderr)
        return False
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")


# Argument parsing ------------------------------------------------------------


def build_parser(default_address: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fairyctl", description="Control Hello Fairy Bluetooth LED lights."
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    light = argparse.ArgumentParser(add_help=False)
    light.add_argument(
        "-a",
        "--address",
        default=default_address,
        help=f"Bluetooth address of the light (default: ${ADDRESS_ENV}, "
        "then `address` in the config file)",
    )

    def add(name: str, func, summary: str, needs_light: bool = True) -> argparse.ArgumentParser:
        sub = commands.add_parser(name, help=summary, parents=[light] if needs_light else [])
        sub.set_defaults(func=func, needs_light=needs_light)
        return sub

    p = add("scan", cmd_scan, "list nearby Bluetooth devices (* = name contains 'fairy')", False)
    p.add_argument("-t", "--timeout", type=float, default=5.0, help="seconds (default: 5)")
    p.add_argument("--all", action="store_true", help="include devices without a name")

    add("info", cmd_info, "ask the light to describe itself (size, DIY support)")
    add("on", cmd_on, "turn the light on")
    add("off", cmd_off, "turn the light off")

    p = add("color", cmd_color, "set a colour by hue")
    p.add_argument("hue", type=int, help="0-359 (0 red, 120 green, 240 blue)")
    p.add_argument("-s", "--saturation", type=percent, default=100, help="percent (default: 100)")
    p.add_argument("-b", "--brightness", type=percent, default=100, help="percent (default: 100)")

    p = add("rgb", cmd_rgb, "set a colour from RGB values")
    for channel in ("red", "green", "blue"):
        p.add_argument(channel, type=int, help="0-255")
    p.add_argument("-b", "--brightness", type=percent, help="override brightness, percent")

    p = add("preset", cmd_preset, "start a built-in preset")
    p.add_argument("number", type=int, help=f"{hf.PRESET_MIN}-{hf.PRESET_MAX}")
    p.add_argument("-b", "--brightness", type=percent, default=100, help="percent (default: 100)")

    p = add("picture", cmd_picture, "show a test picture on a 20x20 curtain (asks first)")
    p.add_argument("pattern", choices=sorted(patterns.PATTERNS))
    p.add_argument(
        "-e",
        "--effect",
        choices=[effect.name.lower() for effect in curtain.Effect],
        default="still",
        metavar="EFFECT",
        help="still (default), up, down, left, right, blink, breathe, "
        "loop_up, loop_down, loop_left or loop_right",
    )
    p.add_argument("-b", "--brightness", type=percent, default=100, help="percent (default: 100)")
    p.add_argument("-s", "--speed", type=percent, default=100, help="effect speed, percent")
    p.add_argument("-y", "--yes", action="store_true", help="send without asking")

    p = add(
        "animation", cmd_animation, "play a two-picture animation on a 20x20 curtain (asks first)"
    )
    p.add_argument("pattern", choices=sorted(patterns.ANIMATIONS))
    p.add_argument("-n", "--frames", type=int, help="number of frames for `count` (default: 8)")
    p.add_argument("-b", "--brightness", type=percent, default=100, help="percent (default: 100)")
    p.add_argument(
        "-s", "--speed", type=percent, default=0, help="percent, lower is slower (default: 0)"
    )
    p.add_argument("-y", "--yes", action="store_true", help="send without asking")

    for name, func, summary in (
        ("weather", cmd_weather, "show the current weather (animated) on a 20x20 curtain"),
        ("tram", cmd_tram, "show the next departures on a 20x20 curtain"),
        ("dashboard", cmd_dashboard, "alternate between weather and departures"),
    ):
        p = add(name, func, summary)
        p.add_argument(
            "-p", "--preview", action="store_true", help="draw it in the terminal instead"
        )
        if name == "weather":
            p.add_argument(
                "--place",
                metavar="NAME",
                help="a place from [weather.places.NAME] in the config (default: [weather])",
            )
            p.add_argument(
                "--scenario",
                choices=sorted(SCENARIOS),
                metavar="NAME",
                help="made-up weather to try the scene with: " + ", ".join(sorted(SCENARIOS)),
            )
            p.add_argument("--flag", metavar="CODE", help="show this flag, e.g. nl")
            p.add_argument(
                "-l",
                "--live",
                action="store_true",
                help="stream it live, fetched afresh every 15 minutes, instead of a loop",
            )
            p.add_argument(
                "--flag-behind",
                action="store_true",
                help="let the clouds pass in front of the flag",
            )
        if name != "tram":
            p.add_argument(
                "-s",
                "--speed",
                type=percent,
                default=weather.SPEED if name == "weather" else 0,
                help="how fast the frames switch, percent, lower is slower (default: "
                + (f"{weather.SPEED})" if name == "weather" else "0)"),
            )

    p = add("ambient", cmd_ambient, "an ambient, generative loop on a 20x20 curtain")
    p.add_argument("scene", choices=list(ambient.SCENES), help="which loop to play")
    p.add_argument("-p", "--preview", action="store_true", help="draw it in the terminal instead")
    p.add_argument(
        "-b", "--brightness", type=percent, help="percent (default: per scene, mostly 100)"
    )
    p.add_argument(
        "-s",
        "--speed",
        type=percent,
        help="how fast the frames switch, percent (default: per scene)",
    )

    p = add("show", cmd_show, "upload any loop or picture by id, e.g. physics/vortex (no id: list)")
    p.add_argument("item", nargs="?", help="an id such as quantum/kerr or holiday/dance")
    p.add_argument("-p", "--preview", action="store_true", help="draw it in the terminal instead")
    p.add_argument(
        "-b", "--brightness", type=percent, help="percent (default: per item, mostly 100)"
    )
    p.add_argument(
        "-s",
        "--speed",
        type=percent,
        help="how fast the frames switch, percent (default: per item)",
    )

    p = add("menu", cmd_menu, "stream the menu of live scenes, steered with the light's remote")
    p.add_argument("--weather-corner", action="store_true", help="the weather in a corner")
    p.add_argument("--tram-corner", action="store_true", help="the next tram in a corner")

    p = add("stream", cmd_stream, "play a live scene or loop frame by frame (no id: list)")
    p.add_argument("item", nargs="?", help="an id such as live/pond or ambient/fire")
    p.add_argument(
        "-s",
        "--speed",
        type=positive,
        default=1.0,
        help="how fast the scene runs, 1 is its own pace (default: 1); the frame rate "
        "follows the light",
    )
    p.add_argument("--seconds", type=float, help="stop after this long (default: until Ctrl+C)")
    p.add_argument(
        "-k",
        "--knob",
        action="append",
        metavar="NAME=VALUE",
        help="turn one of a live scene's knobs, e.g. temperature=2.27 (repeatable; "
        "`fairyctl stream` lists them)",
    )
    p.add_argument(
        "-b", "--brightness", type=percent, help="percent (default: per item, mostly 100)"
    )
    p.add_argument("-p", "--preview", action="store_true", help="play it in the terminal instead")

    p = add("play", cmd_play, "play a game with the arrow keys, live on the light (no name: list)")
    p.add_argument("game", nargs="?", choices=list(games.GAMES), help="which game")
    p.add_argument("-b", "--brightness", type=percent, help="percent (default: 100)")
    p.add_argument("-p", "--preview", action="store_true", help="play it in the terminal instead")

    p = add("drawing", cmd_drawing, "show a drawing from the web app's editor (no name: list)")
    p.add_argument("name", nargs="?", help="a drawing's file name, or the path to a .json file")
    p.add_argument("-p", "--preview", action="store_true", help="draw it in the terminal instead")
    p.add_argument("-b", "--brightness", type=percent, help="percent (default: 100)")
    p.add_argument(
        "-s", "--speed", type=percent, help="how fast the frames switch (default: the drawing's)"
    )

    p = add("advent", cmd_advent, "an Advent wreath or calendar for today on a 20x20 curtain")
    p.add_argument(
        "scene",
        nargs="?",
        default="wreath",
        choices=list(advent.SCENES),
        help="wreath: a candle more each Advent Sunday; calendar: today's door, which "
        "space opens (default: wreath)",
    )
    p.add_argument("-l", "--live", action="store_true", help="stream the wreath live")
    p.add_argument(
        "-d", "--date", type=date.fromisoformat, help="pretend it is this day, YYYY-MM-DD"
    )
    p.add_argument("-p", "--preview", action="store_true", help="draw it in the terminal instead")
    p.add_argument(
        "-s",
        "--speed",
        type=percent,
        help="how fast the frames switch, percent (default: per scene)",
    )

    p = add("holiday", cmd_holiday, "an animated Christmas tree or snowman on a 20x20 curtain")
    p.add_argument(
        "scene",
        nargs="?",
        default="tree",
        choices=list(holiday.SCENES),
        help="tree, then ever wilder: sway, hop, dance, rave; or snowman (default: tree)",
    )
    p.add_argument("-p", "--preview", action="store_true", help="draw it in the terminal instead")
    p.add_argument(
        "-s",
        "--speed",
        type=percent,
        help="how fast the frames switch, percent (default: per scene)",
    )

    p = add("cycle", cmd_cycle, "show the weather for each place in turn, until stopped")
    p.add_argument(
        "--places", metavar="A,B", help="order of places, `home` for [weather] (default: config)"
    )
    p.add_argument(
        "--seconds",
        type=float,
        help=f"per place, after loading (default: {cycle.SHOW_SECONDS:.0f})",
    )
    p.add_argument("--flag-behind", action="store_true", help="let clouds pass in front of flags")
    p.add_argument(
        "-s", "--speed", type=percent, default=weather.SPEED, help="animation speed, percent"
    )

    p = add("app", cmd_app, "open the browser dashboard (Web Bluetooth, Chrome or Edge)", False)
    p.add_argument("--port", type=int, default=8765, help="localhost port (default: 8765)")
    p.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    p.add_argument("--build", type=Path, metavar="DIR", help="write the static site to DIR instead")
    p.add_argument(
        "--since",
        default="",
        metavar="REF",
        help="show what was added since this git ref in a Latest section (e.g. origin/main)",
    )
    p.add_argument(
        "--previous-latest",
        type=Path,
        metavar="FILE",
        help="the last build's latest.json, kept if nothing was added since REF",
    )

    p = add("demo", cmd_demo, "cycle through some colours")
    p.add_argument("-i", "--interval", type=float, default=0.7, help="seconds between steps")

    p = add("listen", cmd_listen, "print notifications from the light")
    p.add_argument("-s", "--seconds", type=float, default=0, help="stop after N seconds")

    p = add("raw", cmd_raw, "send raw hex bytes (asks for confirmation)")
    p.add_argument("hex", nargs="+", help="bytes, e.g. aa 02 01 01 ae")
    p.add_argument("-c", "--checksum", action="store_true", help="append the checksum byte")
    p.add_argument("-y", "--yes", action="store_true", help="send without asking")

    return parser


def default_address(settings: dict | None = None) -> str | None:
    """The light address from $FAIRYCTL_ADDRESS, or else from the config file."""
    if settings is None:
        settings = config.load_config()
    return os.environ.get(ADDRESS_ENV) or config.light_address(settings)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        settings = config.load_config()
        address = default_address(settings)
    except config.ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2
    parser = build_parser(address)
    args = parser.parse_args(argv)
    args.config = settings
    listing = (
        (args.command == "drawing" and args.name is None)
        or (args.command in ("show", "stream") and args.item is None)
        or (args.command == "play" and args.game is None)
    )
    if (
        args.needs_light
        and not args.address
        and not getattr(args, "preview", False)
        and not listing
    ):
        parser.error(
            f"no light address: pass --address, set {ADDRESS_ENV}, or set `address` "
            f"in {config.config_path()} (see `scan`)"
        )
    try:
        asyncio.run(args.func(args))
    except ValueError as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        return 130
    except display.MtuTooSmallError as exc:
        print(exc, file=sys.stderr)
        return 1
    except config.ConfigError as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        return 2
    except FetchError as exc:
        print(f"Could not fetch data: {exc}", file=sys.stderr)
        return 1
    except (BleakError, OSError, TimeoutError, LookupError) as exc:
        print(f"Bluetooth error: {describe_error(exc)}", file=sys.stderr)
        return 1
    return 0


def describe_error(exc: BaseException) -> str:
    if isinstance(exc, TimeoutError):
        return "timed out connecting. Is the light on, in range, and not connected to the app?"
    if isinstance(exc, BleakDeviceNotFoundError):
        return (
            "light not found. It stops advertising while the phone app is connected, "
            "so close the app or turn off the phone's Bluetooth."
        )
    message = str(exc)
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
