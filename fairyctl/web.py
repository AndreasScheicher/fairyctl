"""Fetch JSON from web APIs with the standard library, so no extra dependencies."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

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
