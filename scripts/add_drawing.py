"""Add a drawing suggested in a GitHub issue to the library, after you've looked at it.

    python scripts/add_drawing.py 42

Reads the issue with the GitHub CLI (`gh`), checks the drawing, shows it in the
terminal and writes fairyctl/drawings/<name>.json. Commit it with "Closes #42".
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys

from fairyctl import drawing, render


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("issue", type=int, help="the issue number")
    parser.add_argument("--force", action="store_true", help="replace a drawing of the same name")
    args = parser.parse_args()

    result = subprocess.run(
        ["gh", "issue", "view", str(args.issue), "--json", "body"],
        capture_output=True,
        text=True,
        check=True,
    )
    art = drawing.from_issue(json.loads(result.stdout)["body"])
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows pipes default to cp1252
        sys.stdout.reconfigure(encoding="utf-8")
    for grid in art.grids():
        print(render.preview(grid))
    path = drawing.LIBRARY / f"{art.slug}.json"
    if path.exists() and not args.force:
        print(f"{path} exists already; pass --force to replace it.", file=sys.stderr)
        return 1
    path.write_text(art.dumps(), encoding="utf-8", newline="\n")
    credit = f", by {art.by}" if art.by else ""
    print(f"Wrote {path} ({art.name}{credit}, {len(art.frames)} frames).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
