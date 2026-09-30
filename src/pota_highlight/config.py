"""Settings: built-in defaults, overridden by an optional TOML file."""
from __future__ import annotations

import ipaddress
import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "pota-highlight" / "config.toml"

RGB = tuple[int, int, int]


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    listen_address: str = "224.0.0.1"
    listen_port: int = 2237
    multicast_interface: str = "0.0.0.0"

    spots_url: str = "https://api.pota.app/spot/activator/"
    poll_interval: float = 90.0
    request_timeout: float = 20.0
    include_modes: frozenset[str] = frozenset()   # empty = any mode not excluded
    exclude_modes: frozenset[str] = frozenset({"SSB", "CW", "FM"})
    skip_qrt: bool = True
    match_band: bool = True
    extra_calls: frozenset[str] = frozenset({"POTA"})

    hunted_parks_file: Path = Path.home() / "tmp" / "myHuntedParks.json"

    spotted_background: RGB = (255, 0, 0)
    spotted_foreground: RGB = (255, 255, 255)
    needed_background: RGB = (0, 0, 255)
    needed_foreground: RGB = (255, 255, 255)

    logger_address: str | None = None     # None = do not send QSOs anywhere
    logger_port: int = 5555
    logger_grace: float = 30 * 60         # seconds a spot counts after it went away


def _ip(raw):
    if not isinstance(raw, str):
        raise TypeError("expected a string")
    return str(ipaddress.IPv4Address(raw))


def _port(raw):
    if not isinstance(raw, int) or isinstance(raw, bool) or not 1 <= raw <= 65535:
        raise ValueError("expected a port number 1-65535")
    return raw


def _positive(raw):
    if not isinstance(raw, (int, float)) or isinstance(raw, bool) or raw <= 0:
        raise ValueError("expected a positive number")
    return float(raw)


def _bool(raw):
    if not isinstance(raw, bool):
        raise TypeError("expected true or false")
    return raw


def _str(raw):
    if not isinstance(raw, str) or not raw:
        raise TypeError("expected a non-empty string")
    return raw


def _upper_set(raw):
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise TypeError("expected a list of strings")
    return frozenset(x.strip().upper() for x in raw if x.strip())


def _path(raw):
    return Path(_str(raw)).expanduser()


def _color(raw):
    if not isinstance(raw, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", raw):
        raise ValueError('expected a color like "#FF0000"')
    return tuple(int(raw[i:i + 2], 16) for i in (1, 3, 5))


_KEYS = {
    ("wsjtx", "address"): ("listen_address", _ip),
    ("wsjtx", "port"): ("listen_port", _port),
    ("wsjtx", "interface"): ("multicast_interface", _ip),
    ("spots", "url"): ("spots_url", _str),
    ("spots", "poll_interval"): ("poll_interval", _positive),
    ("spots", "request_timeout"): ("request_timeout", _positive),
    ("spots", "include_modes"): ("include_modes", _upper_set),
    ("spots", "exclude_modes"): ("exclude_modes", _upper_set),
    ("spots", "skip_qrt"): ("skip_qrt", _bool),
    ("spots", "match_band"): ("match_band", _bool),
    ("spots", "extra_calls"): ("extra_calls", _upper_set),
    ("parks", "hunted_file"): ("hunted_parks_file", _path),
    ("colors", "spotted_background"): ("spotted_background", _color),
    ("colors", "spotted_foreground"): ("spotted_foreground", _color),
    ("colors", "needed_background"): ("needed_background", _color),
    ("colors", "needed_foreground"): ("needed_foreground", _color),
    ("logger", "address"): ("logger_address", _ip),
    ("logger", "port"): ("logger_port", _port),
    ("logger", "grace"): ("logger_grace", _positive),
}


def load_config(path: Path | None = None) -> Config:
    """Reads path (or the default location). A missing default file means defaults."""
    explicit = path is not None
    path = path if explicit else DEFAULT_CONFIG_PATH
    if not path.exists():
        if explicit:
            raise ConfigError(f"config file not found: {path}")
        return Config()

    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from None

    values = {}
    for section, table in data.items():
        if not isinstance(table, dict):
            raise ConfigError(f"{path}: '{section}' must be a [section]")
        for key, raw in table.items():
            if (section, key) not in _KEYS:
                raise ConfigError(f"{path}: unknown setting [{section}] {key}")
            attr, convert = _KEYS[(section, key)]
            try:
                values[attr] = convert(raw)
            except (TypeError, ValueError) as e:
                raise ConfigError(f"{path}: [{section}] {key}: {e}") from None
    return replace(Config(), **values)
