"""Polling the POTA activator spot feed."""
from __future__ import annotations

import http.client
import json
import logging
import threading
import time
import urllib.request
from collections.abc import Callable, Iterable, Mapping

from . import __version__
from .config import Config
from .matching import Spot, band_for_khz, base_call

log = logging.getLogger(__name__)

# after this long without a successful fetch, spots are dropped as stale
STALE_AFTER = 15 * 60


def _to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_spots(raw: Iterable, include_modes: frozenset[str] = frozenset(),
                exclude_modes: frozenset[str] = frozenset(),
                skip_qrt: bool = True) -> dict[str, Spot]:
    """Turns the API's JSON list into {base_call: Spot}, applying the filters."""
    result: dict[str, Spot] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        call = str(item.get("activator") or "").strip().upper()
        if not call:
            continue
        mode = str(item.get("mode") or "").strip().upper()
        if include_modes and mode not in include_modes:
            continue
        if mode in exclude_modes:
            continue
        if skip_qrt and "QRT" in str(item.get("comments") or "").upper():
            continue

        reference = str(item.get("reference") or "").strip().upper() or None
        band = band_for_khz(_to_float(item.get("frequency")))
        bands = frozenset({band}) if band else frozenset()
        key = base_call(call)
        previous = result.get(key)
        if previous is not None:
            # same activator spotted on several bands: keep the first park
            reference = previous.reference or reference
            bands |= previous.bands
        result[key] = Spot(call, reference, bands)
    return result


class SpotBoard:
    """Thread-safe holder for the current spots, plus the always-highlighted calls."""

    def __init__(self, extra_calls: Iterable[str] = ()):
        self._lock = threading.Lock()
        self._extras = {base_call(c): Spot(c.upper(), None) for c in extra_calls}
        self._spots: Mapping[str, Spot] = dict(self._extras)
        self._generation = 0

    def replace(self, spots: Mapping[str, Spot]) -> None:
        merged = dict(spots)
        for key, spot in self._extras.items():
            merged.setdefault(key, spot)   # a real spot (with a park) wins
        with self._lock:
            self._spots = merged
            self._generation += 1

    def snapshot(self) -> tuple[int, Mapping[str, Spot]]:
        """(generation, spots). The mapping is never mutated after publication."""
        with self._lock:
            return self._generation, self._spots


def fetch_spots(url: str, timeout: float) -> list:
    request = urllib.request.Request(url, headers={
        "User-Agent": f"pota-highlight/{__version__}",
        "Accept": "application/json",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    if not isinstance(data, list):
        raise ValueError(f"expected a JSON list, got {type(data).__name__}")
    return data


class SpotPoller:
    def __init__(self, config: Config, board: SpotBoard):
        self.config = config
        self.board = board

    def fetch_once(self) -> dict[str, Spot]:
        raw = fetch_spots(self.config.spots_url, self.config.request_timeout)
        spots = parse_spots(raw, self.config.include_modes,
                            self.config.exclude_modes, self.config.skip_qrt)
        log.info("%d activator spots, %d after filtering", len(raw), len(spots))
        return spots

    def run(self, stop: threading.Event, heartbeat: Callable[[], None]) -> None:
        interval = self.config.poll_interval
        failures = 0
        last_success = time.monotonic()
        stale = False
        while not stop.is_set():
            try:
                self.board.replace(self.fetch_once())
                failures = 0
                last_success = time.monotonic()
                stale = False
            except (OSError, ValueError, http.client.HTTPException) as e:
                # URLError, HTTPError and timeouts are all OSError
                failures += 1
                log.warning("spot fetch failed (%d in a row): %s", failures, e)
                if not stale and time.monotonic() - last_success > STALE_AFTER:
                    log.warning("no spots for %d minutes; dropping stale spots",
                                STALE_AFTER // 60)
                    self.board.replace({})
                    stale = True
            heartbeat()
            # retry sooner after a failure: 15 s, 30 s, 60 s, ... up to the interval
            delay = interval if failures == 0 else min(interval, 15 * 2 ** (failures - 1))
            stop.wait(delay)
