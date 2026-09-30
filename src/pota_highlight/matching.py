"""Pure helpers for matching decoded messages against spotted callsigns."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

# (low kHz, high kHz, name) -- wide enough to cover all ITU regions
BANDS = (
    (1800, 2000, "160m"),
    (3500, 4000, "80m"),
    (5250, 5450, "60m"),
    (7000, 7300, "40m"),
    (10100, 10150, "30m"),
    (14000, 14350, "20m"),
    (18068, 18168, "17m"),
    (21000, 21450, "15m"),
    (24890, 24990, "12m"),
    (28000, 29700, "10m"),
    (50000, 54000, "6m"),
    (144000, 148000, "2m"),
    (420000, 450000, "70cm"),
)


@dataclass(frozen=True)
class Park:
    reference: str                 # e.g. "US-0001"
    location: str = ""             # e.g. "US-ME", or "US-ME,US-NH" across a state line
    name: str = ""                 # e.g. "Acadia National Park"


@dataclass(frozen=True)
class Spot:
    call: str                      # as spotted, e.g. "W1AW/P"
    reference: str | None          # park, e.g. "US-0001"; None for extra calls
    bands: frozenset[str] = field(default_factory=frozenset)  # empty = unknown
    parks: tuple[Park, ...] = ()   # every park spotted for this call (two-fers)


def band_for_khz(khz: float | None) -> str | None:
    if khz is None:
        return None
    for low, high, name in BANDS:
        if low <= khz <= high:
            return name
    return None


def base_call(call: str) -> str:
    """'<W1AW/P>' -> 'W1AW', 'VE3/W1AW' -> 'W1AW': the longest '/'-separated part."""
    parts = call.strip("<>").upper().split("/")
    return max(parts, key=len)


def find_matches(message: str, spots: Mapping[str, Spot],
                 band: str | None = None) -> list[tuple[str, Spot]]:
    """Returns (token as it appears in the message, spot) for every spotted call.

    spots is keyed by base_call(). When band is given, spots known to be on
    other bands are skipped.
    """
    matches = []
    seen = set()
    for word in message.split():
        token = word.strip("<>")
        if not token or token in seen:
            continue
        seen.add(token)
        spot = spots.get(base_call(token))
        if spot is None:
            continue
        if band is not None and spot.bands and band not in spot.bands:
            continue
        matches.append((token, spot))
    return matches
