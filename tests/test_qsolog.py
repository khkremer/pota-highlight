import dataclasses
import re
import socket
import unittest

from pota_highlight.adif import format_record, parse_records
from pota_highlight.config import Config
from pota_highlight.matching import Park, Spot
from pota_highlight.qsolog import QsoLogger, with_park
from pota_highlight.spots import SpotBoard

# as WSJT-X sends it in a Logged ADIF packet: header, lower-case fields, spaces
WSJTX_ADIF = (
    "\n<adif_ver:5>3.1.0\n<programid:6>WSJT-X\n<EOH>\n"
    "<call:5>K1A/P <gridsquare:4>FN54 <mode:4>MFSK <submode:3>FT4 "
    "<rst_sent:3>-10 <rst_rcvd:3>-12 <qso_date:8>20260930 <time_on:6>120000 "
    "<qso_date_off:8>20260930 <time_off:6>120115 <band:3>20m <freq:9>14.081500 "
    "<station_callsign:6>N0CALL <my_gridsquare:4>FN31 <tx_pwr:1>5 <comment:6>tnx 73 <EOR>"
)


def n1mm_record(message: bytes) -> dict[str, str]:
    text = message.decode("utf-8")
    match = re.fullmatch(r"<command:3>Log<parameters:(\d+)> (.*)", text, re.S)
    assert match and int(match.group(1)) == len(match.group(2)), text
    [record] = parse_records(match.group(2))
    return record


class AdifTest(unittest.TestCase):
    def test_parse_wsjtx_record(self):
        [record] = parse_records(WSJTX_ADIF)
        self.assertEqual(record["CALL"], "K1A/P")
        self.assertEqual(record["SUBMODE"], "FT4")
        self.assertEqual(record["COMMENT"], "tnx 73")
        self.assertNotIn("PROGRAMID", record)
        self.assertEqual(list(record)[:3], ["CALL", "GRIDSQUARE", "MODE"])

    def test_values_may_contain_brackets(self):
        [record] = parse_records("<comment:9>[POTA x] <call:4>K1AB<eor>")
        self.assertEqual(record, {"COMMENT": "[POTA x] ", "CALL": "K1AB"})

    def test_round_trip(self):
        [record] = parse_records(WSJTX_ADIF)
        self.assertEqual(parse_records(format_record(record)), [record])


class WithParkTest(unittest.TestCase):
    def test_adds_park_fields(self):
        [record] = parse_records(WSJTX_ADIF)
        out = with_park(record, Park("US-0006", "US-ME,US-NH", "A Park"))
        self.assertEqual((out["SIG"], out["SIG_INFO"], out["QTH"], out["STATE"]),
                         ("POTA", "US-0006", "US-0006", "ME"))
        self.assertEqual(out["COMMENT"], "[POTA US-0006 US-ME,US-NH A Park] tnx 73")
        self.assertEqual(out["SUBMODE"], "FT4")
        self.assertNotIn("SIG", record)          # the input is not changed

    def test_keeps_existing_fields(self):
        out = with_park({"CALL": "K1A", "STATE": "NH"}, Park("US-0001"))
        self.assertEqual(out, {"CALL": "K1A", "STATE": "NH", "SIG": "POTA",
                               "SIG_INFO": "US-0001", "QTH": "US-0001",
                               "COMMENT": "[POTA US-0001]"})


class QsoLoggerTest(unittest.TestCase):
    def setUp(self):
        self.rumlog = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.rumlog.bind(("127.0.0.1", 0))
        self.rumlog.settimeout(0.5)
        config = dataclasses.replace(Config(), logger_address="127.0.0.1",
                                     logger_port=self.rumlog.getsockname()[1])
        self.board = SpotBoard(["POTA"], grace=600)
        self.logger = QsoLogger(config, self.board)

    def tearDown(self):
        self.logger.close()
        self.rumlog.close()

    def received(self):
        records = []
        try:
            while True:
                records.append(n1mm_record(self.rumlog.recv(4096)))
        except socket.timeout:
            return records

    def test_activator_qso_is_sent_with_park(self):
        self.board.replace({"K1A": Spot("K1A/P", "US-0001", parks=(Park("US-0001", "US-ME"),))})
        self.logger.log_adif(WSJTX_ADIF)
        [record] = self.received()
        self.assertEqual(record["CALL"], "K1A/P")
        self.assertEqual(record["SIG_INFO"], "US-0001")
        self.assertEqual(record["STATE"], "ME")
        self.assertEqual(record["RST_RCVD"], "-12")

    def test_two_fer_is_one_qso_per_park(self):
        self.board.replace({"K1A": Spot("K1A", "US-0001",
                                        parks=(Park("US-0001"), Park("US-0002")))})
        self.logger.log_adif(WSJTX_ADIF)
        self.assertEqual([r["SIG_INFO"] for r in self.received()], ["US-0001", "US-0002"])

    def test_other_qsos_are_not_sent(self):
        self.board.replace({"K2B": Spot("K2B", "US-0001", parks=(Park("US-0001"),))})
        self.logger.log_adif(WSJTX_ADIF)
        self.logger.log_adif(WSJTX_ADIF.replace("<call:5>K1A/P", "<call:4>POTA"))  # extra call
        self.logger.log_adif("garbage")
        self.assertEqual(self.received(), [])


if __name__ == "__main__":
    unittest.main()
