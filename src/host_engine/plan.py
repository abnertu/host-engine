"""Plan output with `= ~ + ! -` markers: what converge would change, reported without changing anything."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .output import Style, plan_line, styled

# = unchanged, ~ change, + addition, ! conflict, - skipped. The symbol carries
# the meaning; color only emphasizes it on a terminal.
Kind = Literal["=", "~", "+", "!", "-"]

PENDING_KINDS = ("~", "+")


@dataclass(frozen=True)
class Change:
    """One planned outcome: its kind and a line that names the resource."""

    kind: Kind
    text: str


def render(changes: Iterable[Change], name: str, *, color: bool = False) -> str:
    """One line per change, then a summary of what would be updated."""
    lines: list[str] = []
    pending = 0
    for change in changes:
        lines.append(plan_line(change.kind, change.text, color=color))
        pending += change.kind in PENDING_KINDS

    lines.append(styled(f"{name} plan: {pending} changes.", Style.STRONG, color=color))

    return "\n".join(lines)
