"""The list of parks already hunted, reloaded whenever the file changes."""
from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)


class HuntedParks:
    """Only used from one thread at a time; not locked."""

    def __init__(self, path: Path):
        self.path = path
        self._parks: frozenset[str] = frozenset()
        self._loaded = False
        self._mtime: int | None = None   # of the last file version we looked at
        self._missing_logged = False

    def __len__(self):
        return len(self._parks)

    def refresh(self) -> None:
        try:
            mtime = self.path.stat().st_mtime_ns
        except OSError as e:
            if not self._missing_logged:
                log.warning("hunted parks file unavailable (%s); parks will not be "
                            "marked as needed until it appears", e)
                self._missing_logged = True
            return
        self._missing_logged = False
        if mtime == self._mtime:
            return
        # remember this version even if it is bad, so we complain once per change
        self._mtime = mtime

        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError) as e:
            log.error("could not read %s: %s (keeping previous list)", self.path, e)
            return
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            log.error("%s is not a JSON list of park references (keeping previous list)",
                      self.path)
            return
        self._parks = frozenset(x.strip().upper() for x in data)
        self._loaded = True
        log.info("loaded %d hunted parks from %s", len(self._parks), self.path)

    def is_needed(self, reference: str | None) -> bool:
        """True if the park has not been hunted yet. False when unknown."""
        if not reference:
            return False
        self.refresh()
        return self._loaded and reference.upper() not in self._parks
