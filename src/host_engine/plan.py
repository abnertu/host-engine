"""The plan of an adapter: what `converge` would change.

`Kind` is the marker of a plan line. `Change` describes each marker.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .output import Style, plan_line, styled

# = unchanged, ~ change, + addition, ! conflict, - skipped. The symbol carries
# the meaning; color only emphasizes it on a terminal.
type Kind = Literal["=", "~", "+", "!", "-"]

PENDING_KINDS = ("~", "+")


@dataclass(frozen=True)
class Change:
    """One line of a plan. `text` names the resource.

    `kind` is one of these markers:

    - `=`: no change
    - `~`: a change
    - `+`: an addition
    - `!`: a conflict
    - `-`: a skipped resource or a note
    """

    kind: Kind
    text: str


def render(
    changes: Iterable[Change], name: str, *, color: bool = False, verbose: bool = False
) -> str:
    """Return one line for each change, then a summary line.

    The `=` lines need `verbose`. The summary counts the `~` and `+` lines as
    changes and the `=` lines as unchanged. `name` is the name of the adapter
    in it.
    """
    lines: list[str] = []
    pending = unchanged = 0
    for change in changes:
        pending += change.kind in PENDING_KINDS
        unchanged += change.kind == "="
        if verbose or change.kind != "=":
            lines.append(plan_line(change.kind, change.text, color=color))

    noun = "change" if pending == 1 else "changes"
    summary = f"{name} plan: {pending} {noun}, {unchanged} unchanged."
    lines.append(styled(summary, Style.STRONG, color=color))

    return "\n".join(lines)
