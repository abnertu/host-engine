"""Unit tests for host_engine.toml."""

import math
import tomllib
import unittest

from host_engine.toml import dump_toml, parse_toml


class TomlTests(unittest.TestCase):
    def test_parse_toml_string_and_bytes(self):
        doc = 'key = "value"\nnumber = 42\n[section]\nenabled = true\n'
        parsed = parse_toml(doc)
        self.assertEqual(parsed["key"], "value")
        self.assertEqual(parsed["number"], 42)
        self.assertEqual(parsed["section"]["enabled"], True)

        parsed_bytes = parse_toml(doc.encode("utf-8"))
        self.assertEqual(parsed_bytes, parsed)

    def test_dump_toml_roundtrip(self):
        original = {
            "title": "TOML Example",
            "count": 10,
            "ratio": 3.14,
            "enabled": True,
            "items": ["apple", "banana"],
            "server": {"host": "127.0.0.1", "port": 8080},
            "clients": [{"id": 1, "name": "one"}, {"id": 2, "name": "two"}],
            "special.key": "dotted",
        }
        dumped = dump_toml(original)
        reloaded = parse_toml(dumped)
        self.assertEqual(reloaded, original)

    def test_dump_toml_escapes_each_character(self):
        characters = [*map(chr, range(0x100)), "\u2028", "\ufeff", "\U0001f600"]
        for character in characters:
            with self.subTest(character=character):
                original = {
                    f"key{character}": f"a{character}b",
                    f"table{character}": {"list": [character]},
                }
                self.assertEqual(tomllib.loads(dump_toml(original)), original)

    def test_dump_toml_special_floats(self):
        for value in (math.inf, -math.inf, math.nan, 1e16, 1e-7, -0.0):
            with self.subTest(value=value):
                reloaded = tomllib.loads(dump_toml({"value": value}))["value"]
                # NaN is not equal to itself, and -0.0 is equal to 0.0.
                self.assertEqual(repr(reloaded), repr(value))

    def test_dump_toml_rejects_a_surrogate(self):
        for data in ({"key": "\ud800"}, {"\ud800": "value"}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                dump_toml(data)


if __name__ == "__main__":
    unittest.main()
