"""Build the web app as static files, or serve it on localhost.

The site is the files in static/ plus fairyctl.zip, the package's Python sources,
which the page unpacks into Pyodide. Web Bluetooth only works on https pages and
on localhost, so phones need the https copy (GitHub Pages); laptops can use this.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
import zipfile
from collections.abc import Collection
from datetime import date
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
ZIP_NAME = "fairyctl.zip"
LATEST_NAME = "latest.json"  # what's new since the last push, for the Latest section
DEFAULT_PORT = 8765

# Loops and scenes reworked enough to show in Latest again, with the day of the
# rework. One counts as new when its day here isn't the day it had at the earlier
# ref, so to show one again, give it today's date. Old entries can stay or go.
REVISED = {
    # Shaded through every hue where they had a few flat colours.
    "ambient/fire": "2026-12-04",
    "ambient/tunnel": "2026-12-04",
    "ambient/aurora": "2026-12-04",
    "physics/doubleslit": "2026-12-04",
    "live/lorenz": "2026-12-04",
    "live/aquarium": "2026-12-04",
    # Land shaded from desert to forest, and the globes turning east.
    "live/earth": "2026-12-05",
    "live/nightside": "2026-12-05",  # a black sea and street-light orange cities
    "live/daynight": "2026-12-05",
    "live/daylapse": "2026-12-05",
    "live/iss": "2026-12-05",  # from CelesTrak's elements: at once, with a white path
    "live/globe": "2026-12-05",
    "live/clouds": "2026-12-05",  # thin clouds too
    "live/currents": "2026-12-05",  # green land, shaded sea, tails
    "live/satellites": "2026-12-05",  # lit white, in shadow indigo, no twilight band
    "live/quakes": "2026-12-05",  # green land, blue sea, round rings
    "live/warming": "2026-12-05",  # green land warming to yellow, orange, red
    "live/nukes": "2026-12-05",  # 1945 in slow motion: Trinity, Hiroshima, Nagasaki
    "live/wars": "2026-12-05",
    # The planets shaded from their dark ground to their light.
    "live/mercury": "2026-12-05",
    "live/venus": "2026-12-05",
    "live/mars": "2026-12-05",
    "live/jupiter": "2026-12-05",
    "live/saturn": "2026-12-05",
    "live/uranus": "2026-12-05",
    "live/neptune": "2026-12-05",
    # One by one.
    "live/tides": "2026-12-05",  # a bigger boat with a keel
    "live/doppler": "2026-12-05",  # the air coloured by the wave's phase
    "live/rainbow": "2026-12-05",  # the first three rainbows
    "live/schrodinger": "2026-12-05",  # longer waves round the colour wheel
    "live/tunnelling": "2026-12-05",
    "live/orbitals": "2026-12-05",  # the name in the corner, the cloud clear of it
    "live/wreath": "2026-12-05",  # a thicker ring
    "advent/wreath": "2026-12-05",
    "live/galton": "2026-12-05",  # every ball shows, the expected marks never in the way
    "live/montecarlo": "2026-12-05",  # darts per pixel, the estimate bottom left
}

# Windows can map .js to text/plain from the registry, which browsers refuse to run.
CONTENT_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json",
    ".zip": "application/zip",
}


def package_zip() -> bytes:
    """The package's .py files and library drawings, as fairyctl/... paths in a zip."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        files = [*PACKAGE.rglob("*.py"), *PACKAGE.glob("drawings/*.json")]
        for path in sorted(files):
            archive.write(path, path.relative_to(PACKAGE.parent).as_posix())
    return buffer.getvalue()


def build(target: Path, since: str = "", previous: Path | None = None) -> None:
    """Write the static site into `target`, creating it if needed. With `since`, a git
    ref such as the commit before a push, also latest.json: what has been added or
    reworked (see REVISED) since (or, if nothing has, the `previous` build's
    latest.json, while its items last)."""
    shutil.copytree(STATIC, target, dirs_exist_ok=True)
    (target / ZIP_NAME).write_bytes(package_zip())
    if since or previous:
        before = previous_latest = None
        reworked: set[str] = set()
        try:
            if since:
                before, revised_before = known_at(since)
                reworked = {i for i, day in REVISED.items() if revised_before.get(i) != day}
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"Can't list what {since} had ({error}), so nothing counts as new")
        if previous and previous.is_file():
            previous_latest = json.loads(previous.read_text(encoding="utf-8"))
        new = latest(ids(), before or ids(), previous_latest, date.today(), reworked)
        if new:
            (target / LATEST_NAME).write_text(json.dumps(new), encoding="utf-8")


def ids() -> list[str]:
    """Every loop and live scene, as the app knows them."""
    from fairyctl import catalog
    from fairyctl.scenes import live

    return [*catalog.ITEMS, *(f"live/{name}" for name in live.SCENES)]


# Run in a copy of an older fairyctl, which may not have live scenes or REVISED yet.
_IDS_SCRIPT = """
import json
from fairyctl import catalog
try:
    from fairyctl.scenes import live
    scenes = [f"live/{name}" for name in live.SCENES]
except ImportError:
    scenes = []
try:
    from fairyctl.app.server import REVISED as revised
except ImportError:
    revised = {}
print(json.dumps({"ids": [*catalog.ITEMS, *scenes], "revised": revised}))
"""


def known_at(ref: str) -> tuple[list[str], dict[str, str]]:
    """The ids that the package had at a git ref, and its REVISED then, from a copy
    of it at that ref."""
    repo = PACKAGE.parent
    archive = subprocess.run(
        ["git", "archive", "--format=zip", ref, PACKAGE.name],
        cwd=repo,
        capture_output=True,
        check=True,
    ).stdout
    with tempfile.TemporaryDirectory(prefix="fairyctl-old-") as folder:
        zipfile.ZipFile(io.BytesIO(archive)).extractall(folder)
        env = {**os.environ, "PYTHONPATH": folder}
        out = subprocess.run(
            [sys.executable, "-c", _IDS_SCRIPT],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    known = json.loads(out)
    return known["ids"], known["revised"]


def latest(
    now: list[str],
    before: list[str],
    previous: dict | None,
    today: date,
    reworked: Collection[str] = (),
) -> dict | None:
    """What the app's Latest section shows: the ids added since `before`, or
    `reworked`, in the app's order, dated today. If none were, the previous list,
    without the items since removed. None if there's nothing to show."""
    old = set(before)
    added = [i for i in now if i not in old or i in reworked]
    if added:
        return {"date": today.isoformat(), "ids": added}
    if previous:
        kept = [i for i in previous.get("ids", []) if i in now]
        if kept:
            return {"date": previous.get("date", ""), "ids": kept}
    return None


class _Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **CONTENT_TYPES}

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")  # always the current code
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass  # quiet; the page has its own log


def serve(port: int = DEFAULT_PORT, open_browser: bool = True, since: str = "") -> None:
    """Build the site into a temporary folder and serve it until Ctrl+C."""
    with tempfile.TemporaryDirectory(prefix="fairyctl-app-") as folder:
        build(Path(folder), since)
        handler = functools.partial(_Handler, directory=folder)
        with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
            url = f"http://localhost:{port}/"
            print(f"fairyctl app on {url} (Chrome or Edge). Ctrl+C to stop.", flush=True)
            if open_browser:
                webbrowser.open(url)
            with contextlib.suppress(KeyboardInterrupt):
                server.serve_forever()
