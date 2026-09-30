"""Listens to WSJT-X decodes and highlights spotted activators."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from .config import Config
from .matching import band_for_khz, base_call, find_matches
from .parks import HuntedParks
from .qsolog import QsoLogger
from .spots import SpotBoard
from .wsjtx import (
    QCOLOR,
    ClosePacket,
    DecodePacket,
    HeartBeatPacket,
    HighlightCallsignPacket,
    InvalidPacket,
    LoggedADIFPacket,
    PacketReader,
    StatusPacket,
    UdpEndpoint,
    WSJTXPacketClassFactory,
)

log = logging.getLogger(__name__)

MY_MAX_SCHEMA = 3
BIND_RETRY_SECONDS = 5

SPOTTED = "spotted"   # activator on the air
NEEDED = "needed"     # ... at a park not hunted yet


@dataclass
class Client:
    """One WSJT-X instance, identified by its id."""
    wsjtx_id: str
    addr: tuple[str, int]
    band: str | None = None
    # token as shown in WSJT-X -> kind (SPOTTED or NEEDED)
    highlighted: dict[str, str] = field(default_factory=dict)


def _qcolor(rgb):
    return QCOLOR.RGBA(255, *rgb)


class Highlighter:
    def __init__(self, config: Config, board: SpotBoard, parks: HuntedParks,
                 qso_logger: QsoLogger | None = None):
        self.config = config
        self.board = board
        self.parks = parks
        self.qso_logger = qso_logger
        self.colors = {
            SPOTTED: (_qcolor(config.spotted_background), _qcolor(config.spotted_foreground)),
            NEEDED: (_qcolor(config.needed_background), _qcolor(config.needed_foreground)),
        }
        self.clients: dict[str, Client] = {}
        self.endpoint: UdpEndpoint | None = None
        self.ready = threading.Event()   # set once listening (used by tests)
        self._generation = None

    def _open(self, stop: threading.Event, heartbeat: Callable[[], None]) -> bool:
        """Binds the socket, retrying while the network is not up yet."""
        c = self.config
        while not stop.is_set():
            try:
                self.endpoint = UdpEndpoint(c.listen_address, c.listen_port,
                                            c.multicast_interface)
                log.info("listening for WSJT-X on %s:%d", c.listen_address, self.endpoint.port)
                self.ready.set()
                return True
            except OSError as e:
                log.warning("cannot listen on %s:%d (%s); retrying in %d s",
                            c.listen_address, c.listen_port, e, BIND_RETRY_SECONDS)
                heartbeat()
                stop.wait(BIND_RETRY_SECONDS)
        return False

    def run(self, stop: threading.Event, heartbeat: Callable[[], None]) -> None:
        if not self._open(stop, heartbeat):
            return
        try:
            while not stop.is_set():
                data, addr = self.endpoint.receive()
                if data is not None:
                    self.handle(data, addr)
                self._sync_spots()
                heartbeat()
        finally:
            self.clear_all()
            self.endpoint.close()

    def handle(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            packet = WSJTXPacketClassFactory.from_udp_packet(addr, data)
            if isinstance(packet, InvalidPacket):
                log.debug("ignoring packet from %s: %s", addr, packet.message)
                return
            # not every packet class parses its id, so read it here
            reader = PacketReader(data)
            reader.QInt32()
            wsjtx_id = reader.QString() or ""
        except Exception as e:   # the vendored parser raises bare Exception
            log.debug("unparseable packet from %s: %s", addr, e)
            return
        log.debug("%s", packet)

        if isinstance(packet, ClosePacket):
            if self.clients.pop(wsjtx_id, None):
                log.info("WSJT-X instance %r closed", wsjtx_id)
            return

        client = self.clients.get(wsjtx_id)
        if client is None:
            client = self.clients[wsjtx_id] = Client(wsjtx_id, addr)
            log.info("WSJT-X instance %r at %s:%d", wsjtx_id, *addr)
        client.addr = addr

        if isinstance(packet, HeartBeatPacket):
            schema = min(packet.max_schema, MY_MAX_SCHEMA)
            self._send(client, HeartBeatPacket.Builder(wsjtx_id, schema))
        elif isinstance(packet, StatusPacket):
            self._on_status(client, packet)
        elif isinstance(packet, DecodePacket):
            self._on_decode(client, packet)
        elif isinstance(packet, LoggedADIFPacket) and self.qso_logger:
            self.qso_logger.log_adif(packet.adif_text)

    def _on_status(self, client: Client, packet: StatusPacket) -> None:
        band = band_for_khz(packet.dial_frequency / 1000) if packet.dial_frequency else None
        if band == client.band:
            return
        log.info("%r is on %s", client.wsjtx_id, band or f"{packet.dial_frequency} Hz")
        client.band = band
        if self.config.match_band:
            # highlights from the old band may not apply; decodes will re-add them
            self._clear(client, list(client.highlighted))

    def _on_decode(self, client: Client, packet: DecodePacket) -> None:
        _, spots = self.board.snapshot()
        band = client.band if self.config.match_band else None
        for token, spot in find_matches(packet.message or "", spots, band):
            kind = NEEDED if self.parks.is_needed(spot.reference) else SPOTTED
            background, foreground = self.colors[kind]
            self._send(client, HighlightCallsignPacket.Builder(
                client.wsjtx_id, token, background, foreground, True))
            if client.highlighted.get(token) != kind:
                log.info("highlight %s (%s) as %s", token, spot.reference or "-", kind)
            client.highlighted[token] = kind

    def _sync_spots(self) -> None:
        """Un-highlights calls that are no longer spotted."""
        generation, spots = self.board.snapshot()
        if generation == self._generation:
            return
        self._generation = generation
        for client in self.clients.values():
            gone = [t for t in client.highlighted if base_call(t) not in spots]
            if gone:
                log.info("clearing %s (no longer spotted)", ", ".join(gone))
                self._clear(client, gone)

    def _clear(self, client: Client, tokens: list[str]) -> None:
        for token in tokens:
            # invalid colors for both background and foreground clear a highlight
            self._send(client, HighlightCallsignPacket.Builder(
                client.wsjtx_id, token, QCOLOR.Uncolor(), QCOLOR.Uncolor(), False))
            client.highlighted.pop(token, None)

    def clear_all(self) -> None:
        for client in self.clients.values():
            self._clear(client, list(client.highlighted))

    def _send(self, client: Client, data: bytes) -> None:
        try:
            self.endpoint.send(client.addr, data)
        except OSError as e:
            log.warning("send to %s:%d failed: %s", *client.addr, e)
