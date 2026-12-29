"""Config parsing/validation tests (offline)."""

import json
import tempfile
import unittest
from pathlib import Path

from network_monitor.config import ConfigError, load_config, parse_config


class TestParseConfig(unittest.TestCase):
    def test_object_form_all_types(self):
        targets = parse_config({"targets": [
            {"name": "a", "type": "tcp", "host": "127.0.0.1", "port": 22},
            {"name": "b", "type": "dns", "host": "localhost"},
            {"name": "c", "type": "http", "url": "http://127.0.0.1:8000/"},
            {"name": "d", "type": "icmp", "host": "127.0.0.1",
             "interval": 30, "timeout": 2},
        ]})
        self.assertEqual([t.type for t in targets], ["tcp", "dns", "http", "icmp"])
        self.assertEqual(targets[0].display_address, "127.0.0.1:22")
        self.assertEqual(targets[2].host, "127.0.0.1")  # derived from URL
        self.assertEqual(targets[0].interval, 60.0)  # default
        self.assertEqual(targets[3].timeout, 2.0)

    def test_list_form(self):
        targets = parse_config([{"name": "a", "type": "dns", "host": "localhost"}])
        self.assertEqual(len(targets), 1)

    def test_invalid_configs_raise(self):
        bad = [
            {},  # no targets key
            {"targets": []},  # empty
            [{"name": "", "type": "dns", "host": "x"}],
            [{"name": "a", "type": "snmp", "host": "x"}],
            [{"name": "a", "type": "tcp", "host": "x"}],  # missing port
            [{"name": "a", "type": "tcp", "host": "x", "port": 70000}],
            [{"name": "a", "type": "tcp", "host": "x", "port": "22"}],
            [{"name": "a", "type": "dns"}],  # missing host
            [{"name": "a", "type": "http"}],  # missing url
            [{"name": "a", "type": "http", "url": "ftp://example.com"}],
            [{"name": "a", "type": "dns", "host": "x", "interval": 0}],
            [{"name": "a", "type": "dns", "host": "x", "timeout": -1}],
            [{"name": "a", "type": "dns", "host": "x"},
             {"name": "a", "type": "dns", "host": "y"}],  # duplicate name
            ["not-an-object"],
        ]
        for data in bad:
            with self.subTest(data=data):
                with self.assertRaises(ConfigError):
                    parse_config(data)

    def test_load_config_file_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "targets.json"
            good.write_text(json.dumps(
                {"targets": [{"name": "a", "type": "icmp", "host": "127.0.0.1"}]}
            ), encoding="utf-8")
            self.assertEqual(load_config(good)[0].name, "a")

            broken = Path(tmp) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_config(broken)

            with self.assertRaises(ConfigError):
                load_config(Path(tmp) / "missing.json")


if __name__ == "__main__":
    unittest.main()
