import unittest

from pota_highlight.matching import Spot
from pota_highlight.spots import SpotBoard, parse_spots

RAW = [
    {"activator": "k1a", "reference": "US-0001", "frequency": "14074", "mode": "FT8", "comments": ""},
    {"activator": "K1A", "reference": "US-0001", "frequency": "7074.0", "mode": "FT8", "comments": None},
    {"activator": "W1AW/P", "reference": "US-0002", "frequency": "", "mode": "", "comments": "tnx"},
    {"activator": "N1SSB", "reference": "US-0003", "frequency": "14250", "mode": "SSB", "comments": ""},
    {"activator": "N1QRT", "reference": "US-0004", "frequency": "14074", "mode": "FT8", "comments": "qrt now"},
    {"activator": "", "reference": "US-0005"},
    "junk",
]


class ParseSpotsTest(unittest.TestCase):
    def test_filters_and_merges(self):
        spots = parse_spots(RAW, exclude_modes=frozenset({"SSB"}))
        self.assertEqual(set(spots), {"K1A", "W1AW"})
        self.assertEqual(spots["K1A"], Spot("K1A", "US-0001", frozenset({"20m", "40m"})))
        self.assertEqual(spots["W1AW"], Spot("W1AW/P", "US-0002", frozenset()))

    def test_include_modes(self):
        spots = parse_spots(RAW, include_modes=frozenset({"SSB"}))
        self.assertEqual(set(spots), {"N1SSB"})

    def test_keep_qrt(self):
        self.assertIn("N1QRT", parse_spots(RAW, skip_qrt=False))


class SpotBoardTest(unittest.TestCase):
    def test_extras_and_generation(self):
        board = SpotBoard(["POTA", "k1a"])
        gen0, spots = board.snapshot()
        self.assertEqual(set(spots), {"POTA", "K1A"})
        board.replace({"K1A": Spot("K1A", "US-0001")})
        gen1, spots = board.snapshot()
        self.assertGreater(gen1, gen0)
        self.assertEqual(spots["K1A"].reference, "US-0001")   # real spot wins
        board.replace({})
        self.assertIsNone(board.snapshot()[1]["K1A"].reference)


if __name__ == "__main__":
    unittest.main()
