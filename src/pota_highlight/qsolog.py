"""Sends QSOs with POTA activators to a logger, with the park added.

WSJT-X announces every logged QSO over UDP as an ADIF record. When the other
station is a spotted activator, the record gets the park fields and goes to
the logger (RUMlogNG, or anything else that reads N1MM's UDP format). Other
QSOs are left alone; they reach the log by the usual ADIF import, which skips
the ones already sent from here.

The park fields follow pota-connector's convention, so a QSO logged from
WSJT-X looks the same as one logged from the POTA web page.
"""
from __future__ import annotations

import logging
import socket

from .adif import format_record, parse_records
from .config import Config
from .matching import Park
from .spots import SpotBoard

log = logging.getLogger(__name__)


def with_park(fields: dict[str, str], park: Park) -> dict[str, str]:
    """A copy of the record with park fields added; fields already set are kept."""
    out = dict(fields)
    regions = [r.strip() for r in park.location.split(",") if r.strip()]
    added = {
        "SIG": "POTA",
        "SIG_INFO": park.reference,
        "QTH": park.reference,
        # ADIF STATE holds one; a park across a state line keeps the rest in the comment
        "STATE": regions[0].split("-")[-1] if regions else "",
    }
    for name, value in added.items():
        if value and not out.get(name):
            out[name] = value
    note = "[" + " ".join(x for x in ("POTA", park.reference, park.location, park.name) if x) + "]"
    comment = out.get("COMMENT", "").strip()
    out["COMMENT"] = f"{note} {comment}" if comment else note
    return out


def n1mm_message(record: str) -> bytes:
    # RUMlogNG expects exactly one space after the length prefix, none after "Log"
    return f"<command:3>Log<parameters:{len(record)}> {record}".encode("utf-8")


class QsoLogger:
    def __init__(self, config: Config, board: SpotBoard):
        self.address = (config.logger_address, config.logger_port)
        self.board = board
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # a broadcast address works too, as pota-connector uses
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    def log_adif(self, adif_text: str) -> None:
        records = parse_records(adif_text)
        if not records:
            log.warning("logged QSO without an ADIF record: %r", adif_text)
        for fields in records:
            self._log(fields)

    def _log(self, fields: dict[str, str]) -> None:
        call = fields.get("CALL", "").strip()
        spot = self.board.lookup(call) if call else None
        if spot is None or not spot.parks:
            log.info("QSO with %s logged; not a spotted activator, not sent", call or "?")
            return
        # a two-fer is one QSO per park, as the activator logs it
        for park in spot.parks:
            message = n1mm_message(format_record(with_park(fields, park)))
            try:
                self.sock.sendto(message, self.address)
            except OSError as e:
                log.error("QSO with %s at %s NOT sent to %s:%d: %s",
                          call, park.reference, *self.address, e)
                continue
            log.info("QSO with %s at %s sent to %s:%d", call, park.reference, *self.address)

    def close(self) -> None:
        self.sock.close()
