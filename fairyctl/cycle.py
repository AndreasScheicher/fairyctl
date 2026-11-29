"""Show the weather for several places in turn: `fairyctl cycle`.

Every turn fetches the weather again, uploads it, and leaves it up for a while. Home
comes back between the other places, as it's the weather that matters most.

Timing: an eight-frame upload takes about 16 s, and Open-Meteo updates its current
weather every 15 minutes. With 150 s per place, uploading takes about a tenth of the
time, and with three other places, a round takes about 16 minutes: home is fresh
every 5-6 minutes, and every other place gets new data once per round.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime

HOME = "home"  # the place in [weather]; others are [weather.places.<name>]
SHOW_SECONDS = 150.0  # how long each place stays up after its upload
RETRY_SECONDS = 30.0  # after a failure, how soon to go on to the next place

ShowPlace = Callable[[str], Awaitable[str]]  # shows a place, returns a summary to log


def default_order(places: Sequence[str]) -> list[str]:
    """Home before every other place, so it is never more than one turn away."""
    order = []
    for name in places:
        order += [HOME, name]
    return order or [HOME]


async def run(
    show: ShowPlace,
    order: Sequence[str],
    seconds: float = SHOW_SECONDS,
    rounds: int | None = None,
    errors: tuple[type[BaseException], ...] = (Exception,),
    sleep: Callable[[float], Awaitable[object]] | None = None,
    log: Callable[[str], object] | None = None,
) -> None:
    """Show the places in `order`, round and round (or `rounds` times). A place that
    fails to load or upload is logged and skipped."""
    sleep = sleep or asyncio.sleep
    log = log or _print
    turn = 0
    while rounds is None or turn < rounds * len(order):
        name = order[turn % len(order)]
        turn += 1
        started = time.monotonic()
        try:
            summary = await show(name)
        except errors as exc:
            problem = f"{type(exc).__name__}: {exc}"
            log(f"{_now()} {name}: failed ({problem}), next in {RETRY_SECONDS:.0f} s")
            await sleep(RETRY_SECONDS)
            continue
        took = time.monotonic() - started
        log(f"{_now()} {name}: {summary} (loaded in {took:.0f} s, showing for {seconds:.0f} s)")
        await sleep(seconds)


def _print(line: str) -> None:
    print(line, flush=True)  # right away, also when the output goes to a log file


def _now() -> str:
    return datetime.now().strftime("%H:%M:%S")
