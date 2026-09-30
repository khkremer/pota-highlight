import tempfile
import unittest
from pathlib import Path

from pota_highlight.config import Config, ConfigError, load_config

ROOT = Path(__file__).resolve().parent.parent


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "config.toml"

    def tearDown(self):
        self.dir.cleanup()

    def load(self, text):
        self.path.write_text(text)
        return load_config(self.path)

    def test_example_config_is_valid(self):
        config = load_config(ROOT / "config.example.toml")
        self.assertEqual(config.extra_calls, frozenset({"POTA", "W2SUZ"}))
        self.assertEqual(config.spotted_background, (255, 0, 0))
        self.assertEqual(config.hunted_parks_file, Path.home() / "tmp" / "myHuntedParks.json")
        self.assertIsNone(config.logger_address)
        self.assertEqual(config.logger_port, 5555)

    def test_overrides(self):
        config = self.load('[wsjtx]\naddress = "127.0.0.1"\nport = 2238\n'
                           '[spots]\nexclude_modes = ["ssb"]\n'
                           '[colors]\nneeded_background = "#00ff80"\n')
        self.assertEqual(config.listen_address, "127.0.0.1")
        self.assertEqual(config.listen_port, 2238)
        self.assertEqual(config.exclude_modes, frozenset({"SSB"}))
        self.assertEqual(config.needed_background, (0, 255, 128))
        self.assertEqual(config.poll_interval, Config.poll_interval)

    def test_logger(self):
        config = self.load('[logger]\naddress = "10.0.1.4"\nport = 5556\ngrace = 600\n')
        self.assertEqual((config.logger_address, config.logger_port, config.logger_grace),
                         ("10.0.1.4", 5556, 600.0))

    def test_errors(self):
        for text in ('[wsjtx]\nprot = 1\n',
                     '[wsjtx]\nport = "2237"\n',
                     '[wsjtx]\naddress = "localhost"\n',
                     '[spots]\npoll_interval = 0\n',
                     '[logger]\naddress = "rumlog.local"\n',
                     '[colors]\nneeded_background = "blue"\n',
                     'port = 1\n',
                     '[wsjtx\n'):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                self.load(text)

    def test_explicit_missing_file(self):
        with self.assertRaises(ConfigError):
            load_config(self.path)


if __name__ == "__main__":
    unittest.main()
