# fairyctl

[![CI](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml/badge.svg)](https://github.com/AndreasScheicher/fairyctl/actions/workflows/ci.yml)

Control and automate Hello Fairy Bluetooth LED lights from Python.

> **Early days.** Power, colour and preset commands are tested on real lights.
> Status notifications aren't decoded yet. See [docs/protocol.md](docs/protocol.md).

## Install

You need Python 3.11+ and a computer with Bluetooth LE.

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

| Command                          | What it does                                    |
|----------------------------------|-------------------------------------------------|
| `fairyctl info`                  | Ask the light for its size and DIY support      |
| `fairyctl picture rainbow`       | Show a test picture on a 20×20 curtain          |
| `fairyctl animation heartbeat`   | Two-picture animation, played by the light      |
| `fairyctl weather`               | Current weather with an animated icon           |
| `fairyctl tram`                  | Minutes to the next departures at your stop     |
| `fairyctl dashboard`             | The light alternates between weather and tram   |
| `fairyctl cycle`                 | Weather for each place in turn, until stopped   |
| `fairyctl holiday dance`         | An animated Christmas tree or snowman           |
| `fairyctl ambient matrix`        | Digital rain, fire, Lorenz and other loops      |
| `fairyctl advent calendar`       | Advent wreath or calendar for today             |
| `fairyctl stream live/pond`      | Play a scene live, frame by frame, endlessly    |
| `fairyctl on` / `off`            | Power on or off                                 |
| `fairyctl color 240 -s 80 -b 50` | Hue 0–359, saturation and brightness in percent |
| `fairyctl rgb 255 120 0`         | Colour from RGB, optional `-b` brightness       |
| `fairyctl preset 3 -b 70`        | Built-in preset 1–58                            |
| `fairyctl demo`                  | Cycle through some colours                      |
| `fairyctl app`                   | Browser dashboard to pick and send pictures     |
| `fairyctl drawing wink`          | Show a drawing from the library or your own     |
| `fairyctl listen -s 30`          | Print notifications from the light              |
| `fairyctl raw aa 02 01 01 -c`    | Send raw bytes (`-c` appends the checksum)      |

Every command prints the bytes it sends (`->`) and the replies it gets back
(`<-`). `raw` and `picture` ask for confirmation before sending unless you pass
`--yes`. `picture` takes `orientation` or `rainbow`, plus an optional
`--effect` such as `blink` or `loop_left`.
Run `fairyctl <command> --help` for all options.

## Weather and departures

`weather`, `tram` and `dashboard` draw live data on a 20×20 curtain. Add `--preview`
to see the picture in your terminal instead, without a light.

- **weather**: the sky on top, the next ten hours under it, the numbers at the
  bottom. Everything above the numbers moves:
  - clouds across the sky, more and bigger as the cloud cover rises: a few small
    puffs, scattered clouds, a broken cloud bank, or a thick overcast layer. In a
    clear sky or behind thin clouds, a quarter of the sun in the top-left corner with
    turning rays, or at night the moon in its current phase (the shadow side in deep
    blue) and twinkling stars
  - the next ten hours, starting with now on the left. If rain or snow is forecast,
    every other column is an hour with drops falling in it, longer for a higher
    chance: one pixel up to 25%, two up to 50%, three up to 75%, four above. Snow
    falls half as fast, as flakes. Lightning flashes during a storm. Without rain or
    snow, these rows show the temperature as a snake that crawls to the right: higher
    when it gets warmer, in the colour of each hour's temperature
  - it is an eight-frame loop (the most the light plays) that runs straight back into
    its start, at animation speed 75 (`--speed` changes it)
  - the wind shows in how fast the clouds drift, as a pattern that repeats every
    eight pixels: still when it is calm, then one, two or three pixels per frame
    from Beaufort 1, 4 and 7
  - below, the temperature and the feels-like temperature, both in big digits.
    Each degree has its own colour, from violet at -10 °C through blue, green and
    yellow to red and pink at 35 °C
  - `--place NAME` shows the weather somewhere else from the config file, with a
    small flag in the top-right corner if the place has one. `--flag-behind` lets the
    clouds pass in front of it, except in the two frames where they cover it least
  - `--scenario NAME` shows made-up weather instead, to try out snow, a
    thunderstorm, fog, a gale, moon phases and more (`fairyctl weather --help` lists
    them). `--flag CODE` adds a flag
- **cycle**: shows the weather for each place in turn, until you stop it with
  Ctrl+C. Every turn fetches the weather again, uploads it (about 16 s) and leaves
  it up for 150 s. Home comes back between the other places: home, rome, home,
  oslo, and so on. So uploading takes about a tenth of the time, home is never more
  than about five minutes old, and with three other places a round takes about
  16 minutes, close to how often Open-Meteo updates (every 15). A place that fails to
  load or upload is logged and skipped. Set the order and time in the config:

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
- **ambient**: loops that need no data or config: `fire`, `flames` (a heat
  simulation: each pixel takes the heat from below, drifts sideways and cools at
  random), `matrix` (green digital rain), `plasma`,
  `tunnel`, `spiral`, `aurora`, `aquarium` and `life` (Conway's Game of Life,
  seeded with oscillators that repeat every 8 generations). And some physics:
  `lorenz` (the Lorenz attractor turning, coloured by depth), `blackhole` (the
  glowing ring of a black hole's shadow with an orbiting hot spot), `vortex` (a
  von Kármán vortex street behind a cylinder), `ripples` (two-source
  interference) and `doubleslit` (a wave equation simulation of the double slit
  experiment, with the fringes on a screen). And some quantum mechanics, each
  computed from the real equations: `grover` (Grover's search on four qubits,
  amplitude by amplitude), `cat` (the Wigner function of a Schrödinger cat state,
  negative fringes in blue), `kerr` (a coherent state splitting into cat states
  under the Kerr effect and reviving), `revival` (a wave packet in a box coming
  back as copies of itself, colour showing phase) and `entangle` (two qubits on
  Bloch spheres losing and regaining their Bloch vectors as they entangle). Each
  has its own speed and brightness; `-s` and `-b` override them.
- **stream**: plays frames live from the computer, sending only the pixels that
  change, so a scene can run as long as you like instead of looping 8 frames.
  `fairyctl stream` lists everything; any item above works (`ambient/fire`), and
  `live/...` scenes never repeat: `life` (Game of Life on a wrapping board, cells
  ageing from white through cyan to red, with fresh cells dropping in when it goes
  stale), `lorenz` (one point tracing the attractor live with a long tail, both
  wings side by side), `flames` (the heat simulation with a wandering wind),
  `matrix` (rain that respawns at new speeds), `pond` (raindrops on a still pond,
  simulated with the wave equation: rings spread and run out of the picture, and
  cross when two drops fall close together), `earth` (the Earth turning eastwards
  as seen from the Sun, equator across the middle, with oceans, land, deserts and ice
  from [Natural Earth](https://www.naturalearthdata.com/)'s public-domain map),
  `aurora` (a green curtain drifting over a snowy hill, with substorms now and
  then: racing rays, a pink lower edge and dancing violet, red and blue tops) and
  `aquarium` (four fish wandering on their own through blue water). `daynight`
  shows where on Earth it is day and night right now: a world map lit by the real
  Sun, with the twilight band, the point where the Sun is overhead, the local time,
  and your home from `[weather]` in the config blinking (the clock is yellow while
  the Sun is up there, blue after dark). `daylapse` runs the same map through a
  whole day in 24 seconds. `schrodinger` solves the Schrödinger equation live: a
  quantum particle in a box with a random landscape of hills and wells, coloured by
  the phase of its wavefunction. It bounces off hills higher than its energy (their
  outlines show white), tunnels, and interferes with its own reflections; once it
  has spread through the box, a measurement finds it somewhere (a white flash, with
  probability |ψ|²) and it starts again from there. `tunnelling` is the same
  equation in one dimension, drawn as a graph: position across, |ψ| as the height
  of each column and the phase as its colour, with one or two barriers as white
  walls. You see the wave reach into a wall and partly come out the other side, and
  the tall and short columns where it interferes with its own reflection. More
  physics: `pendulum` (three double pendulums started a thousandth of a radian
  apart: white while together, they part into red, green and blue within seconds:
  chaos), `ising` (the Ising model of a magnet, swept up and down through its
  critical temperature: big domains when cold, domains of every size near 2.27,
  noise when hot), `turing` (Gray-Scott reaction-diffusion growing spots that
  divide, worms, coral and mazes, the mechanism Turing proposed for animal
  markings) and `brownian` (a heavy grain jostled into a random walk by a gas of
  light molecules, as Einstein explained in 1905). `--fps` sets
  the pace, `--seconds` a time limit, and `--preview` plays it in the terminal.
- **advent**: an Advent wreath that lights one more candle each Advent Sunday,
  with flickering flames, or an Advent calendar that opens today's door to a small
  surprise, with a light for each door opened so far. `--date 2026-12-24` previews
  any day. They need no config.
- **holiday**: a Christmas tree and a snowman, drawn in the Hello Fairy app and
  animated here, with snow falling behind them. The tree scenes get wilder in turn:
  `tree` (twinkling lights), `sway`, `hop`, `dance` and `rave`. `snowman` blinks.
  Each has its own speed; `--speed` overrides it
- **tram**: the line badge and minutes to the next departure, plus the two after it.
  Data from [OVapi](https://v0.ovapi.nl), the Dutch open public transport feed.
  OVapi's HTTPS certificate doesn't match its host name, so fairyctl fetches it over
  plain HTTP. It's public timetable data.

Both need a section in the config file:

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
number from htm.nl's departure page worked.

## In the browser, on a phone or laptop

`fairyctl app` opens a dashboard in your browser: every picture, animation and
scene as a live preview, plus colour, presets and power. Pick one, set brightness
and speed, and send it. The page runs fairyctl's own Python in the browser
([Pyodide](https://pyodide.org)) and talks to the light directly over
[Web Bluetooth](https://developer.mozilla.org/en-US/docs/Web/API/Web_Bluetooth_API),
so there's no server between the phone and the light.

- **Laptop:** `fairyctl app` serves it on `http://localhost:8765` and opens it.
- **Phone:** open the copy on GitHub Pages (published by `.github/workflows/pages.yml`),
  then *Add to Home screen* to use it like an app.

Web Bluetooth needs Chrome or Edge (Android, Windows, macOS, Linux) and an https
page or localhost. iPhone browsers don't support it; the previews still work there.
The live weather uses Open-Meteo with your phone's location or coordinates you
type, remembered only in that browser. The tram isn't in the app, because OVapi has
no working https.

## Drawings

The app's **Draw** tab is a pixel editor for the curtain: pen, eraser, fill, colour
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


async def main():
    async with Light("AA:BB:CC:DD:EE:FF", hf.WRITE_CHAR, hf.NOTIFY_CHAR) as light:
        await light.send(hf.color(hue=30, saturation=600, brightness=800))

        # Curtain lights: a picture is grid[y][x] of (r, g, b), 20x20.
        await display.show_picture(light, patterns.rainbow())
        await display.play_animation(light, *patterns.heartbeat())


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
  display.py               show pictures and animations on a connected curtain
  render.py                draw text and pixel art on 20x20 pictures, terminal preview
  flags.py                 5x3 country flags
  scenes/                  weather and tram from live data, holiday, advent, ambient
  web.py                   fetch JSON from web APIs
  cycle.py                 the outer loop: places in turn, fresh weather each time
  catalog.py               every picture and scene in one list
  drawing.py               the drawing format (from the web app's editor)
  drawings/                the drawings library
  app/                     the browser dashboard (Pyodide + Web Bluetooth)
  patterns.py              test pictures and animations for 20x20 curtains
  config.py                reads ~/.config/fairyctl/config.toml
  cli.py                   the fairyctl command
tests/                     pytest suite, runs without hardware
docs/protocol.md           protocol notes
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
