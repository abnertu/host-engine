"""Unit tests for host_engine.output."""

import io
import os
import unittest
from unittest import mock

from host_engine.output import ColorDepth, Style, color_depth, styled


class Terminal(io.StringIO):
    def isatty(self):
        return True


class StyledTests(unittest.TestCase):
    def test_a_style_ends_before_each_newline_and_skips_an_empty_line(self):
        """A pager that shows one line at a time keeps the color of that line."""
        self.assertEqual(
            styled("one\n\ntwo\n", Style.ERROR, color=True),
            "\033[1;31mone\033[0m\n\n\033[1;31mtwo\033[0m\n",
        )


class ColorDepthTests(unittest.TestCase):
    def test_the_depth_follows_the_stream_and_its_terminal(self):
        for stream, environment, depth in (
            (io.StringIO(), {"TERM": "xterm-256color"}, ColorDepth.NONE),
            (Terminal(), {"TERM": "xterm-256color", "CI": "1"}, ColorDepth.NONE),
            (Terminal(), {"TERM": "linux"}, ColorDepth.BASIC),
            (Terminal(), {"TERM": "xterm-256color"}, ColorDepth.EXTENDED),
            (
                Terminal(),
                {"TERM": "xterm-256color", "COLORTERM": "truecolor"},
                ColorDepth.TRUECOLOR,
            ),
        ):
            with (
                self.subTest(environment, terminal=stream.isatty()),
                mock.patch.dict(os.environ, environment, clear=True),
            ):
                self.assertIs(color_depth(stream), depth)


if __name__ == "__main__":
    unittest.main()
