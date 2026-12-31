"""Read the state of files, and name the pending markers of units.

`FileState` is the state of a path: its content, mode, UID and GID. A symlink
has a fixed mode that no regular file has. `Content` is the kind and the value:
the bytes of a file, or the target of a link.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, cast

from host_engine import AdapterContext, BaseAdapter, Conflict, Files, Native
from host_engine.resources.receipts import (
    VERSION,
    FileRecord,
    Intent,
    Owner,
    Receipt,
    digest,
    load_json,
    load_receipt,
    save_json,
)
from host_engine.resources.schema import Resources


def restart_action(unit: str) -> str:
    """The pending action that restarts `unit` after its file changed."""
    return f"restart-{unit}"


def upgrade_action(unit: str) -> str:
    """Return the pending action that restarts `unit` after an upgrade of its
    package.

    Before the upgrade, write the installed package and its version to the
    marker of this action. `Units.package_version` returns that text.
    """
    return f"upgrade-{unit}"


def reload_action(unit: str) -> str:
    """The pending action that reloads `unit` after its file changed."""
    return f"reload-{unit}"


def invocation_action(unit: str) -> str:
    """The pending action of a restart that systemd may not have accepted yet.

    The marker holds the InvocationID of `unit` before the restart. Each start
    changes that ID, so a unit that still has it lost its restart.
    """
    return f"invocation-{unit}"


type Content = tuple[Literal["file"], bytes] | tuple[Literal["link"], str]

type FileState = tuple[Content, int, int, int]

# S_IFLNK and the permissions: no regular file has this mode.
LINK_MODE = stat.S_IFLNK | 0o777

STORE = "/nix/store"


def content_digest(content: Content) -> str:
    """The record digest: of the bytes of a file, or of the target of a link."""
    if content[0] == "file":
        return hashlib.sha256(content[1]).hexdigest()

    return hashlib.sha256(content[1].encode()).hexdigest()


class Store[R: Resources](BaseAdapter[R]):
    """The records and markers of one owner.

    A subclass names its owner and its receipt. The prefixes keep the markers
    and the record keys of two receipts apart.
    """

    owner: Owner
    receipt_name: str
    marker_prefix = ""
    forget_prefix = ""

    def __init__(
        self,
        desired: Mapping[str, Any],
        files: Files | None = None,
        native: Native | None = None,
        context: AdapterContext | None = None,
    ):
        # Before the adapter reads or writes any state.
        if not hasattr(self, "owner"):
            raise Conflict(f"{type(self).__name__} sets no owner")

        root = files.root if files else Path("/")
        super().__init__(
            desired=cast(R, desired),
            root=root,
            native=native,
            files=files,
            context=context,
        )
        self._receipt: Receipt | None = None
        # The bytes of each source store file, read once.
        self.sources: dict[str, bytes] = {}

    @property
    def receipt_path(self) -> str:
        """The host path of the receipt."""
        return f"{self.owner.state}/receipts/{self.receipt_name}.json"

    @property
    def intent_path(self) -> str:
        """The host path of the intent, which exists only during a change."""
        return f"{self.owner.state}/receipts/{self.receipt_name}.intent"

    def marker(self, action: str) -> str:
        """Return the host path of the pending marker of `action`."""
        return f"{self.owner.state}/{self.marker_prefix}{action}.pending"

    def original_name(self, path: str) -> str:
        """Return the host path of the saved original of `path`."""
        return f"{self.owner.state}/adopted/{digest(path)}.json"

    def mark(self, action: str | None) -> None:
        """Record that `action` started, unless its marker exists. None does
        nothing.
        """
        if action and not self.pending(action):
            self.files.write(self.marker(action), "")

    def pending(self, action: str) -> bool:
        """Return whether the pending marker of `action` exists."""
        self.files.read(self.marker(action))

        return self.files.path(self.marker(action)).exists()

    def clear(self, action: str) -> None:
        """Remove the pending marker of `action`, if it exists."""
        self.remove(self.marker(action))

    def remove(self, name: str) -> bool:
        """Remove the file or symlink `name`. Return whether it existed.

        Raise `Conflict` if it is anything else, or as `Files.path` does.
        """
        path = self.files.path(name, symlink_leaf=True)
        if not os.path.lexists(path):
            return False

        if not path.is_symlink() and not path.is_file():
            raise Conflict(f"managed path is not a regular file: {name}")

        path.unlink()
        self.files.sync_dir(path.parent)

        return True

    def group_id(self, group: str) -> int | None:
        """Return the GID of `group` in `/etc/group` below the root, or None."""
        for line in self.files.read("/etc/group").splitlines():
            fields = line.split(":")
            if len(fields) >= 3 and fields[0] == group and fields[2].isdigit():
                return int(fields[2])

        return None

    def load_receipt(self) -> Receipt | None:
        """Read the receipt again, or return None without one.

        Raise `Conflict` if the receipt is not valid. The owner never repairs
        it.
        """
        return load_receipt(self.files, self.receipt_path)

    @property
    def receipt(self) -> Receipt:
        """The receipt, read once. Without one on the host, it is empty.

        Call `save_receipt` after a change of it.
        """
        if self._receipt is None:
            self._receipt = self.load_receipt() or {
                "version": VERSION,
                "records": {},
                "triggers": {},
                "reloads": {},
                "state": {},
            }

        return self._receipt

    @property
    def records(self) -> dict[str, FileRecord]:
        """The recorded files by record key."""
        return self.receipt["records"]

    def save_receipt(self) -> None:
        """Write the receipt to the host."""
        save_json(self.files, self.receipt_path, self.receipt)

    def intent(self) -> Intent | None:
        """Return the intent of an interrupted run, or None. Raise `Conflict`
        if it is not valid JSON.
        """
        return cast("Intent | None", load_json(self.files, self.intent_path, "intent"))

    def state(self, name: str) -> FileState | None:
        """Return the state of the path `name`, or None if nothing is there.

        It never follows a symlink at `name`. Raise `Conflict` for anything
        other than a regular file or a symlink.
        """
        path = self.files.path(name, symlink_leaf=True)
        if not os.path.lexists(path):
            return None

        info = path.lstat()
        content: Content
        if stat.S_ISLNK(info.st_mode):
            content = ("link", os.readlink(path))
            mode = LINK_MODE
        elif stat.S_ISREG(info.st_mode):
            content = ("file", path.read_bytes())
            mode = stat.S_IMODE(info.st_mode)
        else:
            raise Conflict(f"{name} is not a regular file or symlink")

        return content, mode, info.st_uid, info.st_gid

    @property
    def state_records(self) -> dict[str, dict[str, Any]]:
        """The recorded state other than files, by `<kind>:<name>`."""
        return self.receipt["state"]

    def record_state(self, key: str, value: dict[str, Any]) -> None:
        """Record `value` under `key` and save the receipt.

        `value` needs the keys `kind` and `name`. Record the state before the
        change that it describes.
        """
        if self.state_records.get(key) != value:
            self.state_records[key] = dict(value)
            self.save_receipt()

    def drop_state(self, key: str) -> None:
        """Drop the state record `key` and save the receipt."""
        del self.state_records[key]
        self.save_receipt()

    def state_withdrawn(self, kind: str, declared: set[str], purge: bool) -> list[str]:
        """Return the keys of the `kind` records whose name is not in
        `declared`, or all on `purge`.
        """
        return [
            key
            for key, record in self.state_records.items()
            if record["kind"] == kind and (purge or record["name"] not in declared)
        ]

    def systemctl_ok(self, *args: str) -> bool:
        """Return whether `systemctl` with these arguments succeeds."""
        return self.run("systemctl", *args, check=False).returncode == 0

    def package_missing(self, package: str) -> bool:
        """Return whether pacman has neither `package` nor another package that
        provides it.
        """
        result = self.run("pacman", "-T", "--", package, check=False)

        return result.returncode == 127 and result.stdout.strip() == package

    def package_version(self, name: str, unit: str) -> str:
        """Return the installed package that supplies `unit` and its version,
        or an empty string.

        `name` can be a virtual package. Then the package that owns the unit
        file counts. Raise `Conflict` if no package owns it.
        """
        result = self.run("pacman", "-Q", name, check=False)
        if result.returncode == 0:
            return result.stdout.strip()

        if self.package_missing(name):
            return ""

        # `-T` also accepts a virtual package. Ask pacman who owns its unit.
        path = f"/usr/lib/systemd/system/{unit}"
        owner = self.run("pacman", "-Qqo", path, check=False)
        if owner.returncode != 0 and "@" in unit:
            template = unit.partition("@")[0] + "@" + Path(unit).suffix
            path = f"/usr/lib/systemd/system/{template}"
            owner = self.run("pacman", "-Qqo", path, check=False)

        if owner.returncode != 0:
            raise Conflict(
                f"cannot find the installed provider of {name} for {unit}: {owner.stderr.strip()}"
            )

        return self.run("pacman", "-Q", owner.stdout.strip()).stdout.strip()
