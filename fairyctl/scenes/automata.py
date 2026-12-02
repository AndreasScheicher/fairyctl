"""Simple rules, live: Wolfram's cellular automata, Langton's ant, Ulam's spiral.

- Elementary cellular automata: each cell's next state from itself and its two
  neighbours, by one of 256 rules. Rule 30 is chaos (Mathematica used it for random
  numbers), rule 90 a Sierpinski triangle, rule 110 can compute anything.
- Langton's ant: turn right on a white cell, left on a black one, flip it, step.
  About ten thousand steps of chaos, then out of nowhere it builds a highway.
- Ulam's spiral: the whole numbers wound in a square spiral, primes lit. They line
  up along diagonals, such as Euler's n^2 + n + 41, which is prime forty times.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import OFF, WHITE, hue, ramp

SIZE = curtain.CURTAIN_COLUMNS
Frames = Iterator[curtain.Grid]


# Elementary cellular automata ----------------------------------------------------------

RULES = (30, 90, 110, 150, 45, 73)
RULE_WIDTH = 60  # cells simulated; the middle 20 are shown
RULE_ROWS = 60  # generations of each rule
RULE_FRAMES = 2  # frames per generation
RULE_HUE_STEP = 2.5  # degrees each generation turns the colour


def step_rule(rule: int, cells: list[int]) -> list[int]:
    """One generation: bit (left, me, right) of the rule number is my next state."""
    n = len(cells)
    return [
        rule >> (cells[(i - 1) % n] << 2 | cells[i] << 1 | cells[(i + 1) % n]) & 1 for i in range(n)
    ]


def wolfram(rng: random.Random) -> Frames:
    """Elementary cellular automata written down the curtain a generation at a
    time, the newest row wiping over the oldest, with a dark row just ahead. The
    colour turns a little each generation, so time shows as a rainbow. Most start
    from one cell; rule 110 from random cells, where its gliders show."""
    order = list(RULES)
    rng.shuffle(order)
    grid = [[OFF] * SIZE for _ in range(SIZE)]
    row = 0
    colour = rng.uniform(0, 360)
    while True:
        for rule in order:
            if rule == 110:
                cells = [rng.random() < 0.5 for _ in range(RULE_WIDTH)]
                cells = [int(c) for c in cells]
            else:
                cells = [0] * RULE_WIDTH
                cells[RULE_WIDTH // 2] = 1
            left = (RULE_WIDTH - SIZE) // 2
            for _ in range(RULE_ROWS):
                shade = hue(colour)
                grid[row] = [shade if c else OFF for c in cells[left : left + SIZE]]
                grid[(row + 1) % SIZE] = [OFF] * SIZE
                for _ in range(RULE_FRAMES):
                    yield [r[:] for r in grid]
                cells = step_rule(rule, cells)
                row = (row + 1) % SIZE
                colour += RULE_HUE_STEP


# Langton's ant -------------------------------------------------------------------------

ANT_BOARD = 120  # cells across; each pixel shows a 6x6 block of them
ANT_BLOCK = ANT_BOARD // SIZE
ANT_FAST = 200  # steps per frame at most
ANT_HOLD = 60
HEADINGS = ((0, -1), (1, 0), (0, 1), (-1, 0))  # up, right, down, left


def ant_walk(board: list[list[int]], x: int, y: int, heading: int) -> tuple[int, int, int]:
    """One step: turn right on a white (0) cell, left on a black one, flip it, move."""
    heading = (heading + (1 if board[y][x] == 0 else -1)) % 4
    board[y][x] ^= 1
    dx, dy = HEADINGS[heading]
    return x + dx, y + dy, heading


def ant(rng: random.Random) -> Frames:
    """Langton's ant on a 120 by 120 board, each pixel a block of 6 by 6 cells
    coloured by how many are black: from deep blue for one, round through violet
    and red to yellow when the block is full; the ant is white. It speeds up as
    it goes; once the highway reaches the edge, it starts again."""
    while True:
        board = [[0] * ANT_BOARD for _ in range(ANT_BOARD)]
        x = y = ANT_BOARD // 2
        heading = rng.randrange(4)
        steps = 0
        frame = 0
        while 0 <= x < ANT_BOARD and 0 <= y < ANT_BOARD:
            for _ in range(min(ANT_FAST, 5 + frame // 3)):
                x, y, heading = ant_walk(board, x, y, heading)
                steps += 1
                if not (0 <= x < ANT_BOARD and 0 <= y < ANT_BOARD):
                    break
            frame += 1
            grid = _blocks(board)
            if 0 <= x < ANT_BOARD and 0 <= y < ANT_BOARD:
                grid[y // ANT_BLOCK][x // ANT_BLOCK] = WHITE
            yield grid
        for _ in range(ANT_HOLD):
            yield grid


def _blocks(board: list[list[int]]) -> curtain.Grid:
    full = ANT_BLOCK * ANT_BLOCK
    grid = []
    for py in range(SIZE):
        row = []
        rows = board[py * ANT_BLOCK : (py + 1) * ANT_BLOCK]
        for px in range(SIZE):
            black = sum(sum(r[px * ANT_BLOCK : (px + 1) * ANT_BLOCK]) for r in rows)
            row.append(OFF if black == 0 else ramp(230, 410, (black - 1) / (full - 1)))
        grid.append(row)
    return grid


# Ulam's spiral ---------------------------------------------------------------------------

ULAM_STARTS = (1, 41, 17)  # 41: Euler's n^2 + n + 41 down one diagonal
ULAM_PER_FRAME = 2
ULAM_HOLD = 100


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    k = 3
    while k * k <= n:
        if n % k == 0:
            return False
        k += 2
    return True


def spiral() -> list[tuple[int, int]]:
    """The pixels in spiral order, from next to the middle outward: right, up,
    left, left, down, down, right, right, right..."""
    x, y = SIZE // 2 - 1, SIZE // 2
    cells = [(x, y)]
    directions = ((1, 0), (0, -1), (-1, 0), (0, 1))
    length, turn = 1, 0
    while len(cells) < SIZE * SIZE:
        for _ in range(2):
            dx, dy = directions[turn % 4]
            for _ in range(length):
                x, y = x + dx, y + dy
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    cells.append((x, y))
            turn += 1
        length += 1
    return cells


SPIRAL = spiral()


def ulam(rng: random.Random) -> Frames:
    """Ulam's spiral counted out from the middle, a white cursor on the number
    being counted, each prime lit in a colour that runs round the wheel as the
    numbers grow. Then it's held, and starts again from another number: from 41,
    a long diagonal of primes."""
    first = rng.randrange(len(ULAM_STARTS))
    while True:
        for start in ULAM_STARTS[first:] + ULAM_STARTS[:first]:
            grid = [[OFF] * SIZE for _ in range(SIZE)]
            for k, (x, y) in enumerate(SPIRAL):
                n = start + k
                if is_prime(n):
                    grid[y][x] = ramp(0, 300, k / len(SPIRAL))
                if k % ULAM_PER_FRAME == ULAM_PER_FRAME - 1:
                    shown = [row[:] for row in grid]
                    shown[y][x] = WHITE
                    yield shown
            for _ in range(ULAM_HOLD):
                yield grid
