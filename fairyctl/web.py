"""Fetch JSON from web APIs with the standard library, so no extra dependencies."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any, Generic, TypeVar

T = TypeVar("T")

USER_AGENT = "fairyctl/0.1"
TIMEOUT = 10.0  # seconds


class FetchError(Exception):
    """A web request failed or returned something unusable."""


def fetch_json(url: str, params: dict[str, Any] | None = None) -> Any:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise FetchError(f"{url} returned HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        raise FetchError(f"could not reach {urllib.parse.urlsplit(url).netloc}: {reason}") from None
    except json.JSONDecodeError:
        raise FetchError(f"{url} did not return JSON") from None


class Refreshing(Generic[T]):
    """The latest result of `fetch`, fetched again in the background every `every`
    seconds, so a live scene never waits for the network. None until the first
    fetch has come back. A failed fetch keeps what it had and tries again later."""

    def __init__(
        self,
        fetch: Callable[[], T],
        every: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._every = every
        self._clock = clock
        self._next = clock()
        self._busy = False
        self.latest: T | None = None
        self.error: Exception | None = None

    def __call__(self) -> T | None:
        if not self._busy and self._clock() >= self._next:
            self._busy = True
            self._next = self._clock() + self._every
            threading.Thread(target=self._run, daemon=True).start()
        return self.latest

    def _run(self) -> None:
        try:
            self.latest = self._fetch()
            self.error = None
        except Exception as exc:  # noqa: BLE001
            self.error = exc  # keep the old result and try again later
        finally:
            self._busy = False
