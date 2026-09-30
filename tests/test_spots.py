import unittest

from pota_highlight.matching import Park, Spot
from pota_highlight.spots import SpotBoard, parse_spots

RAW = [
    {"activator": "k1a", "reference": "US-0001", "frequency": "14074", "mode": "FT8", "comments": ""},
    {"activator": "K1A", "reference": "US-0001", "frequency": "7074.0", "mode": "FT8", "comments": None},
    {"activator": "K2B", "reference": "us-0006", "locationDesc": "US-ME,US-NH", "name": "A Park",
     "frequency": "14074", "mode": "FT8"},
    {"activator": "K2B", "reference": "US-0007", "locationDesc": "US-ME", "name": "B Park",
     "frequency": "14074", "mode": "FT8"},
    {"activator": "W1AW/P", "reference": "US-0002", "frequency": "", "mode": "", "comments": "tnx"},
    {"activator": "N1SSB", "reference": "US-0003", "frequency": "14250", "mode": "SSB", "comments": ""},
    {"activator": "N1QRT", "reference": "US-0004", "frequency": "14074", "mode": "FT8", "comments": "qrt now"},
    {"activator": "", "reference": "US-0005"},
    "junk",
]


class ParseSpotsTest(unittest.TestCase):
    def test_filters_and_merges(self):
        spots = parse_spots(RAW, exclude_modes=frozenset({"SSB"}))
        self.assertEqual(set(spots), {"K1A", "K2B", "W1AW"})
        self.assertEqual(spots["K1A"], Spot("K1A", "US-0001", frozenset({"20m", "40m"}),
                                            (Park("US-0001"),)))
        self.assertEqual(spots["W1AW"], Spot("W1AW/P", "US-0002", frozenset(), (Park("US-0002"),)))

    def test_two_fer_keeps_every_park(self):
        spot = parse_spots(RAW)["K2B"]
        self.assertEqual(spot.reference, "US-0006")
        self.assertEqual(spot.parks, (Park("US-0006", "US-ME,US-NH", "A Park"),
                                      Park("US-0007", "US-ME", "B Park")))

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

    def test_lookup_remembers_spots_for_the_grace_period(self):
        now = [1000.0]
        board = SpotBoard(["POTA", "K1A"], grace=600, clock=lambda: now[0])
        k1a = Spot("K1A/P", "US-0001", parks=(Park("US-0001"),))
        board.replace({"K1A": k1a})
        self.assertEqual(board.lookup("k1a/p"), k1a)
        self.assertIsNone(board.lookup("W1AW"))

        now[0] += 500
        board.replace({})                        # K1A went QRT
        self.assertNotIn("K1A", [k for k, s in board.snapshot()[1].items() if s.parks])
        self.assertEqual(board.lookup("K1A"), k1a)

        now[0] += 101                            # 601 s since last seen
        self.assertIsNone(board.lookup("K1A").reference)   # just the extra call now
        board.replace({})
        self.assertIsNone(board.lookup("K1A").reference)


if __name__ == "__main__":
    unittest.main()
