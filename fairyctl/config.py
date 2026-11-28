"""User configuration from a TOML file outside the repository.

The file lives at ~/.config/fairyctl/config.toml (or under $XDG_CONFIG_HOME), and
$FAIRYCTL_CONFIG can point somewhere else. For example:

    address = "AA:BB:CC:DD:EE:FF"
"""

from __future__ import annotations

import os
import tomllib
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
