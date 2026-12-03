"""Write fairyctl/scenes/explosions_data.py: every nuclear explosion, 1945 to 2017.

1945 to 1998 come from SIPRI's list (Bergkvist and Ferm, "Nuclear Explosions
1945-1998", 2000), as tidied for TidyTuesday (2019-08-20). North Korea's six
tests since come from the CTBTO's and USGS's detections at Punggye-ri; their yields
are the commonly quoted middle estimates.

    python scripts/make_explosions_data.py [nuclear_explosions.csv]

Without a file, the table is downloaded.
"""

from __future__ import annotations

import csv
import io
import sys
import urllib.request
from pathlib import Path

SOURCE = (
    "https://raw.githubusercontent.com/rfordatascience/tidytuesday/master/"
    "data/2019/2019-08-20/nuclear_explosions.csv"
)
OUT = Path(__file__).resolve().parent.parent / "fairyctl" / "scenes" / "explosions_data.py"
COUNTRIES = {
    "USA": "United States",
    "USSR": "Soviet Union",
    "UK": "United Kingdom",
    "FRANCE": "France",
    "CHINA": "China",
    "INDIA": "India",
    "PAKIST": "Pakistan",
    "NKOREA": "North Korea",
}
PUNGGYE_RI = (41.28, 129.08)
NORTH_KOREA = (  # (date, kilotons)
    (20061009, 0.7),
    (20090525, 4),
    (20130212, 7),
    (20160106, 10),
    (20160909, 15),
    (20170903, 150),
)


def main() -> None:
    if len(sys.argv) > 1:
        text = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        request = urllib.request.Request(SOURCE, headers={"User-Agent": "fairyctl"})
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8")
    codes = list(COUNTRIES)
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        kilotons = row["yield_upper"] if row["yield_upper"] not in ("", "NA") else "0"
        rows.append(
            (
                int(row["date_long"]),
                round(float(row["latitude"]), 2),
                round(float(row["longitude"]), 2),
                codes.index(row["country"]),
                float(kilotons),
                row["purpose"] == "COMBAT",
            )
        )
    for date, kilotons in NORTH_KOREA:
        rows.append((date, *PUNGGYE_RI, codes.index("NKOREA"), float(kilotons), False))
    rows.sort()
    lines = [
        '"""Every nuclear explosion, 1945 to 2017: SIPRI\'s list to 1998 (Bergkvist and',
        'Ferm, 2000), North Korea\'s tests since. Written by scripts/make_explosions_data.py."""',
        "",
        f"COUNTRIES = {tuple(COUNTRIES.values())!r}",
        "# (date as YYYYMMDD, latitude, longitude, country, kilotons (0 unknown), in war)",
        "EXPLOSIONS = (",
        *(f"    {row!r}," for row in rows),
        ")",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.name}: {len(rows)} explosions")


if __name__ == "__main__":
    main()
