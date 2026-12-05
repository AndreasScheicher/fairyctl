"""The background to each scene: the idea behind it, where it comes from and why it
matters, a few sentences each. The web app shows it under the scene's one-line
`about`; docs/scenes.md says what you see. Keyed by catalog id (`physics/lorenz`) or
`live/<name>`.
"""

from __future__ import annotations

BACKGROUND: dict[str, str] = {
    # Earth -----------------------------------------------------------------------
    "live/earth": (
        "The Earth turns once in 23 hours 56 minutes relative to the stars, eastwards, "
        "which is why the Sun rises in the east. A third of the land is desert and a "
        "tenth lies under ice."
    ),
    "live/nightside": (
        "Day and night are split by the terminator, a great circle that the Sun's "
        "position moves round the globe at about 1670 km/h at the equator. Because the "
        "Earth's axis is tilted by 23.4 degrees, in December the Antarctic stays in "
        "sunlight all day while the Arctic stays dark: the reason for the seasons."
    ),
    "live/weather": (
        "Open-Meteo blends the forecasts of national weather services, made by solving "
        "the equations of fluid motion for the atmosphere on a global grid. Clouds "
        "drift with the real wind, and the hours ahead come from the same models "
        "meteorologists use."
    ),
    "live/globe": (
        "The Sun heats the tropics most, and the air carries that heat towards the "
        "poles. Look for the band of cloud near the equator where warm air rises, the "
        "clear subtropics where it sinks again over the great deserts, and the storm "
        "tracks further out. On land the warmth follows the Sun round each day; the "
        "sea barely changes. Ten kilometres up, the jet stream blows west to east at "
        "up to 400 km/h, meandering in great waves that steer the storms below."
    ),
    "live/now": (
        "Everything here is happening as you watch: the cities' lights come on as the "
        "line of sunset sweeps west over them, and the clouds and rain are the "
        "models' picture of this hour. The space station starts where it is now and "
        "races round 300 times faster than life, ahead along its path: it comes round "
        "every 92 minutes, and the Earth turns beneath, so each pass is further west."
    ),
    "live/clouds": (
        "At any moment about two thirds of the Earth is under cloud. Clouds reflect "
        "sunlight back to space, cooling the planet by day, and hold its warmth in by "
        "night. Look for the band of thunderstorms near the equator, the storms "
        "swirling through the middle latitudes, and the clear skies over the deserts."
    ),
    "live/currents": (
        "The surface currents are driven by the winds: the trade winds push the water "
        "west along the equator, the westerlies push it east further out, and the "
        "Earth's spin bends them into great loops, the gyres. Round Antarctica, with "
        "no land in the way, the Antarctic Circumpolar Current carries over a hundred "
        "times as much water as all the world's rivers together."
    ),
    "live/satellites": (
        "There are now well over 10,000 working satellites, most of them Starlinks, "
        "launched since 2019 to bring the internet from about 550 km up; they go "
        "round in about 95 minutes. GPS satellites fly at 20,200 km, twice round a "
        "day in six planes, so that at least four are above every place at any time. "
        "The International Space Station has been crewed since 2000."
    ),
    "live/nukes": (
        "Over 2,000 nuclear weapons have been exploded, two of them in war, on "
        "Hiroshima and Nagasaki in August 1945. The largest, the Soviet Tsar Bomba of "
        "1961, released 50 megatons, over 3,000 times Hiroshima's bomb. The Partial "
        "Test Ban Treaty of 1963 moved most tests underground; the Comprehensive Test "
        "Ban Treaty of 1996 has been signed by most countries but never came into force."
    ),
    "live/wars": (
        "The two world wars killed perhaps 15 to 20 million and 70 to 85 million "
        "people. Since 1945 most wars have been civil wars, fought within one country, "
        "often for decades, and most of their dead were civilians. The wars here are "
        "chosen by hand from standard histories, each shown at a few places where "
        "most of the fighting was."
    ),
    "live/quakes": (
        "The Earth's surface is a dozen or so plates that move a few centimetres a "
        "year, about as fast as fingernails grow. Where they grind past or dive "
        "under one another, strain builds up until the rock slips: an earthquake. "
        "Each step in magnitude releases about 32 times more energy. Deep quakes, "
        "down to 700 km, happen only where an ocean plate sinks into the mantle, "
        "as under Tonga, Japan and the Andes."
    ),
    "live/warming": (
        "NASA's GISTEMP combines thousands of weather stations on land with sea "
        "temperatures measured by ships and buoys, compared with the average of "
        "1951-1980. The world is now about 1.2 degrees warmer than then, and 2024 was "
        "the warmest year on record. The Arctic warms several times faster than the "
        "rest: as snow and sea ice melt, the darker ground and water beneath soak up "
        "more sunlight."
    ),
    "live/daynight": (
        "The Sun's position comes from the Astronomical Almanac's low-precision "
        "formulas, good to about a hundredth of a degree. Twilight is the band where "
        "the Sun is less than 18 degrees below the horizon: the sky still glows from "
        "sunlight scattered high in the atmosphere."
    ),
    "live/daylapse": (
        "A day compressed into 24 seconds shows the terminator sweeping west at 15 "
        "degrees an hour. Its tilt against the equator changes with the seasons: "
        "straight up and down only at the equinoxes in March and September."
    ),
    "live/moon": (
        "The Moon's phase is the angle between the Sun and the Moon as seen from "
        "Earth: we see the half of its lit side that faces us. It takes 29.5 days to "
        "go from new to new, and it rises about 50 minutes later each day as it moves "
        "east along its orbit."
    ),
    "live/iss": (
        "The International Space Station orbits about 420 km up at 7.7 km/s, once "
        "every 92 minutes, so it sees 16 sunrises a day. Its orbit is tilted 51.6 "
        "degrees to the equator, which is why its track snakes between those "
        "latitudes and shifts west with each pass as the Earth turns beneath it."
    ),
    "live/orrery": (
        "An orrery is a model of the Solar System, named after an Earl of Orrery who "
        "had one built in 1713. The planets' positions come from JPL's approximate "
        "orbital elements: each orbit is an ellipse, and Kepler's equation says where "
        "along it a planet is on any date."
    ),
    "live/daylight": (
        "How long the day lasts depends on latitude and the Sun's declination, its "
        "height above the equator, which swings between +23.4 and -23.4 degrees over "
        "the year. Near the equinoxes the days change fastest, by several minutes a "
        "day at high latitudes; near the solstices they barely change."
    ),
    "live/tides": (
        "Tides are raised by the Moon's gravity and, a little less, the Sun's: they "
        "stretch the oceans into two bulges that the Earth turns under, giving two "
        "high tides a day, about 50 minutes later each day. When the Sun and Moon line "
        "up at new and full Moon, the tides are biggest: spring tides."
    ),
    # Space -----------------------------------------------------------------------
    "live/mercury": (
        "Mercury turns once every 59 days, exactly three times for every two orbits of "
        "the Sun, so from noon to noon takes 176 Earth days. With almost no air, its "
        "craters stay as they formed for billions of years; the bright rays are debris "
        "thrown out by young impacts. MESSENGER mapped all of it from 2011 to 2015."
    ),
    "live/venus": (
        "Venus turns backwards, once in 243 days, more slowly than it goes round the "
        "Sun. Its clouds of sulphuric acid race round much faster, in about four days. "
        "Beneath them the air is 92 times as heavy as ours and hot enough to melt "
        "lead, at 465 degrees."
    ),
    "live/mars": (
        "A day on Mars lasts 24 hours 37 minutes, and its axis is tilted by 25 degrees, "
        "so it has seasons like ours. The dark areas are bare volcanic rock, the red is "
        "fine dust rich in iron oxide, and the polar caps are water ice, covered in "
        "winter by frozen carbon dioxide."
    ),
    "live/jupiter": (
        "Jupiter turns in under 10 hours, the fastest of the planets, which flattens it "
        "by 6.5 percent. Its pale zones are rising ammonia clouds and the darker belts "
        "sinking gas. The Great Red Spot is a storm wider than the Earth, watched "
        "since at least 1830."
    ),
    "live/saturn": (
        "Saturn is the flattest planet and lighter than water for its size. Its rings "
        "are mostly ice, 280,000 km across but mostly only about ten metres thick, and "
        "the Cassini division between them is kept clear by the pull of the moon "
        "Mimas. Twice in each 29-year orbit we see them edge on."
    ),
    "live/uranus": (
        "Uranus lies on its side, its axis tilted by 98 degrees, probably knocked over "
        "by a giant impact, so each pole gets 42 years of sunlight and then 42 of "
        "darkness. Methane in its air absorbs red light, making it blue-green. Its "
        "narrow rings were found in 1977, when they dimmed a star passing behind them."
    ),
    "live/neptune": (
        "Neptune was found in 1846 where Le Verrier calculated a planet must be from "
        "the way something tugged at Uranus. It has the fastest winds in the Solar "
        "System, up to 2,000 km/h. Voyager 2, the only spacecraft to visit, saw a "
        "Great Dark Spot in 1989 that had gone five years later."
    ),
    "live/milkyway": (
        "No one can photograph our galaxy from outside, so its map comes from "
        "distances to star-forming regions inside it, measured by radio telescopes "
        "spread across the Earth. It is a barred spiral about 100,000 light years "
        "across. The Sun takes about 225 million years to go round, and the arms are "
        "waves of crowding that stars pass through, not fixed things."
    ),
    # Physics ---------------------------------------------------------------------
    "live/pendulum": (
        "A double pendulum follows exact, deterministic laws, yet the tiniest "
        "difference in where it starts grows exponentially until the motion is "
        "unpredictable. This sensitivity to initial conditions is what chaos means, "
        "and it's why weather can't be forecast more than a couple of weeks ahead."
    ),
    "live/lorenz": (
        "Edward Lorenz found this attractor in 1963 in a three-equation model of air "
        "convection. The path never repeats and never crosses itself, flipping between "
        "the two wings unpredictably: the first strange attractor, and the origin of "
        "the 'butterfly effect'."
    ),
    "physics/lorenz": (
        "Edward Lorenz found this attractor in 1963 in a three-equation model of air "
        "convection. Two points starting side by side end up on opposite wings: the "
        "first strange attractor, and the origin of the 'butterfly effect'."
    ),
    "live/ising": (
        "The Ising model is a grid of tiny magnets that each prefer to point like "
        "their neighbours, while heat flips them at random. Below the critical "
        "temperature (about 2.27 in its units) order wins and the whole grid "
        "magnetises; at the critical point, domains of every size appear at once, the "
        "hallmark of a phase transition."
    ),
    "live/turing": (
        "In 1952 Alan Turing proposed that two chemicals reacting and spreading at "
        "different speeds can turn an even mixture into spots and stripes. The "
        "Gray-Scott model is one such system, and the same idea is thought to pattern "
        "zebrafish stripes, leopard spots and the ridges of fingerprints."
    ),
    "live/brownian": (
        "In 1827 Robert Brown saw pollen grains jiggling in water. In 1905 Einstein "
        "explained it as the kicks of unseen molecules, and predicted how far a grain "
        "wanders: in proportion to the square root of time. Jean Perrin's "
        "measurements of it convinced the last sceptics that atoms are real."
    ),
    "live/pond": (
        "The wave equation says each point of the surface accelerates towards the "
        "average of its neighbours. That one rule makes rings spread at a steady "
        "speed, pass through each other unchanged and add up where they overlap: "
        "superposition, which holds for light and sound too."
    ),
    "live/flames": (
        "A classic demo-scene effect that is also a crude physics model: heat rises "
        "by advection (each pixel takes the heat from below), spreads sideways by "
        "diffusion and is lost by cooling. Real fire simulations solve the same three "
        "processes with much finer grids."
    ),
    "physics/flames": (
        "Heat rises by advection, spreads sideways by diffusion and is lost by "
        "cooling: the same three processes that full fire simulations solve on much "
        "finer grids."
    ),
    "live/blackhole": (
        "Nothing escapes a black hole from inside its event horizon, so it casts a "
        "shadow on the glowing gas around it, about 2.6 times wider than the horizon "
        "because light is bent round it. Gas coming towards us looks brighter, "
        "beamed by its speed near that of light: the lopsided ring the Event Horizon "
        "Telescope photographed in 2019."
    ),
    "physics/blackhole": (
        "A black hole casts a shadow on the glowing gas around it, about 2.6 times "
        "wider than its event horizon because light is bent round it. Gas coming "
        "towards us looks brighter, beamed by its speed: the lopsided ring the Event "
        "Horizon Telescope photographed in 2019."
    ),
    "live/vortex": (
        "When a fluid flows past a cylinder fast enough, whirls peel off alternately "
        "from each side: a von Karman vortex street. It's why wires hum in the wind "
        "and tall chimneys have spiral strakes, and it shows up in clouds downwind of "
        "islands."
    ),
    "physics/vortex": (
        "Whirls peeling off alternately from each side of a cylinder make a von "
        "Karman vortex street. It's why wires hum in the wind, and it shows up in "
        "clouds downwind of islands."
    ),
    "live/ripples": (
        "Where crest meets crest the waves add up; where crest meets trough they "
        "cancel. The dark lines of cancellation fan out from between the sources, "
        "and their spacing gives away the wavelength, which is how Thomas Young "
        "measured the wavelength of light."
    ),
    "physics/ripples": (
        "Where crest meets crest the waves add up; where crest meets trough they "
        "cancel, leaving dark lines that fan out from between the sources."
    ),
    "physics/doubleslit": (
        "Thomas Young's double slit (1801) showed that light is a wave: the two "
        "openings act as sources whose waves interfere into bright and dark fringes. "
        "Done one particle at a time with electrons, the same fringes still build up, "
        "the central mystery of quantum mechanics."
    ),
    "live/pendulumwave": (
        "A pendulum's period depends only on its length, so each one here is cut to "
        "swing once more than the one above in the time the pattern takes to repeat. "
        "They drift into travelling waves and seeming chaos, yet all come back in line: "
        "the patterns are just beats between steady rhythms."
    ),
    "live/standing": (
        "A string fixed at both ends can only vibrate in whole numbers of half "
        "waves: its harmonics. The nodes never move, and mode n vibrates n times as "
        "fast as the first. Which harmonics a string plays, and how strongly, is what "
        "makes a violin sound different from a guitar."
    ),
    "live/chladni": (
        "In 1787 Ernst Chladni drew a bow along the edge of a plate strewn with sand. "
        "The plate vibrates in a pattern of its own for each note, and the sand is "
        "shaken off the moving parts until it rests on the nodal lines. Violin makers "
        "still use it to tune the plates of their instruments."
    ),
    "live/doppler": (
        "A moving source squeezes the waves ahead of it and stretches those behind: "
        "the rising then falling pitch of a passing siren, and the redshift that "
        "shows distant galaxies flying away. Faster than sound, the wavefronts pile "
        "up into a cone, the shock wave heard as a sonic boom."
    ),
    "live/kepler": (
        "Kepler's second law (1609): a line from the Sun to a planet sweeps out equal "
        "areas in equal times, so a planet hurries when close and dawdles when far. "
        "Newton later showed it follows from gravity pulling straight towards the Sun, "
        "as the conservation of angular momentum."
    ),
    "live/gas": (
        "Start every molecule at the same speed, let them collide, and the speeds "
        "always spread into the same curve, found by Maxwell in 1860 and explained by "
        "Boltzmann. Temperature is just the average energy of this motion, and the "
        "curve's spread is why some water evaporates even below boiling."
    ),
    "live/optics": (
        "Light slows down in glass, so it bends at the surface (Snell's law). Going "
        "from glass to air it bends away from the normal, and beyond the critical "
        "angle, about 42 degrees for glass, it can't get out at all and is totally "
        "reflected. Optical fibres carry the internet this way."
    ),
    "live/decay": (
        "No one can predict when one radioactive atom will decay, yet a crowd of them "
        "halves at a steady rate, its half-life. That makes decay a clock: carbon-14's "
        "5730-year half-life dates bones and wood, and uranium's dates the Earth "
        "itself at 4.5 billion years."
    ),
    "live/fission": (
        "When a uranium-235 nucleus absorbs a neutron it splits, releasing energy and "
        "two or three more neutrons. If on average more than one of those splits "
        "another nucleus, the reaction grows: that's criticality. Reactors hold it at "
        "exactly one with control rods; bombs let it run away."
    ),
    "live/rainbow": (
        "Descartes found the rainbow's angle in 1637 by tracing rays through a glass "
        "globe of water, and Newton explained its colours. Every drop sends the bow's "
        "light back at about 42 degrees from the point opposite the Sun, so everyone "
        "sees their own rainbow, centred on the shadow of their head. A second "
        "reflection inside the drops makes the fainter outer bow, its colours reversed, "
        "and a third sends light back towards the Sun, where its glare hides it: it "
        "was first photographed in 2011."
    ),
    "live/lens": (
        "The lens equation, 1/u + 1/v = 1/f, follows from Snell's law at the lens's "
        "two curved faces. An object between one and two focal lengths away gives a "
        "bigger image, as in a projector; further away, a smaller one, as in a camera "
        "or the eye. Closer than one focal length there is no image to catch: the "
        "lens becomes a magnifying glass."
    ),
    # Quantum ---------------------------------------------------------------------
    "live/schrodinger": (
        "Schrodinger's equation (1926) says how a particle's wavefunction evolves. "
        "Its magnitude squared is the probability of finding the particle there, and "
        "its phase (the colour) makes it interfere with itself. A measurement finds "
        "the particle at one spot at random, and the wave starts again from there."
    ),
    "live/tunnelling": (
        "A ball can't roll over a hill higher than its energy, but a quantum particle "
        "can leak through: its wave dies away exponentially inside the barrier, and "
        "if the barrier is thin, some gets out the other side. Tunnelling powers the "
        "Sun's fusion, flash memory and scanning tunnelling microscopes."
    ),
    "live/grover": (
        "Grover's algorithm (1996) finds one marked item among N in about the "
        "square root of N steps, where a classical search needs N/2 on average. Each "
        "round flips the marked amplitude's sign, then reflects all amplitudes about "
        "their mean, pumping probability into the answer."
    ),
    "quantum/grover": (
        "Grover's algorithm finds one marked item among N in about the square root of "
        "N steps. Each round flips the marked amplitude's sign, then reflects all of "
        "them about their mean, pumping probability into the answer: 96% of it after "
        "three rounds for 16 items."
    ),
    "live/shor": (
        "Peter Shor showed in 1994 that a quantum computer could factor large numbers "
        "quickly, which would break the RSA encryption that protects much of the "
        "internet. The trick is finding the period of a^x mod N with the quantum "
        "Fourier transform; the factors follow from it with ordinary arithmetic."
    ),
    "live/qwalk": (
        "A classical random walker drifts about the square root of the number of "
        "steps from where it started. A quantum walker goes down every path at once, "
        "and interference pushes it outwards, so it spreads in proportion to the "
        "steps: quadratically faster, the basis of several quantum algorithms."
    ),
    "live/secret": (
        "Bernstein-Vazirani (1993): a black box hides a string of bits, and each "
        "classical question reveals only one of them. Put into superposition, a "
        "quantum computer asks about all of them in a single query, and Hadamard "
        "gates turn the phases it gets back into the whole answer."
    ),
    "live/teleport": (
        "Quantum teleportation (1993, first done in 1997) moves a qubit's state using "
        "a shared entangled pair and two ordinary bits. Nothing travels faster than "
        "light, since Bob needs Alice's bits to fix up his qubit, and the original is "
        "destroyed in the process, as the no-cloning theorem demands."
    ),
    "live/orbitals": (
        "The hydrogen atom is one of the few systems whose Schrodinger equation can "
        "be solved exactly. Its orbitals aren't paths but clouds of probability, with "
        "nodes where the electron is never found, and their shapes explain the "
        "periodic table and how atoms bond."
    ),
    "live/cat": (
        "A cat state is a light field in two opposite states at once, like "
        "Schrodinger's cat. Its Wigner function, a quantum version of a map of "
        "position and momentum, goes negative (blue) in the fringes between the two "
        "blobs: proof that no classical picture can describe it."
    ),
    "quantum/cat": (
        "A cat state is a light field in two opposite states at once. Its Wigner "
        "function goes negative (blue) in the fringes between the two blobs: proof "
        "that no classical picture can describe it."
    ),
    "quantum/kerr": (
        "In a Kerr medium light's phase shifts with its intensity, so a coherent "
        "state smears round a circle. At exact fractions of the revival time it "
        "splits into cat states of several parts, and then reassembles perfectly: "
        "seen in superconducting circuits in 2013."
    ),
    "quantum/revival": (
        "A particle in a box has energies in the ratio 1, 4, 9, 16 ..., so after a "
        "fixed time every component is back in step and the packet reforms exactly. "
        "At simple fractions of that time it reappears as a few copies of itself: "
        "fractional revivals."
    ),
    "live/entangle": (
        "Two entangled qubits share one state that can't be split into a state for "
        "each: on its own, each one looks like a random coin. That's why their Bloch "
        "vectors shrink to nothing as the entanglement entropy rises. Einstein called "
        "it 'spooky action at a distance'."
    ),
    "quantum/entangle": (
        "Two entangled qubits share one state that can't be split into a state for "
        "each, so each Bloch vector shrinks as the entanglement entropy rises."
    ),
    # Christmas -------------------------------------------------------------------
    "live/wreath": (
        "The Advent wreath began in 1839 in Hamburg, where Johann Hinrich Wichern "
        "lit a candle each day on a cartwheel for the children of his orphanage. "
        "Today it has four candles, one more lit each Sunday before Christmas."
    ),
    "live/snowflake": (
        "Every snowflake is hexagonal because water molecules freeze into a "
        "hexagonal lattice. Whether it grows into a plate or a branching star depends "
        "on the temperature and humidity it meets, which is why no two are alike. "
        "Reiter's model captures this with vapour diffusing across a hexagonal grid."
    ),
    "live/snowfall": (
        "Snowflakes fall at about 1 m/s, slowly enough to drift in the slightest "
        "breeze. Fresh snow is up to 95% air, which is why it muffles sound and "
        "makes a snowy village so quiet."
    ),
    "live/countdown": (
        "Christmas is on 25 December in most of the world, but on 7 January in "
        "churches that still follow the Julian calendar, which now runs 13 days "
        "behind the Gregorian one."
    ),
    # Maths -----------------------------------------------------------------------
    "live/fourier": (
        "Joseph Fourier claimed in 1807 that any shape or signal can be built from "
        "circles turning at whole-number speeds. Chaining the circles of a shape's "
        "Fourier transform traces it out, as Ptolemy's epicycles traced the planets. "
        "The same maths compresses music into MP3s and pictures into JPEGs."
    ),
    "live/julia": (
        "Gaston Julia studied these sets in 1918, long before computers could draw "
        "them. For each c, iterate z to z squared plus c: the points that never "
        "escape form the Julia set. It's connected exactly when c lies in the "
        "Mandelbrot set, and crumbles into dust when c leaves it."
    ),
    "live/newton": (
        "Newton's method finds a root by sliding down the tangent again and again. "
        "Which root a starting guess ends up at is wildly sensitive near the borders, "
        "and the borders are fractal: wherever two basins meet, the third is there "
        "too."
    ),
    "live/chaosgame": (
        "Michael Barnsley's chaos game: jump halfway to a random corner, again and "
        "again. The randomness cancels out, and the points land only on the "
        "Sierpinski triangle, the attractor of the three halving maps. The same "
        "trick draws any self-similar fractal."
    ),
    "live/mandelbrot": (
        "The Mandelbrot set is every c for which z to z squared plus c, starting at "
        "0, stays bounded. Benoit Mandelbrot first drew it in 1980. Its boundary is "
        "infinitely detailed, and diving in turns up tiny copies of the whole set "
        "along with spirals and seahorses."
    ),
    "live/burningship": (
        "The Burning Ship (1992) is the Mandelbrot formula with the absolute values "
        "taken before each squaring. That small change breaks the symmetry, and the "
        "set looks like a burning ship, with an armada of smaller ships along its "
        "mast."
    ),
    "live/lyapunov": (
        "The Lyapunov exponent measures how fast nearby starts drift apart: "
        "negative means order, positive means chaos. Mario Markus made these images "
        "in 1990 by switching the logistic map's growth rate between two values in a "
        "fixed sequence."
    ),
    "live/bifurcation": (
        "The logistic map x to rx(1-x) is a toy model of a population. As the growth "
        "rate r rises, its long-run value splits into 2, 4, 8 ... values, ever "
        "faster, until chaos at r = 3.57. The ratio between splits is always 4.669, "
        "Feigenbaum's constant, for any map of this shape."
    ),
    "live/clifford": (
        "Clifford Pickover's attractors come from two lines of sines and cosines: "
        "feed a point in, plot the result, repeat. With most settings the points "
        "never repeat but stay on an intricate shape, a strange attractor."
    ),
    "live/lsystem": (
        "The biologist Aristid Lindenmayer invented these rewriting rules in 1968 to "
        "model how plants grow. Each generation replaces every symbol by a short "
        "string, and drawing the result with a turtle pen gives branches, ferns and "
        "fractal curves."
    ),
    "live/fern": (
        "Michael Barnsley showed in 1988 that four simple maps, each shrinking and "
        "turning the leaf into one of its parts, describe a whole fern. Applied over "
        "and over, they draw a leaf made of smaller leaves. Self-similarity like this "
        "is common in nature."
    ),
    "live/apollonian": (
        "Apollonius of Perga asked which circles touch three given circles, around "
        "200 BC. Descartes' circle theorem (1643) gives the answer from their "
        "curvatures, and filling every gap with the largest circle that fits gives a "
        "fractal with infinitely many circles."
    ),
    "live/epicycles": (
        "Any closed outline can be traced by a chain of circles turning at "
        "whole-number speeds: its Fourier series. The first few circles give the "
        "rough shape and each extra one adds finer detail."
    ),
    "live/wolfram": (
        "An elementary cellular automaton sets each cell from itself and its two "
        "neighbours, with only 256 possible rules. Rule 30 looks random enough that "
        "Wolfram's software used it to make random numbers, and rule 110 can compute "
        "anything a computer can."
    ),
    "live/ant": (
        "Chris Langton's ant (1986) turns right on white, left on black, and flips "
        "the colour. Out of these two rules come about 10 000 steps of chaos and "
        "then, always so far, a highway. Nobody has proved that it must happen."
    ),
    "live/ulam": (
        "Stanislaw Ulam doodled this spiral during a boring talk in 1963. The primes "
        "cluster along diagonals, because some quadratic formulas give primes far "
        "more often than others; Euler's n squared + n + 41 gives 40 in a row."
    ),
    "live/fourierseries": (
        "Fourier showed that even a square wave, all sharp corners, is a sum of smooth "
        "sine waves. Each extra term hugs the square more closely, but next to the "
        "jumps it always overshoots by about 9%: the Gibbs phenomenon, which also "
        "makes ringing in compressed images."
    ),
    "live/galton": (
        "Francis Galton built this board in the 1870s. Each ball goes left or right at "
        "random at every peg, and the piles follow the binomial distribution, which "
        "for many rows is the bell curve. Adding up many small random effects gives a "
        "bell curve: the central limit theorem."
    ),
    "live/montecarlo": (
        "Throw darts at random into a square, and the share that lands inside the "
        "quarter circle is pi/4. Monte Carlo methods, named after the casino and "
        "developed for the first nuclear weapons, use chance like this to solve "
        "problems too hard to work out directly. The error shrinks only as one over "
        "the square root of the throws."
    ),
    "live/hilbert": (
        "David Hilbert described this curve in 1891: a single line that passes "
        "through every point of a square. Points close on the line stay close in the "
        "square, so it's used to store maps and images so that neighbours sit "
        "together in memory."
    ),
    "live/tesseract": (
        "A tesseract is to a cube what a cube is to a square: 16 corners, 32 edges and "
        "8 cubic cells. We can only see its shadow, so turning it through the fourth "
        "dimension makes the inner cube seem to swell and swap places with the outer "
        "one, though nothing changes shape."
    ),
    "live/sieve": (
        "Eratosthenes, who also measured the Earth, found primes over 2000 years ago "
        "by crossing out the multiples of each prime in turn. Whatever is left is "
        "prime, and you only need to sieve up to the square root of the limit: here "
        "the primes up to 19."
    ),
    "live/collatz": (
        "Halve an even number, triple an odd one and add one. Lothar Collatz "
        "conjectured in 1937 that every start reaches 1. It has been checked for "
        "every number up to 2 to the power 68, but no one can prove it."
    ),
    "live/pascal": (
        "Each number in Pascal's triangle is the sum of the two above it, and it "
        "counts the ways to choose k things from n. Colour it by the remainder after "
        "dividing by 2 and Sierpinski's triangle appears, a fact explained by "
        "Lucas' theorem."
    ),
    "live/pythagoras": (
        "The theorem was known to Babylonian scribes a thousand years before "
        "Pythagoras, and has hundreds of proofs. This one needs no algebra: the "
        "same four triangles leave the same empty area however they are arranged, "
        "so the square on the hypotenuse equals the other two squares together."
    ),
    "live/peano": (
        "Giuseppe Peano described his curve in 1890, to the surprise of mathematicians "
        "who had assumed a curve could never fill an area: its limit passes through "
        "every point of the square. Hilbert published his four-part version a year "
        "later. Such curves are used to store data so that points close in space stay "
        "close in memory."
    ),
    # Life ------------------------------------------------------------------------
    "live/epidemic": (
        "The SIR model (Kermack and McKendrick, 1927) sorts people into susceptible, "
        "infected and recovered. An outbreak grows while each case infects more than "
        "one other on average. Vaccinate enough people and each case finds too few "
        "to infect, so it dies out and protects the unvaccinated too: herd immunity."
    ),
    "live/predators": (
        "Alfred Lotka and Vito Volterra found in the 1920s that two simple equations, "
        "prey breeding and predators eating them, make both numbers cycle forever, "
        "the predators a quarter cycle behind. The Hudson's Bay Company's fur records "
        "of lynx and hares show cycles like these, about ten years long."
    ),
    "live/dna": (
        "Watson and Crick saw in 1953 that DNA's two strands pair A with T and G "
        "with C, so each strand holds all the information to rebuild the other. "
        "Meselson and Stahl showed in 1958 that each copy keeps one old strand and "
        "gains one new: semi-conservative replication."
    ),
    # Computing -------------------------------------------------------------------
    "live/sorting": (
        "Bubble sort and insertion sort compare neighbours and take about n squared "
        "steps. Quicksort and merge sort split the work in halves and take about "
        "n log n, which for a million items is tens of millions of steps instead of "
        "a trillion."
    ),
    "live/maze": (
        "Breadth-first search explores in rings of equal distance, so it is sure to "
        "find the shortest path. A* (1968) adds a guess of the distance still to go, "
        "which steers it towards the goal; satnavs and game characters find their "
        "way with variants of it."
    ),
    "live/adder": (
        "Computers add in binary just as we add on paper, column by column with a "
        "carry. A full adder is a few logic gates, and chaining them gives a "
        "ripple-carry adder; faster chips look ahead to compute the carries in "
        "parallel."
    ),
    "live/busybeaver": (
        "A busy beaver is the Turing machine with n states that runs longest before "
        "halting. The numbers grow faster than any computable function: the 5-state "
        "champion, proven only in 2024, runs 47 176 870 steps. Finding them in "
        "general is impossible, as Turing's halting problem shows."
    ),
    "live/boids": (
        "Craig Reynolds' boids (1986) follow three local rules: keep apart, match "
        "your neighbours' heading, and stay close. No bird leads, yet a flock "
        "emerges, an example of emergence. Films have used boids for crowds and "
        "flocks ever since Batman Returns."
    ),
    "live/hanoi": (
        "To move n discs, move n - 1 out of the way, move the biggest, and move the "
        "n - 1 back on top. That recursion takes 2 to the n minus 1 moves, and no "
        "solution is shorter: 63 for six discs, but 585 billion years for the "
        "legend's 64 at a move a second."
    ),
    "live/dijkstra": (
        "Edsger Dijkstra designed his shortest-path algorithm in 1956, in about twenty "
        "minutes, sitting on a cafe terrace in Amsterdam without pencil or paper. It "
        "works whenever no step costs less than nothing, and with a priority queue it "
        "is fast enough for route planners and for routing traffic on the internet."
    ),
    "live/bresenham": (
        "Jack Bresenham worked out his line algorithm at IBM in 1962 to drive a pen "
        "plotter, which could only step its pen a fixed distance at a time. It needs "
        "only adding and subtracting whole numbers, which made it fast on early "
        "computers, and graphics hardware still draws lines and circles this way."
    ),
    "live/hashtable": (
        "A hash table finds any item in about the same time however many it holds, "
        "which makes it one of the most used data structures. Hans Peter Luhn "
        "described the idea at IBM in 1953. The hash here multiplies by 2654435761, "
        "a prime close to 2 to the 32 divided by the golden ratio, which Knuth "
        "suggested because it spreads keys well."
    ),
    "live/bloom": (
        "Burton Bloom invented his filter in 1970 to save memory when hyphenating "
        "words. With m bits, k hashes and n items, a false positive comes about "
        "(1 - e^(-kn/m))^k of the time: here about 2 in 5 by the end. Browsers, "
        "databases and spell checkers use them to skip slow lookups for things that "
        "certainly aren't there."
    ),
    # Machines --------------------------------------------------------------------
    "live/otto": (
        "Nicolaus Otto built the first practical four-stroke engine in 1876: intake, "
        "compression, power and exhaust, two turns of the crank per cycle. Squeezing "
        "the charge before lighting it is what makes it efficient, and most petrol "
        "cars still work this way."
    ),
    "live/diesel": (
        "Rudolf Diesel's engine (1893) has no spark plug: squeezing air about 18 times "
        "heats it past 500 C, hot enough to light fuel sprayed into it. The higher "
        "compression makes diesels more efficient than petrol engines, which is why "
        "trucks and ships use them."
    ),
    "live/twostroke": (
        "A two-stroke engine fires every turn instead of every other, using ports in "
        "the cylinder wall instead of valves. That makes it light and simple, good "
        "for chainsaws and mopeds, but some fresh fuel escapes with the exhaust, "
        "which is why they smoke."
    ),
    "live/wankel": (
        "Felix Wankel's rotary engine (1957) has no pistons going up and down: a "
        "triangular rotor turns inside an epitrochoid housing, and its three faces "
        "each go through all four strokes. It's small and smooth, and Mazda raced "
        "one to win Le Mans in 1991."
    ),
    "live/inline4": (
        "Most cars have four cylinders in a row on one crankshaft. Firing them in the "
        "order 1-3-4-2, half a turn apart, means one is always on its power stroke, "
        "and the pistons largely balance each other out."
    ),
    "live/radial": (
        "Radial engines powered most aircraft until jets: their cylinders sit in a "
        "ring, cooled by the air rushing past. With an odd number of cylinders, "
        "firing every other one spaces the power strokes evenly over two turns."
    ),
    "live/jet": (
        "A jet engine runs the Brayton cycle: squeeze the air, burn fuel in it, and "
        "let the hot gas spin a turbine that drives the compressor before it rushes "
        "out of the nozzle. Frank Whittle and Hans von Ohain invented it independently "
        "in the 1930s; Newton's third law does the rest."
    ),
    "live/stirling": (
        "Robert Stirling patented his engine in 1816. The gas never leaves it: it "
        "shuttles between a hot and a cold space, expanding when hot and squeezed "
        "when cold, so it runs on any heat from outside, even sunlight. In theory it "
        "reaches the highest efficiency physics allows, the Carnot limit."
    ),
    "live/steam": (
        "James Watt's double-acting engine (1780s) let steam push the piston both "
        "ways, and with his separate condenser it made steam power cheap enough to "
        "drive the Industrial Revolution. Cutting the steam off early and letting it "
        "expand gets more work from every puff."
    ),
    "live/rocket": (
        "Gustaf de Laval designed his nozzle for steam turbines in 1888. Gas below "
        "the speed of sound speeds up as a pipe narrows, but above it, it speeds up "
        "as the pipe widens, so the nozzle narrows to a throat where the flow reaches "
        "Mach 1 and then flares out. Every big rocket engine has one."
    ),
    "live/gears": (
        "Planetary gears fit many ratios into a small space: hold one of the sun, "
        "planets' carrier or ring, and the other two turn at a fixed ratio. "
        "Automatic gearboxes change gear by holding different parts, and the Antikythera "
        "mechanism used epicyclic gears 2000 years ago."
    ),
    "live/escapement": (
        "The escapement is the heart of a mechanical clock: it lets the gear train "
        "advance one tooth per swing of the pendulum, and gives the pendulum a small "
        "push to keep it going. The anchor escapement of about 1670 made clocks "
        "accurate to seconds a day."
    ),
    "live/geneva": (
        "A Geneva drive turns continuous rotation into precise steps, holding the "
        "output still between them. Film projectors used it to hold each frame still "
        "in front of the lamp before jumping to the next, 24 times a second."
    ),
    "live/peaucellier": (
        "For steam engines, a piston rod had to move in a straight line, but "
        "linkages could only make curves. Charles-Nicolas Peaucellier found the "
        "first exact solution in 1864, using geometric inversion: it turns a circle "
        "through the pivot into a straight line."
    ),
    "live/jansen": (
        "Theo Jansen's Strandbeests are wind-powered walking sculptures on Dutch "
        "beaches. He found the lengths of their 11 bars by an evolutionary computer "
        "search: the foot moves in a flat line along the ground and lifts on the way "
        "back, so the body glides without bobbing."
    ),
    "live/generator": (
        "Michael Faraday found in 1831 that a changing magnetic field makes a "
        "voltage in a wire. A coil turning between magnets cuts the field one way, "
        "then the other, so the voltage follows a sine wave: alternating current, "
        "which power stations make at 50 or 60 turns a second."
    ),
    "live/dcmotor": (
        "The commutator made practical electric motors possible: Thomas Davenport "
        "patented a DC motor with one in 1837. The turning force follows the sine of "
        "the coil's angle, so real motors use many coils at different angles to "
        "smooth it out. Run backwards, a motor is a generator: electric cars brake by "
        "charging their batteries."
    ),
    "live/differential": (
        "Without a differential, the wheels on an axle would scrub and skid round "
        "every corner, as the outer one has further to go. Onésiphore Pecqueur "
        "patented one for a steam carriage in 1827. Its catch: if one wheel slips on "
        "ice it spins freely and the other gets no drive, which limited-slip "
        "differentials fix."
    ),
    "live/boxer": (
        "Karl Benz built the first boxer engine in 1896. Its opposed pistons cancel "
        "each other's shaking without balance shafts, and its flat shape keeps the "
        "weight low, which is why Porsche, Subaru and BMW's motorcycles use them."
    ),
    "live/vtwin": (
        "A V-twin on one crank pin fires unevenly unless its V is 90 degrees apart, so "
        "the 45 degree V of a Harley-Davidson gives its famous loping beat. The narrow "
        "V keeps the engine slim enough to fit in a motorcycle's frame."
    ),
    # Ambient ---------------------------------------------------------------------
    "live/life": (
        "John Conway's Game of Life (1970) has two rules: a live cell with two or "
        "three neighbours survives, and a dead cell with exactly three is born. From "
        "them come gliders, oscillators and even working computers: Life can compute "
        "anything a computer can."
    ),
    "ambient/life": (
        "John Conway's Game of Life (1970): a live cell with two or three neighbours "
        "survives, and a dead cell with exactly three is born. These oscillators "
        "repeat every 8 generations, just what the light's 8 frames can hold."
    ),
    "live/aurora": (
        "Auroras glow where particles from the Sun, steered by the Earth's magnetic "
        "field, hit the upper atmosphere. Oxygen glows green about 100 to 200 km up "
        "and red higher still; nitrogen gives the pink lower edge. A substorm "
        "releases energy stored in the magnetic field, and the sky erupts."
    ),
    "live/startrails": (
        "The stars don't move: the Earth turns under them, once in 23 hours 56 "
        "minutes, so a long exposure draws them as arcs round the celestial pole. "
        "Polaris sits within a degree of the pole, so it hardly moves at all. Star "
        "colours give their temperature, blue-white hot to orange cool."
    ),
    "live/aquarium": (
        "Each fish wanders on its own, turning a little at random from moment to "
        "moment, a gentle random walk."
    ),
    "live/matrix": (
        "Digital rain was made famous by The Matrix (1999). Its look goes back to the "
        "green phosphor terminals of early computers."
    ),
    "live/spiral": (
        "An Archimedean spiral, whose arms are evenly spaced, turned at a steady "
        "speed with the hue going once round the colour wheel."
    ),
}
