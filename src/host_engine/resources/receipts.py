"""A receipt: what the owner wrote, and the originals it replaced.

The receipt is the only proof that a native resource belongs to the owner. Each
change writes an intent first, then the change, then the receipt, then clears
the intent, so an interrupted run can complete its record.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Literal, NotRequired, TypedDict, cast

from host_engine import Conflict, Files

VERSION = 1


@dataclass(frozen=True)
class Owner:
    """The project that owns the records, with the names that it gives them.

    Each owner has one state directory, and its adapters share it. No field has
    a default: a default would write state at a place that the project does not
    know.
    """

    # The host directory of the receipts, intents, markers and originals.
    state: str
    # The name in messages, such as `as before NAME`.
    name: str
    # The command that drops a record: `FORGET RECORD`.
    forget: str
    # A file with this text in its name is the owner's, also without a record.
    marker: str
    # Units that carry the deploying session; purge stops them last.
    session_units: frozenset[str]

    def __post_init__(self) -> None:
        """Raise `Conflict` at a value that would misplace or misjudge state."""
        parts = PurePosixPath(self.state).parts
        # The root and at least two directories: `/var` alone is no one's.
        if parts[:1] != ("/",) or len(parts) < 3 or ".." in parts:
            raise Conflict(
                f"Owner.state must be an absolute path of 2 or more parts: {self.state!r}"
            )

        # An empty marker is in each file name, so no original would be saved.
        for field in ("name", "forget", "marker"):
            if not getattr(self, field):
                raise Conflict(f"Owner.{field} must not be empty")

        # In a string, `in` also finds a part of a unit name.
        if not isinstance(cast(object, self.session_units), frozenset):
            raise Conflict("Owner.session_units must be a frozenset")


class FileRecord(TypedDict):
    """A file that the owner wrote, with the state it left."""

    kind: Literal["file"]
    name: str
    path: str
    sha256: str
    mode: str
    uid: int
    gid: int
    # The unit of a unit file or drop-in, which a withdrawal reloads or stops.
    unit: str | None
    dropin: bool
    # The adopted original to restore on withdrawal; None when the owner created it.
    original: str | None


class Original(TypedDict):
    """The file that an adoption replaced. It can hold secrets: never print it.

    It holds `text` when its bytes are UTF-8, `base64` otherwise, or the
    `target` of a symlink.
    """

    path: str
    text: NotRequired[str]
    base64: NotRequired[str]
    target: NotRequired[str]
    mode: str
    uid: int
    gid: int
    package: str | None
    version: str | None
    date: str


class Intent(TypedDict):
    """A change that started: a write of `record`, or a withdrawal of `key`."""

    op: Literal["write", "withdraw"]
    key: str
    record: NotRequired[FileRecord]


class Receipt(TypedDict):
    """What an owner changed on the host, for one adapter."""

    version: int
    records: dict[str, FileRecord]
    # The applied restartTriggers hash of each unit that has triggers.
    triggers: dict[str, str]
    # The applied reloadTriggers hash of each unit that has them.
    reloads: dict[str, str]
    # Runtime state that the owner changed, keyed kind:name: repository, group,
    # capability, sysctl, module and grub-password.
    state: dict[str, dict[str, Any]]


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def file_key(name: str) -> str:
    """The record key of the `environment.etc` entry `name`."""
    return f"file:{name}"


def load_json(files: Files, name: str, what: str) -> object | None:
    """The JSON value in `name`, or None if it does not exist.

    Raise `Conflict` if the file is not valid JSON: the owner never repairs it.
    """
    if not files.path(name).exists():
        return None

    try:
        return json.loads(files.read(name))
    except ValueError:
        raise Conflict(
            f"{what} {name} is corrupt; inspect it, then restore it or remove it"
        ) from None


def load_receipt(files: Files, name: str) -> Receipt | None:
    """The receipt in `name`, or None on a host without one."""
    value = load_json(files, name, "receipt")
    if value is None:
        return None

    if (
        not isinstance(value, dict)
        or cast("dict[str, object]", value).get("version") != VERSION
        or any(
            not isinstance(cast("dict[str, object]", value).get(key), dict)
            for key in ("records", "triggers", "reloads", "state")
        )
    ):
        raise Conflict(f"receipt {name} has an unknown format")

    return cast(Receipt, value)


def save_json(files: Files, name: str, value: object) -> None:
    files.write(name, json.dumps(value, indent=2, sort_keys=True) + "\n", 0o600)
