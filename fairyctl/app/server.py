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
import shutil
import tempfile
import webbrowser
import zipfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
STATIC = Path(__file__).resolve().parent / "static"
ZIP_NAME = "fairyctl.zip"
DEFAULT_PORT = 8765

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


def build(target: Path) -> None:
    """Write the static site into `target`, creating it if needed."""
    shutil.copytree(STATIC, target, dirs_exist_ok=True)
    (target / ZIP_NAME).write_bytes(package_zip())


class _Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, **CONTENT_TYPES}

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")  # always the current code
        super().end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass  # quiet; the page has its own log


def serve(port: int = DEFAULT_PORT, open_browser: bool = True) -> None:
    """Build the site into a temporary folder and serve it until Ctrl+C."""
    with tempfile.TemporaryDirectory(prefix="fairyctl-app-") as folder:
        build(Path(folder))
        handler = functools.partial(_Handler, directory=folder)
        with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as server:
            url = f"http://localhost:{port}/"
            print(f"fairyctl app on {url} (Chrome or Edge). Ctrl+C to stop.", flush=True)
            if open_browser:
                webbrowser.open(url)
            with contextlib.suppress(KeyboardInterrupt):
                server.serve_forever()
