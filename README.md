# fairyctl

[![CI](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml/badge.svg)](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml)

Control and automate Hello Fairy Bluetooth LED lights from Python, the command line
or a phone. Built around a 20×20 curtain light: pictures, animations, live data and
real physics simulations, on 400 pixels.

![The web app's live scenes](docs/app.png)

## Try it on your light in a minute

No install: the web app runs in the browser and talks to the light over Bluetooth.

1. Switch the light on, and **close the Hello Fairy app** on your phone (or turn the
   phone's Bluetooth off). The light can only talk to one device at a time.
2. Open **[the web app](https://andreasscheicher.github.io/fairyctl/)** in Chrome or
   Edge, on Android, Windows, macOS or Linux. iPhones can't use Web Bluetooth, but
   the previews work there.
3. Press **Connect** and pick your light (its name starts with "Hello Fairy"). Not
   listed? Try **All devices**.
4. Tap any scene and press **Stream to light** (live scenes) or **Send to light**
   (loops). Starting another one stops the first.

Everything is tested on a 20×20 curtain. Other Hello Fairy lights should take power,
colour and the presets in the **Colour** section. For the command line and Python,
see [Install](#install).

## What it can do

The light can show two kinds of things, and fairyctl does both:

|                 | **Loops**                                   | **Live scenes**                                |
|-----------------|---------------------------------------------|------------------------------------------------|
| How             | Uploaded once; the light plays them itself  | Drawn frame by frame and streamed to the light |
| Length          | Up to 8 frames, round and round             | Endless, never the same twice                  |
| Needs           | Nothing once sent: close the app            | The computer or phone stays connected          |
| Command         | `fairyctl show physics/vortex`              | `fairyctl stream live/pendulum`                |
| In the web app  | **Loops**                                   | **Live**                                       |

- **53 loops**: weather for any place (from Open-Meteo) and 19 made-up weathers,
  ambient scenes (fire, digital rain, aurora, aquarium, ...), physics (Lorenz
  attractor, black hole, vortex street, double slit), quantum mechanics (Grover's
  search, Schrödinger cat states, Kerr revivals, entangling qubits), a Christmas tree
  and snowman, an Advent wreath and calendar that follow the date (the calendar's
  door opens live with space), and drawings.
  Plus tram departures from live data.
- **126 live scenes**, each a real simulation or real data: the Earth turning, its
  night side with city lights right now, and the Earth with real data on a spinning
  globe (or a flat map, turned and tilted as you like): the whole world's weather
  from yesterday to tomorrow (clouds, rain, temperature, winds and the jet stream, as
  layers to switch on and off), the clouds right now, the ocean currents, Starlink,
  the space stations and GPS where they are, the last month's earthquakes, every
  nuclear explosion since 1945, the major wars since 1914, the world warming band by
  band since 1880 (NASA's measurements); the live weather, the Moon tonight, the
  space station overhead, the planets today and each one turning, the Milky Way
  from above, today's daylight, the tide, chaotic
  double pendulums, a magnet's phase transition, Turing patterns, a pendulum wave,
  standing waves, Chladni figures, the Doppler effect and the sound barrier,
  Kepler's equal areas, an ideal gas finding the Maxwell–Boltzmann curve, total
  internal reflection, a rainbow in a raindrop, a lens, radioactive decay, a fission chain reaction, the Schrödinger
  equation, hydrogen's orbitals, quantum algorithms (Grover, Shor factoring 15, a
  quantum walk, Bernstein–Vazirani, teleportation), Fourier epicycles, fractals
  (Mandelbrot, Julia, Newton, the chaos game, the Burning Ship, Lyapunov, Apollonian
  gaskets, Barnsley's fern), the road to chaos, strange attractors, L-systems,
  cellular automata, Langton's ant, Ulam's spiral, a Fourier series, a Galton board,
  Monte Carlo pi, Hilbert's and Peano's curves, a tesseract, the sieve of Eratosthenes, Collatz,
  Pascal mod n, Pythagoras by rearrangement, sorting algorithms, maze search (BFS
  and A*), Dijkstra across country, Bresenham's lines, a hash table, a Bloom
  filter, a binary adder, busy beaver Turing machines, boids, the Towers of Hanoi,
  engines in cross-section (four-stroke, diesel, two-stroke, Wankel, inline four,
  radial, boxer, V-twin, jet, Stirling, steam, a rocket nozzle), an epidemic and herd immunity,
  predators and prey, DNA replication, mechanisms (planetary gears, a clock's
  escapement, a Geneva drive, Peaucellier's and Jansen's linkages, a generator, a motor, a differential), a
  growing snowflake, a Christmas countdown and snow on a Christmas village.
- **6 games**, played live on the curtain: snake, falling blocks, a platformer
  through an endless generated land, invaders, bricks and pong. Arrow keys on a laptop, a touch
  pad on a phone, or a gamepad ([below](#games)).
- **A web app** for phone and laptop, with no install and no server: previews of
  everything, a pixel editor for your own drawings (kept in your browser), colours
  and presets.
- **The basics**: power, colour, the light's 58 built-in presets, and raw packets for
  experiments.
- **A Python library** with the protocol worked out from captures
  ([docs/protocol.md](docs/protocol.md)), tested without hardware.

[docs/scenes.md](docs/scenes.md) describes every scene and what it shows.
Tested on one 20×20 curtain; other Hello Fairy lights should take power, colour and
presets. The light's status notifications aren't decoded yet.

## Install

You need Python 3.11+ and a computer with Bluetooth LE. (The web app needs neither.)

```sh
git clone https://github.com/AndreasScheicher/fairyctl.git
cd fairyctl
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # then run it as: python -m fairyctl ...
# or, for development:
pip install -e ".[dev]"            # also installs a `fairyctl` command
```

## Usage

Find your light. Devices with "fairy" in their name are marked `*`:

```sh
fairyctl scan
```

Save its address in `~/.config/fairyctl/config.toml` so you don't have to pass
`--address` every time:

```toml
address = "AA:BB:CC:DD:EE:FF"
```

The `FAIRYCTL_ADDRESS` environment variable works too, and takes priority over
the file. `FAIRYCTL_CONFIG` points fairyctl at a different config file.

Then:

| Command                          | What it does                                              |
|----------------------------------|-----------------------------------------------------------|
| `fairyctl show`                  | List every loop; `fairyctl show quantum/kerr` uploads one |
| `fairyctl stream`                | List the live scenes; `fairyctl stream live/earth` plays one |
| `fairyctl play`                  | List the games; `fairyctl play snake` plays one live      |
| `fairyctl weather`               | Current weather with an animated sky; `--live` streams it |
| `fairyctl cycle`                 | Weather for each place in turn, until stopped             |
| `fairyctl tram`                  | Minutes to the next departures at your stop               |
| `fairyctl dashboard`             | The light alternates between weather and tram             |
| `fairyctl ambient matrix`        | Fire, digital rain, physics and quantum loops             |
| `fairyctl holiday dance`         | An animated Christmas tree or snowman                     |
| `fairyctl advent calendar`       | Today's calendar door (space opens it), or the wreath     |
| `fairyctl drawing wink`          | Show a drawing from the library or your own               |
| `fairyctl app`                   | The web app on localhost                                  |
| `fairyctl on` / `off`            | Power on or off                                           |
| `fairyctl color 240 -s 80 -b 50` | Hue 0–359, saturation and brightness in percent           |
| `fairyctl rgb 255 120 0`         | Colour from RGB, optional `-b` brightness                 |
| `fairyctl preset 3 -b 70`        | Built-in preset 1–58                                      |
| `fairyctl info`                  | Ask the light for its size and DIY support                |
| `fairyctl picture rainbow`       | Show a test picture                                       |
| `fairyctl animation heartbeat`   | Two-picture test animation                                |
| `fairyctl demo`                  | Cycle through some colours                                |
| `fairyctl listen -s 30`          | Print notifications from the light                        |
| `fairyctl raw aa 02 01 01 -c`    | Send raw bytes (`-c` appends the checksum)                |

`--preview` draws a scene in the terminal instead, without a light. `-b` sets the
brightness and `-s` the speed of a loop or stream (for a stream, 1 is the scene's own
pace, and the frame rate follows the light); streams also take `--seconds`.
Commands print the bytes they send (`->`) and the replies they get back (`<-`).
`raw` and `picture` ask for confirmation before sending unless you pass `--yes`.
Run `fairyctl <command> --help` for all options.

## Weather, departures and your home

`weather`, `tram`, `dashboard` and `cycle` need a section in the config file, and the
day-night map blinks at your home if there is one:

```toml
[weather]
latitude = 52.37   # two decimals is plenty
longitude = 4.90
flag = "nl"        # optional: at, br, fr, is, it or nl, in fairyctl/flags.py

[weather.places.rome]   # any number of these, for `fairyctl weather --place rome`
latitude = 41.90
longitude = 12.50
flag = "it"

[tram]
stop = "30001234"   # OVapi timing point code
```

`http://v0.ovapi.nl/tpc/<code>` shows the departures for a timing point code, so
you can check a code before using it. For HTM stops, `3200` followed by the stop
number from htm.nl's departure page worked. OVapi's HTTPS certificate doesn't match
its host name, so fairyctl fetches it over plain HTTP; it's public timetable data.

`fairyctl cycle` shows the weather for each place in turn until you stop it with
Ctrl+C. Every turn fetches the weather again, uploads it (about 16 s) and leaves it
up for 150 s. Home comes back between the other places (home, rome, home, oslo, ...),
so home is never more than about five minutes old, and with three other places a
round takes about 16 minutes, close to how often Open-Meteo updates. A place that
fails to load or upload is logged and skipped. Set the order and time in the config:

```toml
[cycle]
places = ["home", "rome", "home", "oslo"]   # default: home before every other place
seconds = 150
```

To keep it running without a terminal window on Windows, start it hidden and
logging to a file:

```powershell
Start-Process fairyctl -ArgumentList cycle -WindowStyle Hidden -RedirectStandardOutput $HOME\fairyctl-cycle.log
```

## In the browser, on a phone or laptop

The [web app](https://andreasscheicher.github.io/fairyctl/) has these sections:

- **Latest**: what the last update added or reworked, when it touched any scenes. The
  page opens here, or on Top if there's nothing new.
- **Top**: a first look at the best live scenes and loops.
- **Live**: every live scene, running in the page. **Stream to light** sends it frame
  by frame, at the pace the light keeps up with, until you press **Stop** or start
  something else; the page has to stay open and in front meanwhile. Each scene
  comes with a few lines on the science or history behind it, and ten have
  **knobs** to turn while they run: the Ising model's temperature, how hard the
  Lorenz system is driven, how many in the town are vaccinated, the boids' three
  rules ([docs/scenes.md](docs/scenes.md#knobs) lists them).
- **Games**: the games, playable in the page or on the light (below).
- **Draw**: a pixel editor for your own pictures and loops (below).
- **Loops**: every loop with a moving preview. Pick one, set brightness and speed, and
  send it; the light plays it on its own from then on. The Weather group fetches the
  live weather for your location or coordinates you type.
- **Colour**: one colour or one of the built-in presets.

Latest comes from the Pages build: `fairyctl app --build DIR --since REF` compares
the scenes with those at a git ref (the commit before the push), counts those
given a new date in `REVISED` (in `fairyctl/app/server.py`) as new too, and keeps the
previous list (`--previous-latest`) while a push adds nothing. `fairyctl app --since
origin/main` previews it locally with what you haven't pushed yet.

The page runs fairyctl's own Python in the browser ([Pyodide](https://pyodide.org))
and talks to the light directly over
[Web Bluetooth](https://developer.mozilla.org/en-US/docs/Web/API/Web_Bluetooth_API),
so there's no server between the phone and the light.

- **Laptop:** `fairyctl app` serves it on `http://localhost:8765` and opens it.
- **Phone:** open the copy on GitHub Pages (published by `.github/workflows/pages.yml`),
  then *Add to Home screen* to use it like an app.

Web Bluetooth needs Chrome or Edge (Android, Windows, macOS, Linux) and an https
page or localhost. iPhone browsers don't support it; the previews still work there.
The live weather uses Open-Meteo with your phone's location or coordinates you
type, remembered only in that browser (the day-night map uses the same place as
home). The tram isn't in the app, because OVapi has no working https.

## Games

Games are streamed like the live scenes: they run on the computer or phone, and only
the pixels that change go to the light, mostly one small packet a tick.

| Game     | How to play                                                                |
|----------|----------------------------------------------------------------------------|
| `snake`  | Eat the apples and grow; don't bite yourself. The edges wrap round.        |
| `blocks` | Falling shapes: fill a row to clear it. Up or A turns, B drops.            |
| `leap`   | Run and jump in daylight through an endless land; land on the crawlers.    |
| `invaders` | Shoot the marching aliens before they land; hide behind the shields.     |
| `bricks` | Bounce the ball off the paddle to break the wall.                          |
| `pong`   | Against the computer, first to 7.                                          |

- **Web app, laptop:** the arrow keys or WASD; A is Space or Z, B is X. A gamepad
  works too. **Play here** plays in the page; **Play on the light** streams it.
- **Web app, phone:** while you play, the game fills the screen, and each game
  steers the way it suits a finger. Swipe anywhere to turn the snake. In blocks,
  bricks, invaders and pong, drag anywhere below the screen: the piece, paddle or
  cannon moves a pixel for each pixel's width your finger moves; a tap turns a shape
  or launches the ball, a flick down drops a shape, and invaders fires while your
  finger is down. Leap gets a d-pad and A and B (turn the phone sideways for them
  on both sides). The screen stays on while you play.
- **Command line:** `fairyctl play leap` streams to the light; `--preview` plays in the
  terminal. On Windows it reads the keys really held down, while the terminal you
  started it from is in front. Other terminals only report key repeats, never a key
  being let go, so there a key counts as held once its repeats start, about half a
  second in.

A game is a class with `step(keys)` and `draw()` (see `fairyctl/games/engine.py`), so a
new one is a file in `fairyctl/games/` and a line in its `GAMES`.

## Drawings

The app's **Draw** section is a pixel editor for the curtain: pen, eraser, fill, colour
picker, mirror and undo, up to 8 frames with onion skin, and a play button. The
palette only has colours a pixel can really show (180 hues, white and off), so what
you draw is what the light shows.

Your drawings are private by default:

| What                       | Where it goes                                            |
|----------------------------|----------------------------------------------------------|
| **Save**                   | This browser only. Nothing leaves the device.            |
| **Export** / **Import file** | A `.json` file, to back up or move to another device.  |
| **Share link**             | The drawing rides in the link after `#`, which browsers never send to a server. |
| **Suggest for the library**| Opens a pre-filled GitHub issue. Nothing is sent until you submit it there, and then it's public under your GitHub account. |

A drawing is readable JSON: a palette of letters and 20 rows of 20 letters per
frame (see [fairyctl/drawing.py](fairyctl/drawing.py)). The library in
[fairyctl/drawings/](fairyctl/drawings/) shows up in the app for everyone, and on
the command line:

```sh
fairyctl drawing               # list the library and your private drawings
fairyctl drawing wink          # show one; --preview draws it in the terminal
fairyctl drawing ~/heart.json  # or any exported file
```

Private drawings for the CLI go in `~/.config/fairyctl/drawings/`; they never enter
the repo. To accept a suggested drawing, check the issue, then run
`python scripts/add_drawing.py <issue number>` and commit the new file.

## Using it from Python

```python
import asyncio

from fairyctl import display, patterns
from fairyctl.device import Light
from fairyctl.drivers import hello_fairy as hf
from fairyctl.scenes import live


async def main():
    async with Light("AA:BB:CC:DD:EE:FF", hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
        await light.send(hf.color(hue=30, saturation=600, brightness=800))

        # Curtain lights: a picture is grid[y][x] of (r, g, b), 20x20.
        await display.show_picture(light, patterns.rainbow())
        await display.play_animation(light, *patterns.heartbeat())

        # Or stream a live scene: here 30 s of mandelbrot at its own pace, with as
        # many frames as the light can take.
        scene = live.SCENES["mandelbrot"]
        await display.play(light, live.timeline("mandelbrot"), scene.fps, seconds=30)


asyncio.run(main())
```

## Project layout

```
fairyctl/
  protocol.py              framing, checksums, notification parsing (no Bluetooth)
  device.py                scanning and connections via bleak
  drivers/
    hello_fairy.py         UUIDs, power, colour, presets, info request
    hello_fairy_curtain.py curtain pictures and animations (DIY mode)
  display.py               show pictures, animations and streams on a connected curtain
  streaming.py             which pixels each streamed frame sends, and the pace
  render.py                draw text and pixel art on 20x20 pictures, terminal preview
  flags.py                 5x3 country flags
  scenes/                  every scene: weather, tram, holiday, advent, ambient,
                           physics, quantum, and the live ones (live.py, simulations,
                           wavefunction, daynight)
  web.py                   fetch JSON from web APIs
  cycle.py                 the outer loop: places in turn, fresh weather each time
  catalog.py               every loop in one list, by id
  drawing.py               the drawing format (from the web app's editor)
  drawings/                the drawings library
  games/                   the games, their engine, and keys from a terminal
  app/                     the browser dashboard (Pyodide + Web Bluetooth)
  patterns.py              test pictures and animations for 20x20 curtains
  config.py                reads ~/.config/fairyctl/config.toml
  cli.py                   the fairyctl command
tests/                     pytest suite, runs without hardware
docs/protocol.md           protocol notes: what's confirmed on hardware, and how
docs/scenes.md             every scene and what it shows
```

## Development

```sh
pip install -e ".[dev]"
pytest
ruff check . && ruff format --check .
```

## Roadmap

1. Play around on a laptop
2. Clean library with tests and CI ← *we are here*
3. Always-on automation on a Raspberry Pi
4. Showcase docs

## License

MIT
