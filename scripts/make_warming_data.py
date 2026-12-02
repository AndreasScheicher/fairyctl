"""Write fairyctl/scenes/warming_data.py: how much warmer each band of latitude has
been each year since 1880, from NASA GISS's surface temperature analysis
(GISTEMP v4, public domain, data.giss.nasa.gov/gistemp).

    python scripts/make_warming_data.py [ZonAnn.Ts+dSST.csv]

Without a file, the table is downloaded. Run it again each January for a new year.
"""

from __future__ import annotations

import csv
import io
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://data.giss.nasa.gov/gistemp/tabledata_v4/ZonAnn.Ts+dSST.csv"
OUT = Path(__file__).resolve().parent.parent / "fairyctl" / "scenes" / "warming_data.py"
# The table's eight bands, north to south, and their edges.
BANDS = (
    ("64N-90N", 64, 90),
    ("44N-64N", 44, 64),
    ("24N-44N", 24, 44),
    ("EQU-24N", 0, 24),
    ("24S-EQU", -24, 0),
    ("44S-24S", -44, -24),
    ("64S-44S", -64, -44),
    ("90S-64S", -90, -64),
)


def main() -> None:
    if len(sys.argv) > 1:
        text = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        request = urllib.request.Request(SOURCE, headers={"User-Agent": "fairyctl"})
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8")
    rows = [row for row in csv.DictReader(io.StringIO(text)) if row["Year"].strip().isdigit()]
    years = [int(row["Year"]) for row in rows]
    assert years == list(range(years[0], years[-1] + 1)), "a year is missing"
    lines = [
        '"""How much warmer than 1951-1980 each band of latitude was each year, in °C:',
        "NASA GISS's surface temperature analysis (GISTEMP v4, public domain), written",
        'by scripts/make_warming_data.py."""',
        "",
        f"FIRST_YEAR = {years[0]}",
        "# (south, north) edges of each band, north to south",
        f"BANDS = {tuple((south, north) for _, south, north in BANDS)!r}",
        "# the whole globe, a value a year",
        f"GLOBAL = {tuple(float(row['Glob']) for row in rows)!r}",
        "# each year, the bands north to south",
        "ZONES = (",
        *(f"    {tuple(float(row[name]) for name, _, _ in BANDS)!r}," for row in rows),
        ")",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.name}: {years[0]} to {years[-1]}")


if __name__ == "__main__":
    main()
