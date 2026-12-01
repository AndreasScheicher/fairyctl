"""User configuration from a TOML file outside the repository.

The file lives at ~/.config/fairyctl/config.toml (or under $XDG_CONFIG_HOME), and
$FAIRYCTL_CONFIG can point somewhere else. For example:

    address = "AA:BB:CC:DD:EE:FF"

    [weather]
    latitude = 52.37
    longitude = 4.90
    flag = "nl"         # optional, see fairyctl.flags

    [weather.places.rome]   # more places, for `fairyctl weather --place rome`
    latitude = 41.90
    longitude = 12.50
    flag = "it"

    [tram]
    stop = "30001234"   # OVapi timing point code

    [cycle]             # optional, for `fairyctl cycle`
    places = ["home", "rome"]   # default: home before every other place
    seconds = 150               # how long each one stays up
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_ENV = "FAIRYCTL_CONFIG"


class ConfigError(Exception):
    """The config file exists but can't be used."""


def config_path() -> Path:
    if override := os.environ.get(CONFIG_ENV):
        return Path(override).expanduser()
    base = os.environ.get("XDG_CONFIG_HOME")
    config_home = Path(base) if base else Path.home() / ".config"
    return config_home / "fairyctl" / "config.toml"


def drawings_folder() -> Path:
    """Private drawings for `fairyctl drawing`, next to the config file."""
    return config_path().parent / "drawings"


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Read the config file. A missing file is an empty config."""
    path = path or config_path()
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path}: {exc}") from None


def light_address(config: dict[str, Any]) -> str | None:
    address = config.get("address")
    if address is not None and not isinstance(address, str):
        raise ConfigError(f"'address' must be a string, got {address!r}")
    return address


@dataclass(frozen=True)
class Place:
    latitude: float
    longitude: float
    flag: str | None = None  # a country code from fairyctl.flags


def weather_place(config: dict[str, Any], name: str | None = None) -> Place:
    """Home, from [weather], or another place from [weather.places.<name>]."""
    home = _section(config, "weather", "latitude = ... and longitude = ...")
    if name is None:
        return _place(home, "[weather]")
    places = home.get("places")
    places = places if isinstance(places, dict) else {}
    section = places.get(name)
    if not isinstance(section, dict):
        known = f" (configured: {', '.join(sorted(places))})" if places else ""
        raise ConfigError(
            f"add a [weather.places.{name}] section with latitude and longitude"
            f" to {config_path()}{known}"
        )
    return _place(section, f"[weather.places.{name}]")


def _place(section: dict[str, Any], title: str) -> Place:
    try:
        latitude, longitude = float(section["latitude"]), float(section["longitude"])
    except (KeyError, TypeError, ValueError):
        raise ConfigError(f"{title} needs numbers for latitude and longitude") from None
    flag = section.get("flag")
    if flag is not None and not isinstance(flag, str):
        raise ConfigError(f'{title}: flag must be a country code like "nl", got {flag!r}')
    return Place(latitude, longitude, flag)


def weather_places(config: dict[str, Any]) -> list[str]:
    """The names of the places other than home, as configured."""
    places = config.get("weather", {}).get("places", {})
    return sorted(places) if isinstance(places, dict) else []


def cycle_settings(config: dict[str, Any]) -> tuple[list[str] | None, float | None]:
    """The [cycle] section: the order of places and the seconds per place, or None
    for each that isn't set."""
    section = config.get("cycle", {})
    if not isinstance(section, dict):
        raise ConfigError("[cycle] must be a section")
    places = section.get("places")
    if places is not None and (
        not isinstance(places, list) or not places or not all(isinstance(p, str) for p in places)
    ):
        raise ConfigError('[cycle] places must be a list of names, like ["home", "rome"]')
    seconds = section.get("seconds")
    if seconds is not None and (not isinstance(seconds, int | float) or seconds <= 0):
        raise ConfigError(f"[cycle] seconds must be a positive number, got {seconds!r}")
    return places, None if seconds is None else float(seconds)


def tram_stop(config: dict[str, Any]) -> str:
    section = _section(config, "tram", 'stop = "<OVapi timing point code>"')
    stop = section.get("stop")
    if not isinstance(stop, str) or not stop:
        raise ConfigError('[tram] needs stop = "<OVapi timing point code>", as a string')
    return stop


def _section(config: dict[str, Any], name: str, example: str) -> dict[str, Any]:
    section = config.get(name)
    if not isinstance(section, dict):
        raise ConfigError(f"add a [{name}] section with {example} to {config_path()}")
    return section
