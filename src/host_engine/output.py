"""The output of an adapter: the color decision, the palette and each line format.

It uses the standard library only. Its functions return text; the caller prints it.
"""

from __future__ import annotations

import os
from enum import StrEnum
from typing import IO

__all__ = [
    "STYLES",
    "Style",
    "converged_line",
    "decorated",
    "plan_line",
    "result_line",
    "styled",
]


class Style(StrEnum):
    """What a style says, with its SGR parameters.

    Only base colors, bold and dim: the theme of the terminal decides the
    shade. A style never replaces a word or a marker.
    """

    GOOD = "32"
    WAITS = "33"
    ATTENTION = "1;33"
    ERROR = "1;31"
    QUIET = "2"
    STRONG = "1"


STYLES: dict[str, Style] = {
    "=": Style.QUIET,
    "~": Style.WAITS,
    "+": Style.GOOD,
    "!": Style.ERROR,
    "-": Style.ATTENTION,
}
"""The style of each change kind, for callers that print plan lines."""


def decorated(stream: IO[str], *, verbose: bool = False) -> bool:
    """Whether `stream` is a terminal that takes colors and a progress display.

    Verbose output, a dumb, unset or empty `TERM`, `NO_COLOR` and `CI` turn
    them off.
    """
    return (
        stream.isatty()
        and not verbose
        and (os.environ.get("TERM") or "dumb") != "dumb"
        and "NO_COLOR" not in os.environ
        and not os.environ.get("CI")
    )


def styled(text: str, style: str, *, color: bool) -> str:
    """`text` wrapped in the SGR `style` when `color` is set.

    A caller with more than one line splits them, or one style spans them all.
    """
    return f"\033[{style}m{text}\033[0m" if color else text


def plan_line(kind: str, text: str, *, color: bool) -> str:
    """A planned change: its marker `kind` and what it names, in one style."""
    return styled(f"{kind} {text}", STYLES[kind], color=color)


def result_line(kind: str, words: str, rest: str = "", *, color: bool) -> str:
    """A result whose `words` have the plan style of `kind`; `rest` has none.

    `+` marks an applied change, `-` what the operator must know or do.
    """
    return styled(words, STYLES[kind], color=color) + rest


def converged_line(label: str, updates: int, actions: int, *, color: bool) -> str:
    """The counts of a phase: one above 0 stands out, a line of zeros steps back."""
    files, runtime = (
        styled(str(count), Style.STRONG, color=color and count > 0)
        for count in (updates, actions)
    )
    line = f"{label} converged: {files} files updated, {runtime} runtime actions."

    return styled(line, STYLES["="], color=color and not updates and not actions)
