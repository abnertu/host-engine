"""Record what an owner changed on a host.

The receipt is the only proof that a resource belongs to the owner. Each change
writes an intent, makes the change, writes the record, and then clears the
intent. So the next run can complete the record of an interrupted run.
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
    """The project that owns the records, with the paths and names that it
    gives them.

    Each owner has one state directory, and all its adapters share it.

    - `state`: the host directory of the receipts, intents, markers and saved
      originals.
    - `name`: the name in messages, such as `as before NAME`.
    - `forget`: the command that drops a record. A message shows it with the
      record key.
    - `marker`: a text in file names. A file with it belongs to the owner, also
      without a record.
    - `session_units`: the units that carry the deploying session, such as a
      network service. A withdrawal does not restart one, because that can end
      the session. A purge stops them last.

    No field has a default. A default would write state at a place that the
    project does not know.

    Raise `Conflict` if a value would misplace or misjudge state:

    - `state` is not an absolute path with at least two parts.
    - `name`, `forget` or `marker` is empty.
    - `session_units` is not a frozenset.
    """

    state: str
    name: str
    forget: str
    marker: str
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
    """A file that the owner wrote, with the state that it left.

    - `kind`: always `file`.
    - `name`: the name of the entry below `/etc`.
    - `path`: the host path.
    - `sha256`: the digest of the bytes, or of the target of a link.
    - `mode`, `uid` and `gid`: the mode in octal digits, and the owner.
    - `unit`: the unit that the file belongs to, or None. A withdrawal stops
      the unit or reloads systemd.
    - `dropin`: whether the file is a drop-in of that unit, not the whole unit.
    - `original`: the host path of the saved original, or None if the owner
      created the file.
    """

    kind: Literal["file"]
    name: str
    path: str
    sha256: str
    mode: str
    uid: int
    gid: int
    unit: str | None
    dropin: bool
    original: str | None


class Original(TypedDict):
    """The file that an adoption replaced. It can hold secrets: never print it.

    It has exactly one of `text`, `base64` for bytes that are not UTF-8, and
    `target` for a symlink. `package` and `version` name the pacman package
    that owned the file. `date` is the day of the adoption.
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
    """A change that started: a `write` of `record`, or a `withdraw` of the
    record `key`.
    """

    op: Literal["write", "withdraw"]
    key: str
    record: NotRequired[FileRecord]


class Receipt(TypedDict):
    """What an owner changed on the host, for one adapter.

    - `version`: the format of the receipt.
    - `records`: the written files by record key.
    - `triggers`: the applied restart hash of each unit that has restart
      triggers.
    - `reloads`: the applied reload hash of each unit that has reload triggers.
    - `state`: other changed state by `<kind>:<name>`, such as a unit or a
      route. A subclass adds its own kinds.
    """

    version: int
    records: dict[str, FileRecord]
    triggers: dict[str, str]
    reloads: dict[str, str]
    state: dict[str, dict[str, Any]]


def digest(text: str) -> str:
    """Return the SHA-256 digest of `text` in hexadecimal digits."""
    return hashlib.sha256(text.encode()).hexdigest()


def file_key(name: str) -> str:
    """Return the record key of the entry `name` below `/etc`."""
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
    """Write `value` as JSON to the host path `name`, with mode 0600."""
    files.write(name, json.dumps(value, indent=2, sort_keys=True) + "\n", 0o600)
