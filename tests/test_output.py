"""Unit tests for host_engine.output."""

import unittest

from host_engine.output import Style, styled


class StyledTests(unittest.TestCase):
    def test_a_style_ends_before_each_newline_and_skips_an_empty_line(self):
        """A pager that shows one line at a time keeps the color of that line."""
        self.assertEqual(
            styled("one\n\ntwo\n", Style.ERROR, color=True),
            "\033[1;31mone\033[0m\n\n\033[1;31mtwo\033[0m\n",
        )


if __name__ == "__main__":
    unittest.main()
