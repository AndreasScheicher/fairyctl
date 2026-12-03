"""The major wars since 1914, a year a second: where the fighting was, flickering
red while it lasted, a white flash where a new one breaks out, and the bar below
counting the wars going on that year.

The list is chosen by hand from standard histories: the world wars, civil wars and
wars of independence that killed tens of thousands or more. Years are whole years
(a war that ended in May still shows that year), and each has a few places for
where most of the fighting was, not its every front. Ongoing ones run to END_YEAR.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Iterator
from dataclasses import dataclass

from fairyctl.drivers import hello_fairy_curtain as curtain
from fairyctl.render import RGB, WHITE, hue
from fairyctl.scenes import earthview
from fairyctl.scenes.knobs import Settings

FPS = 8
YEAR_FRAMES = 8  # a year a second
HOLD_YEARS = 3
FIRST_YEAR, END_YEAR = 1914, 2026
FLASH = 4  # frames a new war shows white
FIRE = (hue(0), hue(20))  # the fighting flickers between these
BAR = hue(10)
KNOBS = earthview.VIEW_KNOBS

Place = tuple[float, float]


@dataclass(frozen=True)
class Front:
    start: int
    end: int | None  # None: still going on
    places: tuple[Place, ...]


@dataclass(frozen=True)
class War:
    name: str
    fronts: tuple[Front, ...]

    def active(self, year: int) -> bool:
        return any(_on(front, year) for front in self.fronts)


def _on(front: Front, year: int) -> bool:
    return front.start <= year <= (front.end or END_YEAR)


def war(name: str, start: int, end: int | None, *places: Place) -> War:
    return War(name, (Front(start, end, places),))


# fmt: off
WARS: tuple[War, ...] = (
    War("World War I", (
        Front(1914, 1918, ((50.0, 3.0), (52.0, 24.0), (49.0, 25.0), (44.0, 21.0), (40.0, 42.0),
                           (33.0, 44.0), (31.5, 35.0), (-6.0, 36.0))),
        Front(1915, 1918, ((46.0, 13.5),)),
        Front(1915, 1916, ((40.2, 26.3),)),
    )),
    war("Mexican Revolution", 1910, 1920, (23.0, -102.0), (19.4, -99.1)),
    war("Russian Civil War", 1917, 1922, (55.7, 37.6), (51.0, 40.0), (55.0, 61.0),
        (52.0, 104.0), (47.0, 35.0)),
    War("Chinese Civil War", (
        Front(1927, 1936, ((28.0, 115.0), (26.0, 114.0))),
        Front(1946, 1949, ((36.0, 117.0), (41.8, 123.4), (32.0, 118.8))),
    )),
    war("Chaco War", 1932, 1935, (-21.0, -60.0)),
    war("Second Italo-Ethiopian War", 1935, 1937, (9.0, 39.0)),
    war("Spanish Civil War", 1936, 1939, (40.4, -3.7), (41.5, 0.5), (37.4, -6.0)),
    war("Second Sino-Japanese War", 1937, 1945, (31.2, 121.5), (32.0, 118.8), (30.6, 114.3),
        (35.0, 115.0), (28.2, 113.0), (23.1, 113.3), (40.0, 116.4)),
    War("World War II", (
        Front(1939, 1939, ((52.2, 21.0),)),
        Front(1940, 1940, ((49.0, 2.5), (51.0, 4.0))),
        Front(1940, 1941, ((51.5, -0.1),)),
        Front(1939, 1945, ((50.0, -30.0),)),  # the Atlantic
        Front(1940, 1943, ((31.0, 25.0), (36.8, 10.2))),
        Front(1941, 1945, ((55.7, 37.6), (48.7, 44.5), (59.9, 30.3), (50.5, 30.5), (44.0, 20.0),
                           (21.3, -157.9), (-9.4, 160.0), (1.3, 103.8), (19.0, 96.0),
                           (-6.0, 147.0))),
        Front(1943, 1945, ((42.0, 13.0), (14.0, 145.0))),
        Front(1944, 1945, ((49.3, -0.5), (51.0, 6.0), (52.5, 13.4), (11.0, 125.0), (26.5, 128.0),
                           (35.7, 139.7), (34.4, 132.5))),
    )),
    war("Indonesian War of Independence", 1945, 1949, (-7.25, 112.75), (-7.0, 110.0)),
    war("First Indochina War", 1946, 1954, (21.0, 105.8), (21.4, 103.0)),
    war("Greek Civil War", 1946, 1949, (40.5, 21.5)),
    war("Colombian conflict", 1948, 2016, (4.6, -74.0), (6.2, -75.6)),
    war("Korean War", 1950, 1953, (38.0, 127.5), (35.2, 129.0), (39.0, 125.7)),
    war("Algerian War", 1954, 1962, (36.0, 3.0), (35.0, 6.0)),
    War("Vietnam War", (
        Front(1955, 1975, ((16.5, 107.0), (10.8, 106.7), (21.0, 105.8), (17.0, 105.5))),
        Front(1970, 1979, ((11.6, 104.9),)),  # Cambodia, into the war with Vietnam
    )),
    War("Sudanese civil wars", (
        Front(1955, 1972, ((7.0, 30.0),)),
        Front(1983, 2005, ((7.0, 30.0), (9.0, 31.0))),
        Front(2003, 2010, ((13.0, 24.0),)),  # Darfur
        Front(2023, None, ((15.6, 32.5), (13.0, 24.0))),
    )),
    war("Guatemalan Civil War", 1960, 1996, (15.0, -90.5)),
    war("Angolan wars", 1961, 2002, (-12.5, 17.0), (-9.0, 14.0)),
    War("Ethiopia and Eritrea", (
        Front(1961, 1991, ((15.3, 38.9), (13.0, 39.5))),
        Front(1998, 2000, ((14.9, 38.7),)),
        Front(2020, 2022, ((13.5, 39.5),)),  # Tigray
    )),
    War("Mozambican wars", (
        Front(1964, 1974, ((-13.0, 38.0),)),
        Front(1977, 1992, ((-18.0, 35.0),)),
    )),
    war("Nigerian Civil War", 1967, 1970, (5.5, 7.5)),
    war("Bangladesh Liberation War", 1971, 1971, (23.7, 90.4)),
    war("Lebanese Civil War", 1975, 1990, (33.9, 35.5)),
    war("East Timor", 1975, 1999, (-8.8, 125.7)),
    war("Afghanistan", 1978, 2021, (34.5, 69.2), (31.6, 65.7)),
    war("Iran-Iraq War", 1980, 1988, (30.5, 48.0), (33.5, 45.5)),
    war("Ugandan Bush War", 1980, 1986, (0.5, 32.5)),
    war("Sri Lankan Civil War", 1983, 2009, (9.3, 80.4)),
    war("Somali Civil War", 1988, None, (2.0, 45.3)),
    war("Liberian civil wars", 1989, 2003, (6.3, -10.8)),
    war("Rwanda", 1990, 1994, (-1.9, 30.0)),
    war("Sierra Leone Civil War", 1991, 2002, (8.5, -12.0)),
    war("Algerian Civil War", 1991, 2002, (36.5, 3.0)),
    war("Yugoslav Wars", 1991, 2001, (45.3, 18.8), (43.9, 18.4), (42.6, 21.0)),
    war("Burundian Civil War", 1993, 2005, (-3.4, 29.9)),
    war("Chechen wars", 1994, 2009, (43.3, 45.7)),
    War("Congo wars", (
        Front(1996, 2003, ((0.5, 25.2), (-6.0, 23.5))),
        Front(1996, None, ((-1.7, 29.2),)),  # the Kivus
    )),
    war("Iraq", 2003, 2017, (33.3, 44.4), (36.3, 43.1)),
    war("Boko Haram insurgency", 2009, None, (11.8, 13.2)),
    war("Syrian Civil War", 2011, 2024, (36.2, 37.2), (33.5, 36.3), (35.3, 40.1)),
    war("Sahel insurgency", 2012, None, (16.3, -3.0), (14.0, 1.0)),
    war("South Sudanese Civil War", 2013, 2020, (7.5, 31.0)),
    war("Yemeni Civil War", 2014, None, (15.4, 44.2), (13.0, 44.0)),
    War("Russia and Ukraine", (
        Front(2014, None, ((48.0, 38.0),)),
        Front(2022, None, ((47.8, 35.2), (49.9, 36.3), (50.45, 30.5))),
    )),
    war("Myanmar civil war", 2021, None, (21.9, 96.0), (19.7, 96.1)),
    war("Gaza war", 2023, None, (31.4, 34.4)),
)
# fmt: on


def active(year: int) -> list[War]:
    return [w for w in WARS if w.active(year)]


def draw(year: float, view: earthview.View, rng: random.Random) -> curtain.Grid:
    """The wars at `year` (with its fraction): fronts flicker, new ones flash."""
    grid = earthview.dark(view)
    whole = int(year)
    new = (year - whole) * YEAR_FRAMES < FLASH
    for each in WARS:
        for front in each.fronts:
            if not _on(front, whole):
                continue
            colour: RGB = WHITE if new and front.start == whole else rng.choice(FIRE)
            for lat, lon in front.places:
                spot = view.pixel(lat, lon)
                if spot:
                    grid[spot[1]][spot[0]] = colour
    earthview.bar(grid, len(active(whole)) / curtain.CURTAIN_COLUMNS, BAR)
    earthview.caption(grid, str(whole))
    return grid


def frames(rng: random.Random, knobs: Settings) -> Iterator[curtain.Grid]:
    """The years round and round, the globe spinning on throughout."""
    turning = earthview.Turning(20.0)  # Europe first
    years = END_YEAR - FIRST_YEAR + 1
    loop = (years + HOLD_YEARS) * YEAR_FRAMES
    for step in itertools.count():
        year = FIRST_YEAR + min(step % loop / YEAR_FRAMES, years - 1e-6)
        yield draw(year, turning.view(knobs), rng)
