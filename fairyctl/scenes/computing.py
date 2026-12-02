"""Computer science, live: searching a maze, adding in binary, Turing machines,
flocking and a recursive puzzle.

The Towers of Hanoi are drawn at any moment of their loop (see live.smooth); the
rest are generators of frames, the random ones seeded by a random.Random.
"""

from __future__ import annotations

import heapq
import math
import random
from collections.abc import Iterator

from fairyctl import render
from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, RGB, WHITE, hue
from fairyctl.scenes import ambient
from fairyctl.scenes.knobs import Knob, Settings

SIZE = curtain.CURTAIN_COLUMNS
LOOP = ambient.FRAMES  # a draw function's moments run from 0 to this, then repeat
Frames = Iterator[curtain.Grid]
Cell = tuple[int, int]


# Maze ------------------------------------------------------------------------------
#
# A maze carved by a depth-first walk that backs up from dead ends (the recursive
# backtracker), then solved from the top left to the bottom right. Breadth-first
# search spreads out evenly in every direction; A* heads for the goal first, guided
# by how far away it still is, and so looks at fewer cells. They take turns.

MAZE = 10  # cells a side; a cell is a pixel, with a pixel of wall or passage between
CARVED = hue(225)
SEARCH_STEPS = 2  # cells a frame
HOLD = 40


def _pixel(cell: Cell) -> Cell:
    return 2 * cell[0], 2 * cell[1]


def _between(a: Cell, b: Cell) -> Cell:
    return a[0] + b[0], a[1] + b[1]  # the passage pixel between two neighbouring cells


def carve(rng: random.Random) -> Iterator[tuple[set[frozenset[Cell]], Cell]]:
    """Carve a maze, yielding its passages (pairs of cells) and the cell being
    visited after each step."""
    passages: set[frozenset[Cell]] = set()
    stack = [(0, 0)]
    seen = {(0, 0)}
    while stack:
        x, y = stack[-1]
        options = [
            (x + dx, y + dy)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
            if 0 <= x + dx < MAZE and 0 <= y + dy < MAZE and (x + dx, y + dy) not in seen
        ]
        if options:
            step = rng.choice(options)
            seen.add(step)
            passages.add(frozenset(((x, y), step)))
            stack.append(step)
        else:
            stack.pop()
        yield passages, stack[-1] if stack else (0, 0)


def _neighbours(cell: Cell, passages: set[frozenset[Cell]]) -> list[Cell]:
    x, y = cell
    return [
        n
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))
        if frozenset((cell, n)) in passages
    ]


def search(
    passages: set[frozenset[Cell]], goal: Cell, guided: bool
) -> Iterator[tuple[Cell, dict[Cell, Cell | None]]]:
    """Search from the top left for `goal`, yielding each cell as it's explored with
    the cells each was reached from: breadth-first, or A* if `guided` (always the
    cell with the least steps so far plus distance still to go, as the crow walks)."""
    start = (0, 0)
    came: dict[Cell, Cell | None] = {start: None}
    steps = {start: 0}
    queue: list[tuple[int, int, Cell]] = [(0, 0, start)]
    order = 0
    while queue:
        _, _, cell = heapq.heappop(queue)
        yield cell, came
        if cell == goal:
            return
        for n in _neighbours(cell, passages):
            if n not in came:
                came[n] = cell
                steps[n] = steps[cell] + 1
                order += 1
                ahead = abs(goal[0] - n[0]) + abs(goal[1] - n[1]) if guided else 0
                heapq.heappush(queue, (steps[n] + ahead, order, n))


def maze(rng: random.Random) -> Frames:
    """A maze carved by a random depth-first walk (the white head backs up out of
    dead ends), then solved from top left to bottom right: breadth-first search,
    which spreads out evenly, and A*, which heads for the goal, taking turns. The
    explored cells are coloured by how far they are from the start; the way through
    is traced in white."""
    for run in range(10**9):
        canvas = render.Canvas()
        head = (0, 0)
        passages: set[frozenset[Cell]] = set()
        for passages, head in carve(rng):
            canvas = _maze_canvas(passages)
            canvas.set(*_pixel(head), WHITE)
            yield canvas.grid()
        canvas = _maze_canvas(passages)
        goal = (MAZE - 1, MAZE - 1)
        came: dict[Cell, Cell | None] = {}
        for i, (cell, came) in enumerate(search(passages, goal, guided=run % 2 == 1)):
            colour = hue(_depth(cell, came) * 4 % 360)
            canvas.set(*_pixel(cell), colour)
            before = came[cell]
            if before is not None:
                canvas.set(*_between(cell, before), colour)
            if i % SEARCH_STEPS == 0:
                yield canvas.grid()
        cell: Cell | None = goal
        while cell is not None:
            canvas.set(*_pixel(cell), WHITE)
            before = came[cell]
            if before is not None:
                canvas.set(*_between(cell, before), WHITE)
            cell = before
            yield canvas.grid()
        for _ in range(HOLD):
            yield canvas.grid()


def _depth(cell: Cell, came: dict[Cell, Cell | None]) -> int:
    depth = 0
    while came[cell] is not None:
        cell = came[cell]  # type: ignore[assignment]
        depth += 1
    return depth


def _maze_canvas(passages: set[frozenset[Cell]]) -> render.Canvas:
    canvas = render.Canvas()
    for pair in passages:
        a, b = tuple(pair)
        canvas.set(*_pixel(a), CARVED)
        canvas.set(*_pixel(b), CARVED)
        canvas.set(*_between(a, b), CARVED)
    return canvas


# Binary adder ------------------------------------------------------------------------
#
# Two numbers added bit by bit, from the right, as a ripple-carry adder does: each
# column adds its two bits and the carry from the column before, writes the sum bit
# and passes a carry on to the left.

BITS = 8
FRAMES_PER_BIT = 2
INTRO = 4  # frames each number is shown in decimal before adding
ADDER_HOLD = 12
A_COLOUR, B_COLOUR, SUM_COLOUR, CARRY = hue(25), hue(210), hue(120), hue(55)
ZERO = hue(250)
A_ROW, B_ROW, CARRY_ROW, SUM_ROW, DECIMAL_ROW = 0, 4, 8, 10, 15


def _column(bit: int) -> int:
    return SIZE - 2 - 2 * bit  # a column between each, so the bits stand apart


def _bits(canvas: render.Canvas, value: int, count: int, top: int, colour: render.RGB) -> None:
    """A number's bits, lowest on the right: a 1 is a bar three pixels tall, a 0 a
    dim dot in the middle."""
    for bit in range(count):
        if value >> bit & 1:
            canvas.fill(_column(bit), top, 1, 3, colour)
        else:
            canvas.set(_column(bit), top + 1, ZERO)


def adder(rng: random.Random) -> Frames:
    """Binary addition: two random numbers, orange and blue (each first shown in
    decimal below), added column by column from the right, as a ripple-carry adder
    does it. A carry (yellow) passes to the next column whenever a column adds up to
    two or more; the sum (green) appears bit by bit, then in decimal."""
    while True:
        a, b = rng.randrange(256), rng.randrange(256)
        total = a + b

        for value, colour in ((a, A_COLOUR), (b, B_COLOUR)):
            for _ in range(INTRO):
                yield _adder_frame((a, b, total), 0, None, (value, colour))
        for bit in range(BITS + 1):
            low = (1 << bit) - 1
            carry = (a & low) + (b & low) > low  # the carry into this column
            for _ in range(FRAMES_PER_BIT):
                yield _adder_frame((a, b, total), bit, bit if carry else None, None)
        for _ in range(ADDER_HOLD):
            yield _adder_frame((a, b, total), BITS + 1, None, (total, SUM_COLOUR))


def _adder_frame(
    numbers: tuple[int, int, int],
    done: int,
    carry_at: int | None,
    decimal: tuple[int, render.RGB] | None,
) -> curtain.Grid:
    """The two numbers and the first `done` bits of their sum, a carry going into
    column `carry_at`, and a number in decimal at the bottom."""
    a, b, total = numbers
    canvas = render.Canvas()
    _bits(canvas, a, BITS, A_ROW, A_COLOUR)
    _bits(canvas, b, BITS, B_ROW, B_COLOUR)
    _bits(canvas, total, done, SUM_ROW, SUM_COLOUR)
    if carry_at is not None:
        canvas.set(_column(carry_at), CARRY_ROW, CARRY)
    if decimal is not None:
        canvas.text_right(SIZE - 2, DECIMAL_ROW, str(decimal[0]), decimal[1])
    return canvas.grid()


# Busy beavers ----------------------------------------------------------------------
#
# A Turing machine reads the cell under its head, and by its state and that symbol
# writes a symbol, moves left or right and changes state. Busy beavers are the
# machines with n states that run longest before halting, starting on a blank tape:
# 6 steps for two states, 21 for three, 107 for four. Nobody can find them in
# general: it would solve the halting problem.

# Each machine: for each state and symbol read, (write, move, next state); "H" halts.
BEAVERS = (
    {("A", 0): (1, 1, "B"), ("A", 1): (1, -1, "B"), ("B", 0): (1, -1, "A"), ("B", 1): (1, 1, "H")},
    {
        ("A", 0): (1, 1, "B"), ("A", 1): (1, 1, "H"),
        ("B", 0): (1, -1, "B"), ("B", 1): (0, 1, "C"),
        ("C", 0): (1, -1, "C"), ("C", 1): (1, -1, "A"),
    },
    {
        ("A", 0): (1, 1, "B"), ("A", 1): (1, -1, "B"),
        ("B", 0): (1, -1, "A"), ("B", 1): (0, -1, "C"),
        ("C", 0): (1, 1, "H"), ("C", 1): (1, -1, "D"),
        ("D", 0): (1, 1, "D"), ("D", 1): (0, 1, "A"),
    },
)  # fmt: skip
STATE_HUES = {"A": 0, "B": 120, "C": 220, "D": 290, "H": 55}
TAPE = hue(45)


def run_machine(
    rules: dict[tuple[str, int], tuple[int, int, str]],
) -> list[tuple[dict[int, int], int, str]]:
    """Every moment of a machine's run from a blank tape: (tape, head, state)."""
    tape: dict[int, int] = {}
    head, state = 0, "A"
    history = [(dict(tape), head, state)]
    while state != "H":
        write, move, state = rules[(state, tape.get(head, 0))]
        tape[head] = write
        head += move
        history.append((dict(tape), head, state))
    return history


def busy_beaver(rng: random.Random) -> Frames:  # noqa: ARG001 (no chance in it)
    """Busy beavers: the 2-, 3- and 4-state Turing machines that run longest before
    halting. Each row is the tape at one step (yellow ones), the head in its state's
    colour, the rows wrapping round from the top with a gap before the newest; the
    4-state beaver takes 107 steps and leaves 13 ones."""
    while True:
        for rules in BEAVERS:
            history = run_machine(rules)
            heads = [h for _, h, _ in history]
            offset = (SIZE - 1 - max(heads) - min(heads)) // 2
            canvas = render.Canvas()
            for step, (tape, head, state) in enumerate(history):
                row = step % SIZE
                canvas.fill(0, row, SIZE, 1, (0, 0, 0))
                canvas.fill(0, (row + 1) % SIZE, SIZE, 1, (0, 0, 0))
                for cell, symbol in tape.items():
                    if symbol:
                        canvas.set(cell + offset, row, TAPE)
                canvas.set(head + offset, row, hue(STATE_HUES[state]))
                yield canvas.grid()
            for _ in range(HOLD):
                yield canvas.grid()


# Boids -----------------------------------------------------------------------------
#
# Craig Reynolds' flocking (1986): each bird steers by three local rules only: keep
# apart from close neighbours, match their heading, and head for their middle. A
# flock emerges with no leader. A hawk chases the nearest bird; birds flee it.

BIRDS = 24
SIGHT = 4.0
PERSONAL = 1.4
BIRD_SPEED = (0.2, 0.45)
HAWK_SPEED = 0.3
FLEE = 5.0


def _wrapped(d: float) -> float:
    return (d + SIZE / 2) % SIZE - SIZE / 2


BOIDS_KNOBS = (
    Knob(
        "apart",
        "Keep apart",
        0,
        3,
        0.1,
        "×",
        hint="Without it the flock collapses into tight clumps.",
    ),
    Knob(
        "align",
        "Match heading",
        0,
        3,
        0.1,
        "×",
        hint="Turn it off and there's no flock at all, just a crowd milling about. "
        "Turned up, they fly as one, all the same colour.",
    ),
    Knob(
        "gather",
        "Stay close",
        0,
        3,
        0.1,
        "×",
        hint="Without it, groups drift apart and never meet again.",
    ),
)


def boids(rng: random.Random, knobs: Settings | None = None) -> Frames:
    """Flocking boids: birds coloured by the way they fly, each following three
    rules (keep apart, match heading, stay close) with no leader, and a hawk (red,
    white head) that chases the nearest and scatters the flock. The knobs weigh the
    three rules."""
    knobs = knobs or Settings()
    birds = [
        [rng.uniform(0, SIZE), rng.uniform(0, SIZE), rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3)]
        for _ in range(BIRDS)
    ]
    hawk = [0.0, 0.0, 0.2, 0.1]
    while True:
        apart, align, gather = (knobs(name, 1.0) for name in ("apart", "align", "gather"))
        moved = []
        for bird in birds:
            x, y, vx, vy = bird
            ax = ay = 0.0
            near = []
            for other in birds:
                if other is bird:
                    continue
                dx, dy = _wrapped(other[0] - x), _wrapped(other[1] - y)
                gap = math.hypot(dx, dy)
                if gap < SIGHT:
                    near.append((dx, dy, other))
                    if gap < PERSONAL:
                        ax -= dx / (gap + 0.1) * 0.05 * apart  # keep apart
                        ay -= dy / (gap + 0.1) * 0.05 * apart
            if near:
                turn = 0.08 * align  # match heading
                ax += (sum(o[2] for _, _, o in near) / len(near) - vx) * turn
                ay += (sum(o[3] for _, _, o in near) / len(near) - vy) * turn
                pull = 0.004 * gather  # head for the middle
                ax += sum(dx for dx, _, _ in near) / len(near) * pull
                ay += sum(dy for _, dy, _ in near) / len(near) * pull
            hx, hy = _wrapped(hawk[0] - x), _wrapped(hawk[1] - y)
            if math.hypot(hx, hy) < FLEE:
                ax -= hx * 0.02
                ay -= hy * 0.02
            vx, vy = vx + ax + rng.uniform(-0.01, 0.01), vy + ay + rng.uniform(-0.01, 0.01)
            speed = math.hypot(vx, vy) or 1e-9
            clamped = min(max(speed, BIRD_SPEED[0]), BIRD_SPEED[1])
            vx, vy = vx / speed * clamped, vy / speed * clamped
            moved.append([(x + vx) % SIZE, (y + vy) % SIZE, vx, vy])
        birds = moved
        prey = min(
            birds, key=lambda b: math.hypot(_wrapped(b[0] - hawk[0]), _wrapped(b[1] - hawk[1]))
        )
        dx, dy = _wrapped(prey[0] - hawk[0]), _wrapped(prey[1] - hawk[1])
        hawk[2] += dx * 0.01
        hawk[3] += dy * 0.01
        speed = math.hypot(hawk[2], hawk[3]) or 1e-9
        hawk[2], hawk[3] = hawk[2] / speed * HAWK_SPEED, hawk[3] / speed * HAWK_SPEED
        hawk[0], hawk[1] = (hawk[0] + hawk[2]) % SIZE, (hawk[1] + hawk[3]) % SIZE
        canvas = render.Canvas()
        for x, y, vx, vy in birds:
            canvas.set(math.floor(x), math.floor(y), hue(math.degrees(math.atan2(vy, vx))))
        tail = (hawk[0] - hawk[2] / HAWK_SPEED, hawk[1] - hawk[3] / HAWK_SPEED)
        canvas.set(math.floor(tail[0]) % SIZE, math.floor(tail[1]) % SIZE, hue(0))
        canvas.set(math.floor(hawk[0]), math.floor(hawk[1]), WHITE)
        yield canvas.grid()


# Towers of Hanoi -----------------------------------------------------------------------
#
# Move the tower to another peg, one disc at a time, never a disc on a smaller one.
# The recursive answer: move all but the bottom disc out of the way, move the
# bottom one, move the rest back on top. For n discs that's 2^n - 1 moves.

DISCS = 6
PEGS = (2.5, 9.5, 16.5)  # the pegs' middles
BASE = SIZE - 1
LIFT = 3  # the row discs are carried along


def hanoi_moves(discs: int, start: int, end: int) -> list[tuple[int, int]]:
    """The moves (from peg, to peg) that take a tower of `discs` from `start` to
    `end`, by the recursive answer."""
    if discs == 0:
        return []
    spare = 3 - start - end
    return [
        *hanoi_moves(discs - 1, start, spare),
        (start, end),
        *hanoi_moves(discs - 1, spare, end),
    ]


MOVES = hanoi_moves(DISCS, 0, 2) + hanoi_moves(DISCS, 2, 0)  # there and back: a loop


def hanoi(t: float) -> curtain.Grid:
    """The Towers of Hanoi with six discs: the tower moves to the right-hand peg
    by the recursive answer (63 moves, never a disc on a smaller one), each disc
    lifted, carried and dropped, then all the way back."""
    done = t % LOOP / LOOP * len(MOVES)
    count = math.floor(done)
    pegs: list[list[int]] = [list(range(DISCS, 0, -1)), [], []]
    for start, end in MOVES[:count]:
        pegs[end].append(pegs[start].pop())
    canvas = render.Canvas()
    canvas.fill(0, BASE, SIZE, 1, WHITE)
    for middle in PEGS:
        canvas.fill(math.floor(middle), BASE - DISCS - 1, 1, DISCS + 1, hue(230))
    start, end = MOVES[count % len(MOVES)]
    moving = pegs[start].pop()
    for middle, stack in zip(PEGS, pegs, strict=True):
        for level, disc in enumerate(stack):
            _disc(canvas, middle, BASE - 1 - level, disc)
    # The moving disc: up off its peg, across, down onto the other.
    f = done - count
    rise = BASE - 1 - len(pegs[start])
    fall = BASE - 1 - len(pegs[end])
    if f < 1 / 3:
        x, y = PEGS[start], rise + (LIFT - rise) * f * 3
    elif f < 2 / 3:
        x, y = PEGS[start] + (PEGS[end] - PEGS[start]) * (f * 3 - 1), LIFT
    else:
        x, y = PEGS[end], LIFT + (fall - LIFT) * (f * 3 - 2)
    _disc(canvas, x, round(y), moving)
    return canvas.grid()


def _disc(canvas: render.Canvas, middle: float, row: int, disc: int) -> None:
    left = math.floor(middle - disc / 2 + 0.5)
    canvas.fill(left, row, disc, 1, hue(300 * (disc - 1) / (DISCS - 1)))


# Dijkstra --------------------------------------------------------------------------
#
# The cheapest way across country, where some ground is slower than other: open
# ground costs 1 a step, forest 3 and marsh 8. Dijkstra's algorithm always settles
# next the cell that's cheapest to reach so far, so its frontier spreads like a
# flood that hurries over open ground and seeps slowly through the forest and marsh.

TERRAIN_COSTS = {".": 1, "f": 3, "m": 8}
TERRAIN_COLOURS = {".": OFF, "f": hue(120), "m": hue(210)}
TERRAIN_BLOBS = 12  # patches of forest and marsh
SETTLE_STEPS = 4  # cells settled a frame
FLOOD_HUES = (330, 420)  # the settled cells, by cost so far: magenta to yellow
FLOOD_TOP = 4 * SIZE  # the cost that gets the last of those hues


def terrain(rng: random.Random) -> list[str]:
    """A random landscape, rows of ".", "f" and "m": round patches of forest and
    marsh on open ground, the corners kept open."""
    rows = [["."] * SIZE for _ in range(SIZE)]
    for _ in range(TERRAIN_BLOBS):
        kind = rng.choice("ffm")
        cx, cy, r = rng.uniform(0, SIZE), rng.uniform(0, SIZE), rng.uniform(1.5, 3.5)
        for y in range(SIZE):
            for x in range(SIZE):
                if math.hypot(x - cx, y - cy) < r:
                    rows[y][x] = kind
    rows[0][0] = rows[SIZE - 1][SIZE - 1] = "."
    return ["".join(row) for row in rows]


def dijkstra_order(land: list[str]) -> Iterator[tuple[Cell, int, dict[Cell, Cell]]]:
    """Settle the cells from the top left in order of their cost to reach, yielding
    each (cell, its cost, the cell each settled one was reached from)."""
    cost = {(0, 0): 0}
    came: dict[Cell, Cell] = {}
    settled: set[Cell] = set()
    queue = [(0, (0, 0))]
    while queue:
        so_far, cell = heapq.heappop(queue)
        if cell in settled:
            continue
        settled.add(cell)
        yield cell, so_far, came
        x, y = cell
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= n[0] < SIZE and 0 <= n[1] < SIZE and n not in settled:
                new = so_far + TERRAIN_COSTS[land[n[1]][n[0]]]
                if new < cost.get(n, 10**9):
                    cost[n] = new
                    came[n] = cell
                    heapq.heappush(queue, (new, n))


def dijkstra(rng: random.Random) -> Frames:
    """Dijkstra's algorithm finding the cheapest way from the top left to the bottom
    right across open ground (black), forest (green, three times the cost) and
    marsh (blue, eight times). The settled open ground is coloured by its cost,
    from magenta to yellow: the flood races over open ground and creeps through
    the rest. Then the cheapest way is traced in white, dodging the marsh."""
    while True:
        land = terrain(rng)
        canvas = render.Canvas()
        for y, row in enumerate(land):
            for x, kind in enumerate(row):
                canvas.set(x, y, TERRAIN_COLOURS[kind])
        for _ in range(HOLD // 2):
            yield canvas.grid()
        goal = (SIZE - 1, SIZE - 1)
        came: dict[Cell, Cell] = {}
        for i, (cell, so_far, reached) in enumerate(dijkstra_order(land)):
            came = reached
            if land[cell[1]][cell[0]] == ".":  # forest and marsh keep their colours
                canvas.set(*cell, render.ramp(*FLOOD_HUES, so_far / FLOOD_TOP))
            if cell == goal:
                break
            if i % SETTLE_STEPS == 0:
                yield canvas.grid()
        path = [goal]
        while path[-1] in came:
            path.append(came[path[-1]])
        for step in reversed(path):
            canvas.set(*step, WHITE)
            yield canvas.grid()
        for _ in range(HOLD):
            yield canvas.grid()


# Bresenham -------------------------------------------------------------------------
#
# How to draw a line on a grid of pixels with nothing but adding whole numbers:
# step along the longer direction a pixel at a time, keep a running error of how
# far the true line has drifted from the pixels' row, and take a step sideways
# whenever it passes half a pixel. The midpoint circle does the same round a circle,
# working out one eighth of it and mirroring each pixel into the other seven.

LINES = 6  # lines before the circles
CIRCLES = (9, 6, 3)  # their radii
BRESENHAM_HOLD = 16


def bresenham(start: Cell, end: Cell) -> list[Cell]:
    """The pixels of the line from `start` to `end`, by Bresenham's algorithm."""
    (x0, y0), (x1, y1) = start, end
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x1 > x0 else -1), (1 if y1 > y0 else -1)
    error = dx + dy
    pixels = []
    while True:
        pixels.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return pixels
        twice = 2 * error
        if twice >= dy:
            error += dy
            x0 += sx
        if twice <= dx:
            error += dx
            y0 += sy


def midpoint_circle(radius: int) -> list[list[Cell]]:
    """The midpoint circle round (0, 0): for each step round the first eighth, the
    pixel there and its seven mirror images, an eighth at a time going round."""
    x, y = radius, 0
    error = 1 - radius
    steps = []
    while x >= y:
        steps.append([(x, y), (y, x), (-y, x), (-x, y), (-x, -y), (-y, -x), (y, -x), (x, -y)])
        y += 1
        if error < 0:
            error += 2 * y + 1
        else:
            x -= 1
            error += 2 * (y - x) + 1
    return steps


def lines_and_circles(rng: random.Random) -> Frames:
    """Bresenham's line algorithm drawing lines between random points a pixel at a
    time (the ends white), with only whole numbers added; then the midpoint circle
    algorithm drawing circles an eighth at a time, each pixel mirrored into all
    eight eighths at once (a colour each)."""
    while True:
        canvas = render.Canvas()
        for k in range(LINES):
            start = (rng.randrange(SIZE), rng.randrange(SIZE))
            end = (rng.randrange(SIZE), rng.randrange(SIZE))
            canvas.set(*start, WHITE)
            canvas.set(*end, WHITE)
            yield canvas.grid()
            for pixel in bresenham(start, end)[1:-1]:
                canvas.set(*pixel, hue(60 * k))
                yield canvas.grid()
        for _ in range(BRESENHAM_HOLD):
            yield canvas.grid()
        canvas = render.Canvas()
        for radius in CIRCLES:
            for mirrored in midpoint_circle(radius):
                for octant, (x, y) in enumerate(mirrored):
                    # Round the middle of the picture, between pixels 9 and 10.
                    canvas.set(x + (10 if x < 0 else 9), y + (10 if y < 0 else 9), hue(45 * octant))
                yield canvas.grid()
        for _ in range(BRESENHAM_HOLD):
            yield canvas.grid()


# Hash table ------------------------------------------------------------------------
#
# A hash table with twenty buckets, the columns: a key's hash says which bucket it
# goes in, and keys that land in the same one queue up there (chaining). A good hash
# spreads them evenly, but not perfectly: by chance some chains grow long while
# other buckets stay empty, which is why tables grow before they're full.

HASH_KEYS = 100  # keys in before it starts again: five a bucket
FALL = 2  # rows a key falls a frame


def bucket(key: int) -> int:
    """The key's bucket: Knuth's multiplicative hash, the top bits of the key times
    a prime close to 2**32 divided by the golden ratio."""
    return (key * 2654435761 % 2**32) * SIZE >> 32


def hash_table(rng: random.Random) -> Frames:
    """Keys (a colour each) dropping into a hash table's twenty buckets, the columns
    their hashes pick. Chains build up from the bottom: even with a good hash,
    some buckets fill up while others stay empty, by chance."""
    while True:
        chains: list[list[RGB]] = [[] for _ in range(SIZE)]
        for _ in range(HASH_KEYS):
            column = bucket(rng.randrange(10**9))
            colour = hue(rng.randrange(0, 360, 15))
            for y in range(0, SIZE - 1 - len(chains[column]), FALL):
                yield _chains(chains, (column, y, colour))
            chains[column].append(colour)
            yield _chains(chains, None)
        for _ in range(HOLD):
            yield _chains(chains, None)


def _chains(chains: list[list[RGB]], falling: tuple[int, int, RGB] | None) -> curtain.Grid:
    canvas = render.Canvas()
    for x, chain in enumerate(chains):
        for level, colour in enumerate(chain):
            canvas.set(x, SIZE - 1 - level, colour)
    if falling:
        x, y, colour = falling
        canvas.set(x, y, colour)
    return canvas.grid()


# Bloom filter ----------------------------------------------------------------------
#
# A Bloom filter remembers a set in a few bits: each item sets three bits picked by
# three hashes. To ask whether something is in, look at its three bits: if any is
# off, it's certainly not; if all are on, it probably is, but they might all have
# been set by other items: a false positive. The fuller it gets, the more often
# that happens.

BLOOM_ROWS = 17  # the bits fill the rows above the answers
BLOOM_BITS = SIZE * BLOOM_ROWS
BLOOM_HASHES = (2654435761, 2246822519, 3266489917)  # a multiplier for each hash
BLOOM_ITEMS = 150  # items in before it empties again
QUERY_EVERY = 2  # items added between questions
SET_BIT, NEW_BIT = hue(215), WHITE
NO, FALSE_YES = hue(120), hue(0)
ANSWER_ROW = 18


def bloom_bits(item: int) -> list[int]:
    """The item's three bits, from three different multiplicative hashes."""
    return [(item * m % 2**32) * BLOOM_BITS >> 32 for m in BLOOM_HASHES]


def bloom(rng: random.Random) -> Frames:
    """A Bloom filter of 340 bits filling up: each new item lights its three bits
    (white, then blue). Every other item, it's asked about one it has never seen:
    its three bits flash green if any is off (certainly not in), red if all happen
    to be on (a false positive). The answers line up along the bottom, and the reds
    come more often as the bits fill."""
    while True:
        bits = [False] * BLOOM_BITS
        answers: list[bool] = []
        for n in range(BLOOM_ITEMS):
            fresh = bloom_bits(rng.randrange(10**9))
            for b in fresh:
                bits[b] = True
            yield _bloom(bits, fresh, NEW_BIT, answers)
            if n % QUERY_EVERY == 0:
                asked = bloom_bits(rng.randrange(10**9))
                fooled = all(bits[b] for b in asked)
                answers = [*answers, fooled][-2 * SIZE :]
                for _ in range(2):
                    yield _bloom(bits, asked, FALSE_YES if fooled else NO, answers)
        for _ in range(HOLD):
            yield _bloom(bits, [], NEW_BIT, answers)


def _bloom(bits: list[bool], marked: list[int], colour: RGB, answers: list[bool]) -> curtain.Grid:
    canvas = render.Canvas()
    for i, on in enumerate(bits):
        if on:
            canvas.set(i % SIZE, i // SIZE, SET_BIT)
    for i in marked:
        canvas.set(i % SIZE, i // SIZE, colour)
    for i, fooled in enumerate(answers):
        canvas.set(i % SIZE, ANSWER_ROW + i // SIZE, FALSE_YES if fooled else NO)
    return canvas.grid()
