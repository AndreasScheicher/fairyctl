# fairyctl

A Python library and CLI for controlling and automating Hello Fairy Bluetooth LED
lights. This is a personal hobby project and portfolio piece in a public repo
(github.com/AndreasScheicher/fairyctl). Aim for clean, readable code, tests and
good docs, and avoid over-engineering.

## Roadmap

1. Play on the laptop. Done: power, colour, presets, pictures and animations all work.
2. **Library with tests and CI.** We are here: loops (uploaded, played by the light) and
   live scenes (streamed) work from the CLI and the web app, and CI runs ruff and pytest.
3. Always-on automation on a Raspberry Pi that auto-updates from a `stable` branch.
4. Showcase docs.

## Layout

- `fairyctl/protocol.py`: pure framing, checksum, hex helpers and notification parsing.
  **No Bluetooth imports.** Everything here must be testable without hardware.
- `fairyctl/drivers/hello_fairy.py`: brand-specific UUIDs, packet builders and value ranges
  for any Hello Fairy light. Code for any other brand goes in its own driver module.
- `fairyctl/drivers/hello_fairy_curtain.py`: curtain-only DIY pictures and animations,
  pure packet building plus the upload sequences with their pauses.
- `fairyctl/device.py`: bleak scanning and connection (`Light`, with `on_send`,
  `on_notification` and `send_steps`). Knows nothing about packet contents.
- `fairyctl/display.py`: async `show_picture` / `play_animation` on a connected `Light`,
  with the MTU check, `stream`, which plays frames live at a fixed rate (games), and
  `play`, which plays a scene's timeline: a frame whenever the light can take one (at
  most `MAX_FPS`), showing the moment the scene has reached at the viewer's speed.
  Scripts (weather, tram, text) should build on this.
- `fairyctl/streaming.py`: the pure part of streaming, shared by `display.stream` and the
  web app: `Session` sends only changed pixels, at most the packets the light can
  take before the next frame (the furthest from what it shows first, the rest
  later), sends changes under 6 degrees only in room left in those packets until
  they've waited a few frames (so scenes can use every hue), gives a frame a second
  packet only for a packet's worth of changes of 20 degrees or more (the light shows
  each packet at once, so two in a frame stutter), and skips frames while the light
  is busy; `Pacer` sets the pace from how late the light's reply to an
  info request is, and sends nothing while one is overdue.
- `fairyctl/config.py`: reads `~/.config/fairyctl/config.toml` (`FAIRYCTL_CONFIG`
  overrides the path). Address order: `--address`, `FAIRYCTL_ADDRESS`, config file.
  Weather places: home in `[weather]`, others in `[weather.places.<name>]`.
- `fairyctl/patterns.py`: built-in 20x20 test pictures and two-frame animations, as
  `grid[y][x]` of RGB tuples.
- `fairyctl/cli.py`: argparse CLI. `show <id>` uploads any catalog loop, `stream <id>`
  plays a live scene (or a loop) frame by frame, `play <game>` streams a game played
  with the terminal's keys, `menu` streams the menu steered with the light's own
  remote; plus scan, info, on, off, color, rgb,
  preset, picture, animation, weather, tram, dashboard, cycle, ambient, holiday, advent,
  drawing, app, demo, listen and raw.
- `fairyctl/menu.py`: the remote's menu, pure and asked for pictures by time (`at`):
  every live scene in one carousel strip (`strip`: each category's icon card, then
  its scenes), the selected one live at 10x10, neighbours at 6x6, each in a frame
  that slides and grows with it. Three buttons: LEFT, RIGHT, OK. A double OK goes a
  level up (scenes, categories with Settings first, settings), so a single OK in
  the menu waits `DOUBLE` seconds. `Corners` draws the weather and next tram over a
  playing scene, switched in the settings. `icons.py` has its pixel-art icons.
- `fairyctl/remote.py`: the light's remote as menu buttons, from its status packets
  (`Reader`), and `steer`, which says what the player does with its stream: keep,
  stop (light off), restart (a shortcut showed the light's own animation) or reset
  (`curtain.live_brightness` after brightness -/+, which are LEFT and RIGHT).
- `fairyctl/render.py`: `Canvas` (with `line`, `ring` and `disc`), pixel fonts (`SMALL` 3x5, `BIG` 4x7), `preview()` for
  the terminal. Pixels can only be a full hue, white or off, so design bold pixel art.
- `fairyctl/cycle.py`: the outer loop for `fairyctl cycle`: places in turn, the
  weather fetched fresh before every upload.
- `fairyctl/flags.py`: 5x3 country flags for the weather's top-right corner.
- `fairyctl/scenes/`: `weather` (Open-Meteo) and `tram` (OVapi, plain HTTP because its
  certificate is broken). Each has pure `parse` + drawing functions and a small `fetch`.
- `fairyctl/scenes/holiday.py`: the owner's tree and snowman from the app (pictures as
  letter grids), with scenes from calm to rave. The app sends the trunk as `FD`, which
  fairyctl can't encode yet.
- `fairyctl/scenes/advent.py`: an Advent wreath (a candle more each Advent Sunday,
  burning down week by week; `wreath_live` flickers each flame on its own) and
  calendar, both following the date. The calendar's surprise stays hidden: the loop
  shows the door shut, and `Calendar` (registered as the game `advent`, and played by
  `fairyctl advent calendar`) opens it with a button.
- `fairyctl/scenes/ambient.py`: data-free loops (fire, matrix, plasma, tunnel, spiral,
  aurora, aquarium, life) and the `SCENES` registry with each one's speed and brightness.
  Motion repeats every 8 frames so each loops seamlessly.
- `fairyctl/scenes/physics.py`: Lorenz attractor, black hole, vortex street, ripples, the
  flames heat simulation and a wave equation simulation of the double slit (pure
  Python, cached, run until it settles), each looping on a real symmetry or period.
- `fairyctl/scenes/quantum.py`: Grover's search, a cat state's Wigner function, Kerr
  collapse and revival, box revivals and two entangling qubits. Each is a real
  calculation (state vectors, Fock states) that loops on an exact period.
- `fairyctl/scenes/live.py`: the live scenes for streaming, in `SCENES` with a group
  (Earth, Space, Physics, Quantum, Maths, Computing, Machines, Life, Christmas, Ambient), a one-line `about` and a pace. Generators seeded
  by a `random.Random`; clock scenes get the home and a `now` function instead.
  `timeline` gives a scene's picture at any moment, in steps of its pace: a
  `Continuous` scene draws that very moment (fractions too, so faster lights get more
  frames of the same motion: julia, mandelbrot and the `smooth` loops, black hole,
  vortex, ripples, cat, entangle, spiral, at 48 or 64 steps a loop), others are
  `stepped`. The speed is the viewer's choice; the frame rate follows the light. Few pixels should change between frames, which keeps
  the stream light: check pixels and packets per frame before adding one, and leave
  scenes that change most of the picture every frame (plasma, tunnel, kerr) as loops.
  `earth_map.py` is a 3-degree world map written by `scripts/make_earth_map.py` from
  Natural Earth (public domain) and Solar System Scope's Earth texture (CC BY 4.0;
  needs Pillow): sea, ice, tundra and land graded 0 (desert) to 9 (forest), coloured
  by `daynight.DAY`; `daynight.commonest` sums a pixel's samples.
- `fairyctl/scenes/wavefunction.py`: the Schrödinger equation on a 40x40 grid
  (Visscher's method) in a random landscape, phase as colour, measured and relaunched
  once the packet has spread (`live/schrodinger`), and the same in 1D as a graph with
  barriers to tunnel through (`live/tunnelling`).
- `fairyctl/scenes/simulations.py`: live physics: double pendulums (chaos), the Ising
  model swept through its critical point, Gray-Scott Turing patterns, Brownian motion.
- `fairyctl/scenes/algorithms.py`: quantum algorithms live, each a real state vector
  through its gates and measured many times: Grover, Shor (factoring 15), a quantum
  walk against a classical one, Bernstein-Vazirani with Bloch dials, teleportation on
  a 3-qubit state vector (dials show each qubit's own Bloch vector, so they shrink when
  entangled).
- `fairyctl/scenes/fractals.py`: Julia sets gliding between famous values of c,
  Newton's fractal with drifting roots, and the chaos game (Sierpinski and friends).
- `fairyctl/scenes/chaos.py`: the Burning Ship dive, the logistic map (bifurcation
  diagram, Lyapunov fractals) and Clifford attractors.
- `fairyctl/scenes/growth.py`: L-systems, Barnsley's fern (drawn from its maps),
  Apollonian gaskets (Descartes' theorem) and Reiter's snowflake on a hexagonal grid.
- `fairyctl/scenes/automata.py`: Wolfram's elementary rules, Langton's ant, Ulam's spiral.
- `fairyctl/scenes/epicycles.py`: Fourier circles tracing the outlines of the library
  drawings and the holiday tree and snowman.
- `fairyctl/scenes/engines.py`: engines in cross-section (four-stroke, diesel,
  two-stroke, Wankel, inline four, radial, boxer, V-twin, jet, Stirling, steam,
  rocket), each a `smooth` draw of its
  cycle. Pistons use the crank-slider formula; the gas is coloured by temperature
  from a simple ideal-gas `Cycle`.
- `fairyctl/scenes/mechanisms.py`: planetary gears, an escapement, a Geneva drive,
  Peaucellier's and Jansen's linkages (joints where two circles meet: `circles_meet`)
  an AC generator, a DC motor and a differential, each a `smooth` loop.
- `fairyctl/scenes/classical.py`: pendulum wave, standing waves, Doppler, Kepler and
  total internal reflection, a rainbow and a lens as loops; Chladni sand and an ideal gas as simulations.
  `fairyctl/scenes/nuclear.py`: radioactive decay and a fission chain reaction.
- `fairyctl/scenes/maths.py`: Fourier series, Hilbert and Peano curves and tesseract as loops;
  Galton board, Monte Carlo pi, sieve, Collatz and Pascal mod n as generators;
  Pythagoras by rearrangement.
- `fairyctl/scenes/biology.py`: an SIR epidemic with and without vaccination,
  Lotka-Volterra predators and prey, and DNA replication.
- `fairyctl/scenes/computing.py`: maze carving and search (BFS, A*), a binary adder,
  busy beavers, boids, the Towers of Hanoi (a loop), Dijkstra across terrain,
  Bresenham's lines and circles, a hash table and a Bloom filter. Sorting is in
  `extras.py`.
- `fairyctl/scenes/orbitals.py`: hydrogen's orbitals (exact wavefunctions) built up
  from random measurements.
- `fairyctl/scenes/daylight.py`: today's arc of the Sun at home and day lengths
  through the year. `fairyctl/scenes/tides.py`: the tide nearest home (Open-Meteo's
  marine API, feed `tide`, fetched like `weather`).
- `fairyctl/scenes/sky.py`: the Moon tonight (almanac formulas) and the space station
  (`iss`, from CelesTrak's elements for the stations: the scene's `feed` is
  `stations`. The CLI fetches with `web.Refreshing`; the web app fetches itself,
  keeps small CelesTrak replies in the browser and hands them to the bridge).
- `fairyctl/scenes/extras.py`: the orrery (planets today from JPL's approximate
  elements), sorting algorithms, snowfall on a village, a Christmas countdown, Fourier
  epicycles and Mandelbrot dives.
- `fairyctl/scenes/weather_live.py`: the weather streamed live from a function that
  returns the latest `Weather` (`web.Refreshing` fetches it in the background); the CLI's
  `weather --live` and `stream live/weather`, and the web app from the reply it fetched.
- `fairyctl/scenes/earthview.py`: the Earth on the flat map or a globe (orthographic,
  `Globe(turn, tilt, place)`, cached by `globe()`), as `spots` (pixel, place, surface)
  plus `pixel`/`above` to put places and orbits on it. Scenes with a view take
  `VIEW_KNOBS` (flat toggle, turn: auto spins on regardless of the scene's clock,
  tilt) through `Turning`. Also `sample` (a map-pixel field at any place), `Drift`
  (particles on a flow) and helpers for events on a plain Earth (`plain`: green
  land, blue sea). A spinning globe changes many pixels: keep colours in few
  distinct steps and measure.
- `fairyctl/scenes/now.py`: the Earth now, the live layers (city lights, clouds, rain,
  winds, the ISS with its path) in turn on one `Turning` globe, each sweeping in from
  the west, an icon in the top-left corner. Its feed is `globe+stations`: a scene's
  `feed` may join several with `+`. The Earth group runs from now to the years.
- `fairyctl/scenes/globe.py`: the whole Earth's weather on the day-night map, from one
  Open-Meteo request for all 280 map pixels (it counts as 280 calls, so the feed
  `globe` refreshes every 3 hours), 24 hours back and ahead, played as a timelapse or
  held by the `hour` knob. Layers are toggle knobs (checkboxes in the app). Clouds
  are averaged with the pixels around, as single points are noisy.
  `clouds` is the clouds now on a big globe (same feed).
- `fairyctl/scenes/quakes.py`: the last month's M4.5+ earthquakes from the USGS feed
  (`quakes`), replayed a day a second, coloured by depth.
- `fairyctl/scenes/currents.py`: a week's mean ocean current at every sea pixel
  (Open-Meteo marine, feed `currents`, 204 calls, every 6 hours), land dark.
- `fairyctl/scenes/satellites.py`: CelesTrak's elements (feed `satellites`, three
  groups; it serves a group to an address once per 2 hours, else plain text), each
  orbit a Kepler ellipse with J2 precession: Starlink, stations, GPS when far.
- `fairyctl/scenes/explosions.py`: every nuclear explosion, from `explosions_data.py`
  (`scripts/make_explosions_data.py`: SIPRI's list to 1998 plus North Korea's six).
- `fairyctl/scenes/wars.py`: major wars since 1914, a hand-picked list (`WARS`) of
  fronts with years and a few places each; say so wherever it's described.
- `fairyctl/scenes/warming.py`: GISTEMP's eight latitude bands, 1880 to last year, on
  the land; `warming_data.py` is written by `scripts/make_warming_data.py` (run it
  each January).
- `fairyctl/scenes/daynight.py`: a world map lit by the real Sun (almanac formulas),
  day and night split sharply, the subsolar point, a clock and the home blinking.
- `fairyctl/scenes/planets.py`: the other planets turning like `earth`, each a
  `Planet` (a dark-to-light hue ramp for its map's brightness grades 0-9, special
  kinds such as ice, tilt, roll, flattening, rings) drawn from
  `planet_maps.py`, which `scripts/make_planet_maps.py` writes from Solar System
  Scope's textures (CC BY 4.0; needs Pillow, not a dependency).
- `fairyctl/scenes/galaxy.py`: the Milky Way from above, a `Continuous` timeline:
  log-spiral arms and bar from published measurements, a flat rotation curve.
- `fairyctl/games/`: games streamed live. `engine.py` has the buttons (up, down, left,
  right, A, B), `Input` (pressed since the last tick, in order, and held now),
  `Controller`, and `Play`, which runs rounds with a score card between them. Each
  game is a class with `score`, `over`, `step(keys)` and `draw()` at a fixed tick
  rate, registered in `GAMES`: snake, blocks, leap (a platformer through generated
  land), invaders, bricks, pong. `Repeat` gives side buttons one step a press and a
  slow repeat while held (a tap spanning a few ticks must not move several steps).
  `GameInfo.touch` says how a phone plays it (pad, swipe, drag-x, drag-y); app.js
  turns gestures into the same button presses. `keyboard.py` reads real key state
  on Windows (GetAsyncKeyState, while the starting window is in front); elsewhere a
  terminal never reports a key let go, so a tap is a press and a key counts as held
  only while its steady repeats come. Leap collides in the
  two columns the hero is drawn in. The owner is fine with familiar colours and genre
  names (leap is coloured like a well-known platformer), but sprites and levels are
  our own. Keep colours solid (a black or one-colour sky) so few pixels change per tick.
- `fairyctl/web.py`: `fetch_json` on urllib, raising `FetchError`.
- `fairyctl/catalog.py`: every pattern, scene and library drawing as an `Item` by id,
  plus `upload`.
- `fairyctl/drawing.py`: the drawing format (letter grids, pixels as hue bytes) and
  `from_issue`. `fairyctl/drawings/*.json` is the public library, written by
  `Drawing.dumps` (a test checks they stay tidy). Private drawings go in the config
  folder's `drawings/`. `scripts/add_drawing.py` turns a suggestion issue into a file.
- `fairyctl/app/`: the browser dashboard (`fairyctl app`). The page runs the package
  in Pyodide via `bridge.py` (JSON in and out, must never import bleak) and writes
  packets with Web Bluetooth from `static/app.js`. Its sections, in order: Latest
  (ids added since the last push, or reworked: dated in `server.REVISED`, from
  `latest.json`), Top (`bridge.TOP`), Live
  (stream: Python draws each frame and its `Session` picks the packets; the page
  only paces and writes), Games (the same, with buttons from the keyboard, a touch
  pad shown on touch screens while playing, or a gamepad), Remote (the menu, tried
  with on-screen buttons or streamed and steered with the light's remote), Draw,
  Loops (upload) and
  Colour. Loops' frames are drawn lazily (`item_frames`: on screen first, the rest
  when idle), as drawing them all held the page up for seconds. Starting anything on
  the light stops a running stream first. Scenes that need the weather's place
  (weather, tide) ask for it in the detail sheet. `server.py` builds the static
  site (static files plus `fairyctl.zip`, and with `--since REF` `latest.json`, from
  `ids_at(REF)` run on a `git archive` copy) and serves it on localhost;
  `.github/workflows/pages.yml` publishes it to GitHub Pages for phones.
- `fairyctl/scenes/notes.py`: `BACKGROUND`, a few sentences of science or history
  per live scene and physics/quantum loop, shown in the app. A test requires one for
  every live scene, so add one with each new scene.
- `fairyctl/scenes/knobs.py`: `Knob` (a scene's setting: range, hint, what auto does;
  `toggle()` makes an on/off one, a checkbox in the app, read with `Settings.on`)
  and `Settings`, which a scene with knobs (`LiveScene.knobs`) takes after its rng
  and calls at every step: `knobs("temperature", own_value)` gives the viewer's value
  or the scene's own, so a turn takes effect at once. Knobs that set up a run restart
  it when turned or reset (compare with the scene's own value, not the last used).
  The app keeps one Settings per scene (`bridge.live_knob`, polled via `live_knobs`);
  the CLI takes `--knob name=value`. Measure what a hint claims before writing it.
- `docs/protocol.md`: protocol notes with a confirmed/unconfirmed status for each part.
  Update it when hardware testing confirms or disproves something.

## Protocol status

- Confirmed on hardware: power, colour and preset packets, all with the same
  sum-mod-256 checksum, and ACKs, which echo the command byte (`aa 02 00 ac` for
  power, `aa 03 00 ad` for colour and preset).
- Also confirmed: the info request/reply (the owner's light is a 20x20 curtain, 400 LEDs,
  DIY type 3, firmware 4.7.2) and countdown notifications (`aa 04 04` + seconds, every 5 s).
- DIY picture upload (`D0`/`DA`, from fairycurtain's notes, MIT) works on this light.
  It doesn't need fairycurtain's setup packets (`AA 20 ...`, `AA 0C ...`, `AA AF ...`),
  so those are deliberately left out. Ask before adding them.
- Animations play 2 to 8 frames (slots 1-8), tested with a counting animation; sent 16,
  the light plays only the first 8. `ANIMATION_SLOTS = 8` enforces this.
- Two-picture animation (`D7` slots, `DC` style, `D0` action `02`) copies a capture
  documented by hello_fairy_ble byte for byte. It works on this light (heartbeat and
  checker tested). hello_fairy_ble has no licence, so describe its findings in your own
  words and never copy its code.
- Live updates (confirmed): between `D0` actions `00` and `04`, the light shows every
  `DA` packet at once and keeps the pixels not sent, so frames can be streamed as diffs
  (`fairyctl stream`). Found in the app's own Android log, which prints every packet.
  The app's `C4` (no reply) and `D0` action `06` aren't understood or sent.
- Status notifications (`aa 01 ...`, confirmed): sent after every press on the light's
  remote, also during fairyctl's pictures and streams (which report as scene 201), with
  power, mode, scene, brightness and timer; `Notification.status` decodes them. Plan:
  the Pi steers its programs with the remote this way.
- Not yet decoded: the status's music mode bytes and what most presets look like.
- The `AA <cmd> <len> <payload> <checksum>` frame is inferred, not documented anywhere,
  but every packet seen so far fits it.
- Reconnecting right after a command usually times out once on Windows. `Light.connect`
  retries this, so a retry warning is expected.

## Development

```
uv venv; uv pip install -e ".[dev]"    # `;` because Windows PowerShell 5.1 has no `&&`
pytest
ruff check . && ruff format --check .
```

CI (`.github/workflows/ci.yml`) runs ruff and pytest on Python 3.11 (oldest supported) and 3.14 (newest).

## Rules

- Personal project, separate from the owner's employer. Never add anything work-related.
- Config and secrets live outside the repo in `~/.config/fairyctl/`. Never commit them.
  The owner's location, stop and light address are personal: they belong in the config
  file only, never in code, tests, docs or commit messages. Tests use made-up data.
- Commits use the GitHub noreply address
  `56432089+AndreasScheicher@users.noreply.github.com` (set in the repo-local git config).
  Before committing, check `git config user.email` and stop if it is anything else.
  Never put a personal email address in files or commit metadata.
- Make small commits with clear messages. Never push without asking.
- The web app keeps users' drawings in their browser. Never add anything that sends
  them, or anything else about a visitor, anywhere without the user's explicit action.
- **Never send unknown or experimental byte commands to real lights without asking first.**
  This includes running `raw`, `demo`, `color` or `preset` against hardware yourself.
