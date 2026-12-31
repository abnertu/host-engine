"""Format the output of an adapter: the color decision, the palette and each
line.

The functions return text, and the caller prints it. The module needs only the
standard library. `STYLES` holds the style of each change kind.
"""

from __future__ import annotations

import os
from enum import StrEnum
from typing import IO

__all__ = [
    "RESET",
    "STYLES",
    "Style",
    "converged_line",
    "decorated",
    "plan_line",
    "result_line",
    "styled",
]


class Style(StrEnum):
    """The meaning of a style, with its SGR parameters.

    It uses only base colors, bold and dim, so the theme of the terminal
    decides the shade. A style never replaces a word or a marker.
    """

    GOOD = "32"
    WAITS = "33"
    ATTENTION = "1;33"
    ERROR = "1;31"
    REMOVED = "31"
    HEADING = "1;36"
    COMMAND = "36"
    QUIET = "2"
    STRONG = "1"


RESET: str = "\033[0m"
"""The sequence that ends each style."""

STYLES: dict[str, Style] = {
    "=": Style.QUIET,
    "~": Style.WAITS,
    "+": Style.GOOD,
    "!": Style.ERROR,
    "-": Style.ATTENTION,
}
"""The style of each change kind, for callers that print plan lines."""


def decorated(stream: IO[str], *, verbose: bool = False) -> bool:
    """Return whether `stream` takes colors and a progress display.

    It must be a terminal. These settings turn colors off:

    - `verbose`
    - `TERM` that is `dumb`, empty or not set
    - `NO_COLOR`, with any value
    - `CI` that is not empty
    """
    return (
        stream.isatty()
        and not verbose
        and (os.environ.get("TERM") or "dumb") != "dumb"
        and "NO_COLOR" not in os.environ
        and not os.environ.get("CI")
    )


def styled(text: str, style: str, *, color: bool) -> str:
    """Return `text` in the SGR style `style` if `color` is set, or else
    unchanged.

    The style ends before each newline, and an empty line gets none.
    """
    if not color:
        return text

    return "\n".join(
        f"\033[{style}m{line}{RESET}" if line else "" for line in text.split("\n")
    )


def plan_line(kind: str, text: str, *, color: bool) -> str:
    """Return the line of a planned change: the marker `kind` and `text` in one
    style.

    `kind` is a key of `STYLES`. Another value raises `KeyError`.
    """
    return styled(f"{kind} {text}", STYLES[kind], color=color)


def result_line(kind: str, words: str, rest: str = "", *, color: bool) -> str:
    """Return a result line: `words` in the plan style of `kind`, then `rest`
    without a style.

    Use `+` for an applied change and `-` for what the operator must know or
    do. The marker itself is not in the line. `kind` is a key of `STYLES`.
    Another value raises `KeyError`.
    """
    return styled(words, STYLES[kind], color=color) + rest


def converged_line(label: str, updates: int, actions: int, *, color: bool) -> str:
    """Return the line with the counts of the phase `label`.

    `updates` counts files and `actions` counts runtime actions. A count above
    0 is bold. A line with two zeros is dim.
    """
    files, runtime = (
        styled(str(count), Style.STRONG, color=color and count > 0)
        for count in (updates, actions)
    )
    line = f"{label} converged: {files} files updated, {runtime} runtime actions."

    return styled(line, STYLES["="], color=color and not updates and not actions)
