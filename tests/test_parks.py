import json
import os
import tempfile
import unittest
from pathlib import Path

from pota_highlight.parks import HuntedParks


class HuntedParksTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "parks.json"
        self.mtime = 1_000_000_000

    def tearDown(self):
        self.dir.cleanup()

    def write(self, text):
        self.path.write_text(text)
        self.mtime += 10
        os.utime(self.path, (self.mtime, self.mtime))

    def test_missing_file_means_not_needed(self):
        self.assertFalse(HuntedParks(self.path).is_needed("US-0001"))

    def test_reload_on_change(self):
        parks = HuntedParks(self.path)
        self.write(json.dumps(["us-0001"]))
        self.assertFalse(parks.is_needed("US-0001"))
        self.assertTrue(parks.is_needed("US-0002"))
        self.write(json.dumps(["US-0001", "US-0002"]))
        self.assertFalse(parks.is_needed("US-0002"))

    def test_bad_file_keeps_previous_list(self):
        parks = HuntedParks(self.path)
        self.write(json.dumps(["US-0001"]))
        parks.refresh()
        with self.assertLogs("pota_highlight.parks", "ERROR"):
            self.write("[not json")
            parks.refresh()
        self.assertFalse(parks.is_needed("US-0001"))
        self.assertTrue(parks.is_needed("US-0002"))

    def test_no_reference(self):
        self.write("[]")
        self.assertFalse(HuntedParks(self.path).is_needed(None))


if __name__ == "__main__":
    unittest.main()
