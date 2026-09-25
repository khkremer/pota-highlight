import unittest

from pota_highlight.matching import Spot, band_for_khz, base_call, find_matches


class BaseCallTest(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(base_call("w1aw"), "W1AW")
        self.assertEqual(base_call("<W1AW/P>"), "W1AW")
        self.assertEqual(base_call("VE3/W1AW"), "W1AW")
        self.assertEqual(base_call("KH6/K1ABC/P"), "K1ABC")


class BandTest(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(band_for_khz(14074), "20m")
        self.assertEqual(band_for_khz(7074.5), "40m")
        self.assertEqual(band_for_khz(50313), "6m")
        self.assertIsNone(band_for_khz(9000))
        self.assertIsNone(band_for_khz(None))


class FindMatchesTest(unittest.TestCase):
    spots = {
        "K1A": Spot("K1A", "US-0001", frozenset({"20m"})),
        "W1AW": Spot("W1AW/P", "US-0002", frozenset({"40m"})),
        "POTA": Spot("POTA", None),
    }

    def tokens(self, message, band=None):
        return [token for token, _ in find_matches(message, self.spots, band)]

    def test_whole_words_only(self):
        self.assertEqual(self.tokens("CQ K1ABC FN42"), [])
        self.assertEqual(self.tokens("CQ K1A FN42"), ["K1A"])

    def test_brackets_and_portable(self):
        self.assertEqual(self.tokens("N0CALL <W1AW/P> -10"), ["W1AW/P"])
        self.assertEqual(self.tokens("N0CALL W1AW R-10"), ["W1AW"])

    def test_several_matches(self):
        self.assertEqual(self.tokens("CQ POTA K1A FN42"), ["POTA", "K1A"])

    def test_band_filter(self):
        self.assertEqual(self.tokens("CQ K1A FN42", band="40m"), [])
        self.assertEqual(self.tokens("CQ K1A FN42", band="20m"), ["K1A"])
        # no known band on the spot: always matches
        self.assertEqual(self.tokens("CQ POTA", band="40m"), ["POTA"])


if __name__ == "__main__":
    unittest.main()
