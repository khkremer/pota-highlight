"""Command line entry point."""
from __future__ import annotations

import argparse
import http.client
import logging
import os
import sys
from pathlib import Path

from . import __version__
from .app import run
from .config import DEFAULT_CONFIG_PATH, Config, ConfigError, load_config
from .parks import HuntedParks
from .spots import SpotBoard, SpotPoller

log = logging.getLogger("pota_highlight")


def setup_logging(debug: bool) -> None:
    # journald adds its own timestamps
    fmt = "%(levelname)s [%(threadName)s] %(message)s"
    if not os.environ.get("JOURNAL_STREAM"):
        fmt = "%(asctime)s " + fmt
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, format=fmt)


def print_spots(config: Config) -> int:
    """--once: fetch the spot feed a single time and show what would be highlighted."""
    parks = HuntedParks(config.hunted_parks_file)
    try:
        spots = SpotPoller(config, SpotBoard()).fetch_once()
    except (OSError, ValueError, http.client.HTTPException) as e:
        log.error("spot fetch failed: %s", e)
        return 1
    for key in sorted(spots):
        spot = spots[key]
        needed = "needed" if parks.is_needed(spot.reference) else ""
        bands = ",".join(sorted(spot.bands)) or "?"
        print(f"{spot.call:<12} {spot.reference or '-':<10} {bands:<10} {needed}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pota-highlight",
        description="Highlight POTA activators in WSJT-X: red when spotted, "
                    "blue when the park has not been hunted yet.")
    parser.add_argument("-c", "--config", type=Path,
                        help=f"TOML config file (default: {DEFAULT_CONFIG_PATH}, if present)")
    parser.add_argument("-d", "--debug", action="store_true",
                        help="log every packet and decision")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true",
                       help="validate the config file and exit")
    group.add_argument("--once", action="store_true",
                       help="fetch spots once, print them and exit")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = parser.parse_args(argv)

    setup_logging(args.debug)
    try:
        config = load_config(args.config)
    except ConfigError as e:
        log.error("%s", e)
        return 2   # the systemd unit does not restart on this code

    if args.check:
        print("config OK")
        return 0
    if args.once:
        return print_spots(config)
    log.info("pota-highlight %s starting", __version__)
    return run(config)


if __name__ == "__main__":
    sys.exit(main())
