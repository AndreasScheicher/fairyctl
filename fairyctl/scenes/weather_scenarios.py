"""Made-up weather for trying out the weather scene: `fairyctl weather --scenario NAME`.

Each scenario covers something the real weather may not show for months, like snow,
a thunderstorm or a gale. The tests draw all of them, so they also guard the scene.
"""

from __future__ import annotations

from fairyctl.scenes.weather import BEAUFORT_LIMITS, Weather

DRY = (0,) * 10


def bft(force: int) -> float:
    """A wind speed in m/s in the middle of this Beaufort force."""
    low = 0.0 if force == 0 else BEAUFORT_LIMITS[force - 1]
    return round((low + BEAUFORT_LIMITS[force]) / 2, 1)


def hours(start: float, *changes: float) -> tuple[float, ...]:
    """Ten hourly temperatures, from `start` changing by the given steps (then flat)."""
    temperatures = [start]
    for hour in range(9):
        step = changes[hour] if hour < len(changes) else 0
        temperatures.append(round(temperatures[-1] + step, 1))
    return tuple(temperatures)


SCENARIOS: dict[str, Weather] = {
    "sunny": Weather(23.4, 24.1, bft(0), 0, 0, True, DRY, hours(23, 1, 1, 0.5, 0, -1, -2, -2)),
    "few-clouds": Weather(17.2, 16.8, bft(2), 25, 1, True, DRY, hours(17, 0.5, 0.5)),
    "partly-cloudy": Weather(14.6, 13.1, bft(3), 50, 2, True, DRY, hours(14, 1, 1, 0, -1)),
    "cloudy-windy": Weather(11.0, 7.5, bft(5), 75, 3, True, DRY, hours(11, 0, -0.5, -0.5)),
    "overcast-calm": Weather(6.2, 4.9, bft(0), 98, 3, True, DRY, hours(6, 0, 0, 0.5)),
    "rain-later": Weather(
        16.0, 15.4, bft(3), 30, 2, True, (0, 0, 0, 10, 30, 55, 80, 90, 60, 30), hours(16, 0, -1)
    ),
    "drizzle": Weather(
        9.3, 7.0, bft(2), 90, 51, True, (40, 35, 25, 20, 10, 5, 0, 0, 0, 0), hours(9, 0.3)
    ),
    "downpour": Weather(
        12.5, 9.8, bft(4), 100, 65, True, (100, 100, 95, 80, 60, 40, 20, 10, 0, 0), hours(12)
    ),
    "thunderstorm": Weather(
        21.0, 22.5, bft(6), 100, 95, True, (90, 85, 70, 50, 30, 10, 0, 0, 0, 0), hours(21, -2, -2)
    ),
    "gale": Weather(
        8.0, 2.1, bft(9), 80, 61, True, (70, 60, 50, 40, 30, 20, 10, 0, 0, 0), hours(8, -0.5)
    ),
    "snow": Weather(
        -1.8, -6.0, bft(2), 95, 73, True, (90, 90, 80, 60, 40, 20, 10, 0, 0, 0), hours(-2, -0.5)
    ),
    "fog": Weather(3.1, 1.0, bft(0), 100, 45, True, DRY, hours(3, 0.5, 0.5, 1)),
    "clear-night": Weather(
        4.0, 1.2, bft(1), 0, 0, False, DRY, hours(4, -0.5, -0.5, -1), moon_phase=0.35
    ),
    "crescent-night": Weather(
        2.0, -1.0, bft(0), 0, 0, False, DRY, hours(2, -1, -1, -1), moon_phase=0.88
    ),
    "cloudy-night": Weather(7.5, 5.0, bft(3), 30, 2, False, DRY, hours(7, -0.5), moon_phase=0.6),
    "night-rain-later": Weather(
        6.0,
        3.0,
        bft(2),
        10,
        1,
        False,
        (0, 0, 20, 50, 80, 90, 50, 20, 0, 0),
        hours(6, -1),
        moon_phase=0.12,
    ),
    "southern-night": Weather(
        19.0, 19.5, bft(1), 0, 0, False, DRY, hours(19, -0.5, -0.5), 0.35, southern=True
    ),
    "frost": Weather(-12.4, -19.6, bft(4), 10, 0, True, DRY, hours(-12, 1, 1, 1, 1)),
    "heatwave": Weather(34.6, 38.2, bft(1), 5, 0, True, DRY, hours(34, 1, 1, 0, -1, -2, -3)),
}
