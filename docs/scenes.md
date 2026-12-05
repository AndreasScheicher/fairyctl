# Scenes

Everything fairyctl can show on a 20×20 curtain, and what it means. There are two
kinds:

- **Loops** are uploaded once. The light stores up to 8 frames and plays them round
  and round on its own, so nothing needs to stay connected. `fairyctl show <id>`
  uploads any of them; the commands below (`ambient`, `holiday`, ...) do the same with
  their own options.
- **Live scenes** are drawn on the computer or phone and streamed to the light frame by
  frame, sending only the pixels that change. They never repeat, but the sender has
  to stay connected. `fairyctl stream live/<name>`, or the web app's Live section.

Every loop can be streamed too (`fairyctl stream physics/vortex` plays its 8 frames
round and round), and some loops have a live version that moves more smoothly.

The previews in the [web app](https://andreasscheicher.github.io/fairyctl/) show them
all moving, and `--preview` draws any of them in the terminal.

## Loops

### Computing

| Name       | What you see |
|------------|--------------|
| `sorting`  | Bubble, insertion, quick and merge sort in turn on shuffled rainbow bars, one comparison a frame, then a sweep along the sorted rainbow |
| `maze`     | A maze carved by a random depth-first walk that backs up out of dead ends, then solved from top left to bottom right by breadth-first search, which spreads evenly, and by A*, which heads for the goal and looks at fewer cells, taking turns. Explored cells are coloured by their distance from the start, the way through traced in white |
| `adder`    | Binary addition: two random numbers (shown in decimal first) added column by column from the right, as a ripple-carry adder does it, a carry (yellow) passing on whenever a column adds up to two or more |
| `busybeaver` | The busy beavers, the 2-, 3- and 4-state Turing machines that run longest before halting: each row is the tape at one step, the head in its state's colour. The 4-state one takes 107 steps and leaves 13 ones |
| `boids`    | Reynolds' boids: birds coloured by their heading, each following three local rules (keep apart, match heading, stay close), form a flock with no leader; a hawk chases the nearest and scatters it |
| `hanoi`    | The Towers of Hanoi with six discs, solved by recursion: 63 moves to the right-hand peg, never a disc on a smaller one, then all the way back |
| `dijkstra` | Dijkstra's algorithm across country: open ground (black) costs 1 a step, forest (green) 3 and marsh (blue) 8. The flood of settled cells races over open ground and creeps through the rest, coloured by cost, then the cheapest way is traced in white |
| `bresenham` | Bresenham's line algorithm drawing lines a pixel at a time with whole numbers only, then the midpoint circle drawing circles an eighth at a time, each pixel mirrored into all eight (a colour each) |
| `hashtable` | Keys dropping into a hash table's twenty buckets, chains building up from the bottom: even with a good hash some buckets fill while others stay empty |
| `bloom`    | A Bloom filter of 340 bits: each item lights three bits; every other item it's asked about one it hasn't seen, green if a bit is off (certainly not in), red if all are on (a false positive). The reds come more often as it fills |

### Ambient: `fairyctl ambient <name>`

| Name       | What you see |
|------------|--------------|
| `fire`     | Flames licking up from glowing embers, with sparks |
| `matrix`   | Green digital rain |
| `plasma`   | Slow waves of colour |
| `tunnel`   | Rings of colour flowing out of the centre |
| `spiral`   | A three-armed rainbow spiral turning |
| `aurora`   | Northern lights rippling over a snowy hill |
| `startrails` | A long exposure of the northern sky, live: stars of every temperature (blue-white to orange) wheel slowly round Polaris, each drawing an arc, over a dark hill with a pine and a cabin whose window glows. Now and then a meteor |
| `aquarium` | Two schools of fish swimming past each other over swaying weed, with bubbles rising |
| `life`     | Conway's Game of Life, seeded with oscillators that repeat every 8 generations |

### Physics: `fairyctl ambient <name>`

| Name         | What you see |
|--------------|--------------|
| `flames`     | A heat simulation: each pixel takes the heat from below, drifts sideways and cools at random |
| `lorenz`     | The Lorenz attractor turning, coloured by depth |
| `blackhole`  | The glowing ring round a black hole's shadow, brighter where the gas comes towards us, with an orbiting hot spot |
| `vortex`     | A von Kármán vortex street: whirls shed from alternate sides of a cylinder |
| `ripples`    | Two-source interference: dark lines where crest meets trough |
| `doubleslit` | A wave equation simulation of Young's double slit, with the fringes on a screen |

### Quantum: `fairyctl ambient <name>`

Each one is computed from the real equations and loops on an exact period.

| Name       | What you see |
|------------|--------------|
| `grover`   | Grover's search over 16 items on four qubits, amplitude by amplitude: after three rounds the marked item holds 96% of the probability |
| `cat`      | The Wigner function of a Schrödinger cat state; the fringes between the two blobs dip below zero (blue), which no classical state can do |
| `kerr`     | A coherent state smearing round a circle under the Kerr effect, splitting into cat states of 4 and 2 parts, and reviving |
| `revival`  | A wave packet in a box coming back as copies of itself, colour showing phase |
| `entangle` | Two qubits on Bloch spheres: their Bloch vectors shrink to nothing as they entangle and grow back; the bar is the entanglement entropy |

### Weather: `fairyctl weather`

The sky on top, the next ten hours under it, the temperature and feels-like
temperature at the bottom, from [Open-Meteo](https://open-meteo.com). Everything
above the numbers moves:

- Clouds drift across the sky, more and bigger as the cloud cover rises: a few small
  puffs, scattered clouds, a broken cloud bank, or a thick overcast layer. In a clear
  sky or behind thin clouds, a quarter of the sun in the top-left corner with turning
  rays, or at night the moon in its current phase (the shadow side in deep blue) and
  twinkling stars.
- The next ten hours, starting with now on the left. If rain or snow is forecast, every
  other column is an hour with drops falling in it, longer for a higher chance: one
  pixel up to 25%, two up to 50%, three up to 75%, four above. Snow falls half as fast,
  as flakes, and lightning flashes during a storm. Without rain or snow, these rows show
  the temperature as a snake that crawls to the right, higher when it gets warmer, in
  the colour of each hour's temperature.
- The wind shows in how fast the clouds drift: still when it is calm, then one, two or
  three pixels per frame from Beaufort 1, 4 and 7.
- Each degree has its own colour, from violet at -10 °C through blue, green and yellow
  to red and pink at 35 °C.

`--place NAME` shows another place from the config, with a small flag in the top-right
corner if it has one (`--flag-behind` lets the clouds pass in front of it).
`--scenario NAME` shows made-up weather instead: snow, a thunderstorm, fog, a gale,
moon phases and more (`fairyctl weather --help` lists them, and they are the Weather
group in `fairyctl show`). `fairyctl cycle` shows each place in turn; see the README.

### Tram: `fairyctl tram`

The line badge and the minutes to the next departure at your stop, plus the two
after it, from [OVapi](https://v0.ovapi.nl), the Dutch open public transport feed.
`fairyctl dashboard` alternates between the weather and the tram.

### Holiday and Advent

| Command                    | What you see |
|----------------------------|--------------|
| `fairyctl holiday tree`    | A Christmas tree drawn in the Hello Fairy app, with twinkling lights and snow falling behind it. `sway`, `hop`, `dance` and `rave` get wilder in turn |
| `fairyctl holiday snowman` | A snowman that blinks |
| `fairyctl advent wreath`   | An Advent wreath that lights one more candle each Advent Sunday, with flickering flames. The candles burn down: the first one lit is the shortest. `--live` streams it with every flame flickering on its own (also `live/wreath`) |
| `fairyctl advent calendar` | Today's door of the Advent calendar, shut. Press space and it swings open to a small surprise. A light below for each door opened so far. Uploaded as a loop (`fairyctl show advent/calendar`) the door stays shut, so the surprise is never spoiled; in the web app it's under Games |

`--date 2026-12-24` previews any day.

### Drawings and tests

`fairyctl drawing <name>` shows a drawing from the [library](../fairyctl/drawings/) or
your own (see the README). `fairyctl picture rainbow` and `fairyctl animation
heartbeat` show test pictures and animations.

## Live scenes: `fairyctl stream live/<name>`

`fairyctl stream` lists them all. `-s` sets the speed (1 is the scene's own pace,
2 twice as fast; the frame rate follows the light), `--seconds` a time limit,
`-b` the brightness and `--preview` plays it in the terminal.

### Knobs

Some scenes have knobs: their settings, which you can turn while they run, in the
web app's detail sheet (the Live section's Knobs tab lists them) or with
`--knob name=value` on the command line. A knob left alone is on auto: the scene
uses its own value, which may change as it goes.

| Scene       | Knobs | What to try |
|-------------|-------|-------------|
| `ising`     | `temperature` (auto: a sweep) | Hold it at 2.27, the critical point, for domains of every size |
| `pendulum`  | `swing` in degrees, `gap` (a power of ten, in radians) | A 20° swing stays regular; a million times smaller gap only buys a few seconds |
| `lorenz`    | `rho` | Below 24.06 the chaos dies away into a steady roll (turn the speed up) |
| `turing`    | `feed`, `kill` (auto: each pattern's own) | Small changes grow a different animal |
| `brownian`  | `temperature` (×), `mass` (in molecules) | A grain as light as a few molecules darts about like one |
| `fission`   | `density` (% of pixels) | It tips from fizzling to running away at about 8 to 10% |
| `chaosgame` | `jump` (auto: each shape's own) | Off the right share, the fractal falls into dust or blurs |
| `galton`    | `right` (% chance) | Lopsided pegs still give a bell curve |
| `boids`     | `apart`, `align`, `gather` (×) | Without matching heading there's no flock at all |
| `epidemic`  | `vaccinated` (%, auto: 0 then 70), `catch` (% a day) | Herd immunity sets in at about 40%; more contagious, about 60% |

```sh
fairyctl stream live/ising --knob temperature=2.27 --preview
fairyctl stream live/boids -k align=0 -k gather=2
```

### Earth

| Name       | What you see |
|------------|--------------|
| `now`      | The Earth now on a big globe turning east, lit by the Sun where it is now, with its live layers in turn: the street-light orange of the biggest cities at night, the clouds, rain and snow, the winds, and the space station (blinking red, racing round 300 times faster than life, its path for the next orbit a white line). Each layer sweeps in from the west on the same globe, which never stops turning; a small icon in the top-left corner says which is showing. `--knob layer=N` holds one. Needs the world's weather and the stations' orbits (fetched like `globe` and `iss`) |
| `earth`    | The Earth turning eastwards as seen from the Sun, equator across the middle, with oceans, ice, tundra, and land shaded in ten steps from desert sand through grass to deep forest: the coasts from [Natural Earth](https://www.naturalearthdata.com/)'s public-domain map, how green the land is from Solar System Scope's Earth texture (CC BY 4.0, from NASA's Blue Marble). Stars twinkle around it |
| `daynight` | Where on Earth it is day and night right now: a world map lit by the real Sun (the Astronomical Almanac's formulas), a sharp line between day and night, the point where the Sun is overhead, the local time, and your home from the config blinking. The clock is yellow while the Sun is up there, blue after dark |
| `nightside` | The Earth lit by the real Sun right now, seen from a spacecraft flying round it: the day side in colour, the night side in night colours (a black sea, land from violet forest to magenta desert) with the street-light orange of some 50 of the largest cities. The line between them is where the Sun is setting or rising at this moment, and in December the Antarctic stays lit all day |
| `daylapse` | The same map running through a whole day in 24 seconds. The clock shows your local time: the computer's timezone, or the browser's in the web app |
| `weather`  | The weather at home, live (`fairyctl weather --live` for any place or `--scenario`): clouds drift at the real wind's speed and direction, the sun's rays turn, stars twinkle with the odd shooting star, rain and snow fall hour by hour as forecast, lightning in a thunderstorm, streaks of wind in a gale, and a light running along the temperature curve. Fetched afresh every 15 minutes |
| `moon`     | Tonight's Moon, big and in its real phase, with stars twinkling round it. Below, the sky from north-east through south to north-west over a green horizon, with the Moon where it stands from your home: higher the higher it is, or dark on the horizon while it is down |
| `iss`      | The International Space Station over the day-and-night map: where it is now (blinking red) and its path for the next orbit (white). When it passes within reach of home, the clock turns white. It follows its orbit from [CelesTrak](https://celestrak.org)'s elements for the space stations, which stay good for days: the web app keeps them in the browser, so the next visit shows the station at once |
| `orrery`   | The planets out to Saturn where they are today (from JPL's approximate orbital elements), then a year every 18 seconds |
| `daylight` | Today's arc of the Sun over your home from midnight to midnight, orange low and yellow high, the Sun now in white. Below, in turn, the day lengths through the year as bars (blue short, yellow long, today's top white), and today's hours of daylight with the minutes gained (green) or lost (red) since yesterday. Greenwich until a home is set |
| `tides`    | A harbour wall with a tide gauge, the water rising and falling with the real tide at the sea nearest home, waves running along it and a boat riding on it; above, the tide from 6 hours ago to 18 hours ahead. Sea levels from [Open-Meteo](https://open-meteo.com/)'s marine forecast, fetched every 6 hours; the request carries only the place |

### Space

The other planets as the Earth scene shows ours: globes turning as seen from the Sun,
from Solar System Scope's maps (CC BY 4.0, made from NASA mission images), graded by
brightness and shaded from a dark hue to a light one near the planet's own colours,
with Mars's ice, the Great Red Spot and Neptune's clouds picked out. They're tilted
and flattened as the real planets are, with stars twinkling round them.

| Name       | What you see |
|------------|--------------|
| `mercury`  | Mercury's cratered face, dark old plains and the bright rays of young craters |
| `venus`    | Venus's clouds of sulphuric acid with their darker swirls, turning the other way from the other planets |
| `mars`     | Mars with its north pole tipped towards us: red dust, dark volcanic rock and the white polar cap |
| `jupiter`  | Jupiter's white zones and orange and brown belts, squashed by its fast spin, and the Great Red Spot coming round |
| `saturn`   | Saturn and its rings, as open as they get: the bright B ring (white) and the A ring outside the Cassini division, crossing in front of the globe and hidden behind it |
| `uranus`   | Uranus lying on its side, its north pole towards the Sun as now, near its solstice, inside its epsilon ring (drawn wider than it is) |
| `neptune`  | Neptune's deep blue bands and white clouds, its south pole towards us as Voyager 2 saw it |
| `milkyway` | The Milky Way from above its north pole: the bar (orange) and white core, the major arms Scutum-Centaurus and Perseus (light blue) from the bar's ends, the minor ones (dark blue), pink spots of star birth, and the Sun (blinking yellow) in the Local arm. Stars go round faster than the arms, so the Sun drifts through them, once round in a minute (225 million years). From radio measurements of the arms (Reid et al. 2019, Vallée 2017) |

### Physics

| Name        | What you see |
|-------------|--------------|
| `pendulum`  | Three double pendulums started a thousandth of a radian apart. White while they overlap, they part into red, green and blue within seconds: chaos. Energy stays constant to 0.0004 J over 30 s |
| `lorenz`    | One point tracing the Lorenz attractor live with a long tail, both wings side by side |
| `ising`     | The Ising model of a magnet, swept up and down through its critical temperature: one big domain when cold, domains of every size near 2.27, noise when hot |
| `turing`    | Gray-Scott reaction-diffusion growing spots that divide, worms, coral and mazes: the mechanism Turing proposed for animal markings |
| `brownian`  | A heavy grain jostled into a random walk by a gas of light molecules, as Einstein explained in 1905 |
| `pond`      | Raindrops on a still pond, simulated with the wave equation: rings spread, cross and run out of the picture |
| `flames`    | The heat simulation with a wandering wind |
| `blackhole` | The black hole loop, drawn at 64 steps per orbit so the hot spot glides |
| `vortex`    | The vortex street, drawn at 48 steps per loop |
| `ripples`   | Two-source interference, drawn at 48 steps per loop |
| `pendulumwave` | Twenty pendulums seen from above, one a row, tuned so that while the top one swings 15 times each one below swings once more. They drift out of step into travelling waves, snakes and seeming chaos, and all line up again |
| `standing`  | A string's standing waves, modes 1 to 4 in turn: n half waves vibrating n times as fast, inside their envelope (blue), with the nodes that never move in white |
| `chladni`   | Chladni figures: sand on a square plate shaken at one of its resonances. Each grain jiggles as much as the plate moves under it, so the sand finds the lines that stand still by itself, and wanders off to new ones when the note changes |
| `doppler`   | A source moving at half the speed of sound, then at it, then faster. The air is coloured by the wave's phase in three bands (cyan, blue, violet), which crowd together ahead of it (a higher pitch) and stretch out behind (lower); at the speed of sound they pile into a wall, and faster they trail behind in a Mach cone |
| `kepler`    | Kepler's second law: a planet on an eccentric orbit (worked out with Kepler's equation) fills in a sector every eighth of its year. All eight have the same area: long and thin far from the Sun, short and wide near it, where it hurries. The next year it clears them again |
| `gas`       | An ideal gas: molecules that all start at the same speed collide elastically, and the speeds spread out into the Maxwell–Boltzmann distribution. Colour shows speed; below, the histogram of speeds against the theory's curve (white) |
| `optics`    | Total internal reflection: a ray aimed through the round side of a half-disc of glass at the middle of its flat side, from ever further round. It bends away from the normal on its way out and a little reflects (dotted); past the critical angle of 42° none gets out, as in an optical fibre |
| `decay`     | Radioactive decay: atoms decay at random, each flashing white and vanishing. Nobody can say when one will go, yet the count halves every half-life: the graph below (yellow) follows the exponential curve (white), a half-life every four columns |
| `fission`   | A fission chain reaction: a neutron (white) splits a uranium nucleus (green) in a flash and sets free two or three more, which may split others; what's left of each split stays red. With the nuclei sparse most neutrons escape and it fizzles out; packed closer, it runs away |
| `rainbow`   | Sunlight sweeping down a raindrop: it bends, reflects inside and leaves, violet bent most. Where many rays of a colour crowd at the angle they turn back at, that colour shows on the picture's edge: the bow (42° for red, 40° for violet in real water; water's spread is made five times larger here). It shows the first three rainbows in turn, the number of reflections inside the drop in the corner: once (the primary bow), twice (the secondary, at 51° with its colours turned over), three times (back towards the Sun). Numbering starts at 1, as no reflection gives no bow: the light just passes through |
| `lens`      | A converging lens and its focal points: an arrow slides towards it and back, and two rays from its tip (one parallel to the axis, bent through the focus, one straight through the middle) meet at the tip of the image, upside down and growing as the object nears the focus |

### Quantum

| Name          | What you see |
|---------------|--------------|
| `schrodinger` | The Schrödinger equation solved live: a particle in a box with a random landscape of hills and wells, coloured by the phase of its wavefunction round the whole colour wheel, over waves 4 to 6 pixels long so the hues run through them in fine steps. It bounces off hills higher than its energy (their outlines show white), tunnels, and interferes with its own reflections. Once it has spread through the box, a measurement finds it somewhere (a white flash, with probability \|ψ\|²) and it starts again from there |
| `tunnelling`  | The same equation in one dimension, drawn the textbook way: the potential as a white line below (barriers, a raised plateau, wells), and the wave standing on its energy, \|ψ\| as the height of each column and the phase as its colour (round the colour wheel). Where the line rises above the wave, it dies away inside and partly comes out the other side, as much as the formula says; over a plateau it slows and its wavelength grows, across a well it speeds up |
| `grover`      | Grover's search for a new marked item of 16 each time: the amplitudes glide through each oracle and diffusion (the dashed line is the mean they reflect about), then 24 measurements pile up on the marked one |
| `shor`        | Shor's algorithm factoring 15: x from 0 to 15 in superposition, a^x mod 15 colouring them with its period, a measurement leaving a comb, the quantum Fourier transform turning the comb into peaks, measurements landing on them, and 15 = 3 × 5 |
| `qwalk`       | A quantum walk (purple) racing outwards against a classical random walk (orange): distance in proportion to the steps against their square root. The coin starts even, or sends the walker mostly one way |
| `secret`      | Bernstein–Vazirani: four qubits as Bloch dials turning through Hadamards and one query to an oracle, which reveals its hidden four bits at once, where a classical computer needs four queries |
| `teleport`    | Quantum teleportation on a three-qubit state vector. Alice's message qubit (left) holds a random state; her second qubit and Bob's (right) are entangled into a Bell pair, and their dials shrink to nothing, as an entangled qubit has no direction of its own. She entangles the message with her half, measures both, and sends Bob the two bits (orange) the ordinary way. His corrections turn his qubit to exactly where the message pointed |
| `orbitals`    | The hydrogen atom's orbitals (1s, 2s, 2p, 3s, 3p, two 3d and two 4f), exact solutions of the Schrödinger equation, sliced through the nucleus. Each frame measures where the electron is a few times (white dots, each with probability \|ψ\|²), and the measurements pile up into the orbital's cloud, dark along its nodes |
| `cat`         | The cat state's Wigner function, turning smoothly (64 steps per half turn) |
| `entangle`    | The two entangling qubits, turning smoothly (64 steps per loop) |

### Maths and Christmas

| Name       | What you see |
|------------|--------------|
| `fourier`  | A heart, a star and a Christmas tree, each drawn by a chain of 14 circles turning on each other: the shape's discrete Fourier transform, like Ptolemy's epicycles |
| `julia`    | Julia sets of z² + c as c glides between famous values, pausing at each: Douady's rabbit, a Siegel disk, the San Marco basilica, the airplane, spirals and the dendrite. In between, as c leaves the Mandelbrot set, the set crumbles into dust and gathers again |
| `newton`   | Newton's method on a cubic whose three roots (white) drift slowly. Every pixel is a first guess, coloured by the root it ends at, shaded in smooth bands by how many steps it took. The borders between the three basins are fractal: wherever two colours meet, the third is there too |
| `chaosgame` | The chaos game: a point jumps part of the way towards a random corner, again and again, leaving a dot in that corner's colour. Out of pure chance appear a Sierpinski triangle, a carpet, a pentaflake and a hexagonal snowflake |
| `mandelbrot` | Slow dives into the Mandelbrot set towards a few famous spots, coloured by how fast each point escapes |
| `burningship` | Dives into the Burning Ship, z → (\|Re z\| + i\|Im z\|)² + c, towards little ships in the armada along its mast. Fire from deep red to yellow, scaled to each view so it burns as brightly at every depth |
| `lyapunov` | Markus–Lyapunov fractals: the logistic map driven by two values of r taking turns (AB, AABAB, a "Zircon Zity"), order in yellows and oranges, chaos in blue, each wiping in from the top |
| `bifurcation` | The logistic map's bifurcation diagram drawn column by column, a white dot hopping along the live orbit: one value, two, four, then chaos. Then two close-ups, the last of the window of period 3 |
| `clifford` | Clifford attractors: 2500 points hopping by a pair of sine rules, drawn as a glow from blue where few land to orange where they crowd. The rules' four numbers drift, so the cloud folds through new shapes and now and then collapses into a cycle |
| `lsystem`  | Lindenmayer systems growing a plant, a fir and a dragon curve, generation by generation, each drawn stroke by stroke with a white pen |
| `fern`     | Barnsley's fern: four maps, each a smaller copy of the leaf, drawn as leaflets on leaflets from the foot up, then swaying in the breeze as one map turns a little |
| `apollonian` | Apollonian gaskets, a circle at a time from the biggest down, each found from the three it touches by Descartes' circle theorem, coloured by size |
| `epicycles` | Fourier epicycles for pictures: 24 circles trace the outline of each library drawing and of the app's tree and snowman, then the picture fills in |
| `wolfram`  | Elementary cellular automata (rules 30, 90, 110, 150, 45, 73), written down the curtain a generation at a time, the colour turning as time goes on |
| `ant`      | Langton's ant on a 120 × 120 board, each pixel a block of 36 cells: about ten thousand steps of chaos, then out of nowhere a diagonal highway |
| `ulam`     | Ulam's spiral counted out from the middle with the primes lit; started again from 41, Euler's n² + n + 41 lights a long diagonal |
| `fourierseries` | A square wave built from sines: the newest (green, below) grows in and joins the sum (yellow), which hugs the square (blue dots) closer with each but keeps overshooting at the jumps, the Gibbs phenomenon. Then they're taken away again |
| `galton`   | A Galton board: balls bounce left or right at random off nine rows of pegs and pile up in a bell curve. A pixel of a bin is eight balls, and while it fills it shades from crimson towards the bins' yellow, a step with every ball; white dots show where the binomial distribution says the piles should reach, until a pile gets there |
| `montecarlo` | Pi by chance: darts land at random in a square, green inside the quarter circle and blue outside, each pixel lighter the more darts it has had, and four times the share inside settles towards 3.14 (shown bottom left), slowly, as the error shrinks only with the square root of the throws |
| `hilbert`  | Hilbert's space-filling curve drawing itself, orders 1 to 4, coloured along its length: four copies of the last order joined into one line through every cell, so what's close on the line stays close in the square |
| `peano`    | Peano's space-filling curve (1890), orders 1 and 2: a zigzag through the nine parts of the square, each a copy of the whole |
| `tesseract` | A four-dimensional cube turning through the fourth dimension, seen in perspective twice (4D to 3D to the picture): the inner cube is its far end, and grows and swaps with the outer one. Edges are coloured by axis, purple for the fourth |
| `sieve`    | The sieve of Eratosthenes on 1 to 400, twenty to a row: each prime lights up and crosses out its multiples in its own colour (2 in columns, 3 on diagonals). What's left at the end, in white, are the primes |
| `collatz`  | Collatz sequences: halve an even number, otherwise triple it and add one. Famous and random starts are drawn step by step (height on a log scale, orange after tripling) until they reach 1, as every number ever tried has |
| `pascal`   | Pascal's triangle a row at a time, coloured by the remainder mod 2 (Sierpinski's triangle), then 3 to 7 |
| `pythagoras` | Pythagoras' theorem by rearrangement: four right triangles in a square leave a square on the hypotenuse (purple). Slid around without turning, the same triangles leave a square on each of the other two sides (red and blue), so a² + b² = c² |
| `snowflake` | A snowflake growing by Reiter's model of ice in vapour on a hexagonal grid, in a different air each time: broad plates or feathery branches. Coloured by when the ice froze, white at the heart to violet at the newest tips |
| `countdown` | Days to Christmas in big gold digits under a twinkling star, the hours and minutes below, and a row of lights emptying minute by minute. On Christmas Day, a tree |
| `wreath`   | Today's Advent wreath with each flame flickering on its own, a draught bending them now and then, and snow drifting down |
| `snowfall` | Snow falling on a village at night and settling, windows lighting up and going dark, and now and then a sleigh |

### Machines

Engines in cross-section, each moving as the real mechanism does: pistons follow the
crank-slider formula and the Wankel's rotor keeps its tips on the housing's
epitrochoid. The gas is coloured by its temperature from a simple ideal-gas cycle
(squeezed and expanded adiabatically, heated by the burn): blue when fresh, violet
when squeezed, yellow while it burns, red as it expands and magenta as exhaust.
White dots show gas flowing through the ports.

| Name        | What you see |
|-------------|--------------|
| `otto`      | A four-stroke petrol engine: the intake valve drops and blue charge flows in, the piston squeezes it (it warms to violet), the spark starts a flame front that sweeps the cylinder, the hot gas drives the piston down and cools, and the rising piston pushes it out of the exhaust. Two turns of the crank per cycle |
| `diesel`    | The same engine as a diesel: it draws in only air and squeezes it twice as hard (18:1), so the air gets hot enough that fuel sprayed in (green) lights in several places at once, with no spark |
| `twostroke` | A two-stroke with no valves: going down, the piston uncovers the exhaust port and then the transfer port, and fresh charge from the crankcase sweeps the burnt gas out (a little escapes with it, which is why two-strokes smoke). Going up, it squeezes the charge while the crankcase sucks more in past a reed valve. A bang every turn |
| `wankel`    | A Wankel rotary engine: the triangular rotor turns at a third of the shaft's speed, and each of its three faces carries a pocket of gas through all four strokes, past the ports at the top and the two spark plugs at the bottom |
| `inline4`   | Four cylinders firing in the order 1-3-4-2, half a turn apart, so one is always pushing. The outer pair move together, and so do the inner pair |
| `radial`    | A seven-cylinder radial engine, every piston linked to one crank pin. Firing every other cylinder (1-3-5-7-2-4-6) spaces the bangs evenly over two turns, which only works with an odd number of cylinders |
| `jet`       | A turbojet from the side: the compressor squeezes the air (it slows, crowds together and warms), fuel burns in it, and the hot gas spins the turbine, which drives the compressor through the shaft, before it rushes out of the nozzle: the Brayton cycle |
| `stirling`  | An alpha Stirling engine that runs on heat from outside. The same gas shuttles through a regenerator between a hot cylinder over a flame and a cold one with fins. The hot piston is a quarter turn ahead, so the gas expands while it's mostly hot and is squeezed while it's mostly cold |
| `steam`     | A double-acting steam engine: live steam (orange) from the chest above pushes the piston one way, then the other. The slide valve, driven ahead of the crank, lets steam into one end while the other end's spent steam (blue) escapes; it cuts the steam off early, and the steam does the rest of the work expanding |
| `rocket`    | A rocket engine's de Laval nozzle: hot gas from the chamber speeds up as the nozzle narrows, reaches the speed of sound exactly at the throat and, unlike water in a hose, speeds up further as it widens, cooling as it goes. Below, shock diamonds in the jet |
| `gears`     | Planetary gears: the sun (yellow) drives, the ring (white) is held, and three planets roll round between them, turning the carrier a quarter as fast as the sun, as in an automatic gearbox's first gear |
| `escapement` | A pendulum clock's anchor escapement: the anchor (red) rocks with the pendulum and lets the escape wheel slip forward half a tooth at each tick, the pallet it lands on flashing |
| `geneva`    | A Geneva drive: a wheel turning steadily slides its pin into a slot once a turn and turns the Geneva wheel a quarter turn, then a lock holds it still. One quarter is marked so you can count the steps, as in a film projector |
| `peaucellier` | Peaucellier's linkage (1864), the first to draw an exact straight line with only bars and pins: the rhombus puts its far corner at the inverse of its near corner, so a circle through the pivot becomes a line (green) |
| `jansen`    | One leg of Theo Jansen's Strandbeest, eleven bars of his "holy numbers" driven by one crank: the foot runs along the ground in a nearly flat line, then lifts and swings back (its path in green) |
| `generator` | An AC generator: a coil turning between a magnet's north (red) and south (blue) poles. The voltage is biggest when the coil's sides cut across the field and changes sign each half turn; below, the sine wave it makes |
| `dcmotor`   | A DC motor: current through the coil between the magnet's poles pushes one side up and the other down. Every half turn the commutator swaps the coil's ends (white), so the push never turns back; the graph shows the turning force, humps that never go below zero |
| `differential` | A car from above, weaving: in a bend the outer rear wheel's tread runs faster than the inner one's, and the spider gear's dot in the differential spins to make up the difference; on the straight it stands still |
| `boxer`     | A boxer twin seen along its crankshaft: the pistons move out and in together, so their shaking cancels, and fire a turn apart; the strip below shows the even beat |
| `vtwin`     | A 45° V-twin on one crank pin: the bangs come 405° and then 315° apart, the uneven beat of a big motorbike, shown in the strip along the top |

### Life

| Name        | What you see |
|-------------|--------------|
| `epidemic`  | The SIR model in a town, a pixel a person: the infected (red) pass it to their neighbours and now and then to someone far off, then recover (green); below, the shares over time. One run nobody is vaccinated and it sweeps the town; the next, 70% are (purple) and it fizzles out: herd immunity |
| `predators` | Lotka and Volterra's rabbits (green) and foxes (red): rabbits boom, foxes follow, rabbits crash, foxes starve, round and round. Above, the numbers over time; below, one against the other on its closed loop |
| `dna`       | DNA replication: the double helix turning, its base pairs coloured (A with T, G with C), unzipped from the top; on each freed half a new strand (cyan) is built from matching bases, so each copy is half old, half new |

### Ambient

| Name       | What you see |
|------------|--------------|
| `life`     | The Game of Life on a board whose edges wrap round, cells ageing from white through cyan to red, with fresh cells dropping in when it goes stale |
| `aurora`   | Northern lights as they look: a calm green curtain whose lower edge folds in long, slow waves, with straight rays slowly growing and shrinking and turning yellow-green towards their tips. In a substorm it brightens and reaches higher, while pink flickers along the lower edge and red and violet dance above |
| `aquarium` | Four fish wandering on their own through water that deepens from azure to blue |
| `matrix`   | Digital rain whose streams respawn at new speeds |
| `spiral`   | The rainbow spiral, turning smoothly |

### Why some loops stay loops

A stream costs one Bluetooth packet per frame for every 79 changed pixels, and the
light manages 10 to 45 packets a second. A scene that changes most of the picture
every frame, like `plasma`, `tunnel` or `kerr`, would crawl at a few frames a
second, so those are better as loops that the light plays at full speed. The other
way round, the live scenes can't be cut down to 8 frames without losing what makes
them interesting, so they stay live.
