"""End to end: a fake WSJT-X talks to the highlighter over loopback UDP."""
import dataclasses
import json
import socket
import struct
import tempfile
import threading
import types
import unittest
from pathlib import Path

from pota_highlight.config import Config
from pota_highlight.highlighter import Highlighter
from pota_highlight.matching import Spot
from pota_highlight.parks import HuntedParks
from pota_highlight.spots import SpotBoard
from pota_highlight.wsjtx import PacketReader, PacketWriter

WSJTX_ID = "WSJT-X"


def heartbeat_packet():
    w = PacketWriter()
    w.write_QInt32(0)
    w.write_QString(WSJTX_ID)
    w.write_QInt32(3)
    w.write_QString("2.7.0")
    w.write_QString("abc123")
    return bytes(w.packet)


def status_packet(dial_hz):
    w = PacketWriter()
    w.write_QInt32(1)
    w.write_QString(WSJTX_ID)
    w.write_QInt64(dial_hz)
    for s in ("FT8", "", "", "FT8"):          # mode, dx call, report, tx mode
        w.write_QString(s)
    for b in (0, 0, 0):                        # tx enabled, transmitting, decoding
        w.write_QInt8(b)
    w.write_QInt32(1500)                       # rx df
    w.write_QInt32(1500)                       # tx df
    for s in ("N0CALL", "FN42", ""):           # de call, de grid, dx grid
        w.write_QString(s)
    w.write_QInt8(0)                           # tx watchdog
    w.write_QString("")                        # sub mode
    w.write_QInt8(0)                           # fast mode
    w.write_QInt8(0)                           # special operation mode
    return bytes(w.packet)


def decode_packet(message):
    w = PacketWriter()
    w.write_QInt32(2)
    w.write_QString(WSJTX_ID)
    w.write_QInt8(1)                           # new
    w.write_QInt32(12 * 3600 * 1000)           # time
    w.write_QInt32(-10)                        # snr
    w.write_QFloat(0.1)                        # delta t
    w.write_QInt32(1200)                       # delta f
    w.write_QString("~")
    w.write_QString(message)
    w.write_QInt8(0)                           # low confidence
    w.write_QInt8(0)                           # off air
    return bytes(w.packet)


def logged_adif_packet(adif_text):
    w = PacketWriter()
    w.write_QInt32(12)
    w.write_QString(WSJTX_ID)
    w.write_QString(adif_text)
    return bytes(w.packet)


def parse_reply(data):
    reader = PacketReader(data)
    kind = reader.QInt32()
    wsjtx_id = reader.QString()
    if kind != 13:
        return kind, wsjtx_id, None, None, None
    call = reader.QString()
    colors = []
    for _ in range(2):
        spec, _a, r, g, b, _pad = struct.unpack(">bHHHHH", data[reader.ptr_pos:reader.ptr_pos + 11])
        reader.ptr_pos += 11
        colors.append(None if spec == 0 else (r >> 8, g >> 8, b >> 8))
    return kind, wsjtx_id, call, colors[0], colors[1]


class HighlighterTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        parks_file = Path(self.dir.name) / "parks.json"
        parks_file.write_text(json.dumps(["US-0001"]))
        config = dataclasses.replace(Config(), listen_address="127.0.0.1", listen_port=1,
                                     hunted_parks_file=parks_file)
        self.board = SpotBoard(["POTA"])
        self.board.replace({
            "K1A": Spot("K1A", "US-0001", frozenset({"20m"})),   # hunted -> red
            "K2B": Spot("K2B", "US-0002", frozenset({"20m"})),   # needed -> blue
            "K3C": Spot("K3C", "US-0003", frozenset({"40m"})),   # other band
        })
        self.logged = []
        self.highlighter = Highlighter(config, self.board, HuntedParks(parks_file),
                                       types.SimpleNamespace(log_adif=self.logged.append))
        self.stop = threading.Event()

        # grab a free port, then let the highlighter bind it
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        self.highlighter.config = dataclasses.replace(config, listen_port=port)
        self.server = ("127.0.0.1", port)

        self.thread = threading.Thread(target=self.highlighter.run,
                                       args=(self.stop, lambda: None), daemon=True)
        self.thread.start()
        self.assertTrue(self.highlighter.ready.wait(5))

        self.wsjtx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.wsjtx.bind(("127.0.0.1", 0))
        self.wsjtx.settimeout(1.0)

    def tearDown(self):
        self.stop.set()
        self.thread.join(5)
        self.wsjtx.close()
        self.dir.cleanup()

    def send(self, data):
        self.wsjtx.sendto(data, self.server)

    def receive_all(self, timeout=0.5):
        self.wsjtx.settimeout(timeout)
        replies = []
        try:
            while True:
                replies.append(parse_reply(self.wsjtx.recv(2048)))
        except socket.timeout:
            return replies

    def test_session(self):
        self.send(heartbeat_packet())
        self.assertEqual(self.receive_all(), [(0, WSJTX_ID, None, None, None)])

        self.send(status_packet(14_074_000))
        self.send(decode_packet("CQ POTA K1A FN42"))
        self.send(decode_packet("N0CALL K2B -05"))
        self.send(decode_packet("CQ K3C EM10"))        # spotted on 40m only
        self.send(decode_packet("CQ K1ABC FN42"))      # not a whole-word match
        red, blue, white = (255, 0, 0), (0, 0, 255), (255, 255, 255)
        self.assertEqual(self.receive_all(), [
            (13, WSJTX_ID, "POTA", red, white),
            (13, WSJTX_ID, "K1A", red, white),
            (13, WSJTX_ID, "K2B", blue, white),
        ])

        # K1A goes QRT: its highlight is cleared (within one 2 s receive timeout)
        self.board.replace({"K2B": Spot("K2B", "US-0002", frozenset({"20m"}))})
        self.assertEqual(self.receive_all(timeout=3), [(13, WSJTX_ID, "K1A", None, None)])

        # band change clears everything
        self.send(status_packet(7_074_000))
        self.assertEqual(sorted(r[2] for r in self.receive_all()), ["K2B", "POTA"])

        # garbage does not kill the listener
        self.send(b"\xad\xbc\xcb\xda\x00\x00\x00\x03\x00")
        self.send(decode_packet("CQ POTA W1AW FN31"))
        self.assertEqual(self.receive_all(), [(13, WSJTX_ID, "POTA", red, white)])

        # shutdown clears what is still highlighted
        self.stop.set()
        self.thread.join(5)
        self.assertEqual(self.receive_all(), [(13, WSJTX_ID, "POTA", None, None)])

    def test_logged_qso_goes_to_the_qso_logger(self):
        adif = "<EOH><call:3>K1A <mode:3>FT8 <EOR>"
        self.send(logged_adif_packet(adif))
        self.assertEqual(self.receive_all(), [])   # nothing goes back to WSJT-X
        self.assertEqual(self.logged, [adif])


class SameIdOnTwoHostsTest(unittest.TestCase):
    """Two machines running WSJT-X under the same id are kept apart."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        parks_file = Path(self.dir.name) / "parks.json"
        parks_file.write_text("[]")
        board = SpotBoard()
        board.replace({
            "K1A": Spot("K1A", "US-0001", frozenset({"20m"})),
            "K3C": Spot("K3C", "US-0003", frozenset({"40m"})),
        })
        self.highlighter = Highlighter(Config(), board, HuntedParks(parks_file))
        self.sent = []
        self.highlighter.endpoint = types.SimpleNamespace(
            send=lambda addr, data: self.sent.append((addr, parse_reply(data)[2:3])))

    def tearDown(self):
        self.dir.cleanup()

    def test_highlights_go_to_the_right_host(self):
        mac, pluto = ("10.0.1.4", 50001), ("10.0.1.5", 50002)
        self.highlighter.handle(status_packet(14_074_000), mac)
        self.highlighter.handle(status_packet(7_074_000), pluto)
        self.highlighter.handle(decode_packet("CQ POTA K1A FN42"), mac)
        self.highlighter.handle(decode_packet("CQ POTA K3C EM10"), pluto)
        self.assertEqual(self.sent, [(mac, ("K1A",)), (pluto, ("K3C",))])

        # a band change on one host does not clear the other's highlights
        self.sent.clear()
        self.highlighter.handle(status_packet(10_136_000), pluto)
        self.assertEqual(self.sent, [(pluto, ("K3C",))])

        # a restart on a new port is still the same instance
        self.sent.clear()
        self.highlighter.handle(status_packet(14_074_000), ("10.0.1.4", 50003))
        self.assertEqual(self.sent, [])
        self.assertEqual(len(self.highlighter.clients), 2)


if __name__ == "__main__":
    unittest.main()
