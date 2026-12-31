"""Converge and withdraw the files below `/etc`."""

from __future__ import annotations

import base64
import datetime
import os
import stat
from pathlib import Path
from typing import cast

from host_engine import Change, Conflict, Files
from host_engine.resources.receipts import (
    FileRecord,
    Original,
    file_key,
    load_json,
    save_json,
)
from host_engine.resources.schema import EtcEntry, Resources
from host_engine.resources.store import (
    LINK_MODE,
    STORE,
    Content,
    FileState,
    Store,
    content_digest,
    reload_action,
    restart_action,
)


def original_content(original: Original) -> Content:
    """The content that an adoption saved.

    Raise `Conflict` unless it holds exactly one of text, base64 and target.
    """
    if sum(key in original for key in ("text", "base64", "target")) != 1:
        raise Conflict(f"the saved original of {original['path']} is invalid")

    if "target" in original:
        return ("link", original["target"])

    if "base64" in original:
        return ("file", base64.b64decode(original["base64"]))

    return ("file", original.get("text", "").encode())


def named_units(text: str | None, key: str) -> set[str]:
    """Return the units that the lines `<key>=` of the unit file `text` name.

    `key` is a setting such as `OnFailure`. An empty line does not reset the
    set, as it does in systemd.
    """
    return {
        name
        for line in (text or "").splitlines()
        if line.startswith(f"{key}=")
        for name in line.removeprefix(f"{key}=").split()
    }


def content_text(content: Content) -> str:
    """The text of a file, and nothing for a link."""
    kind, value = content

    return cast(bytes, value).decode(errors="replace") if kind == "file" else ""


class Etc[R: Resources](Store[R]):
    """The files of one receipt. A file belongs to the owner only if the
    receipt holds it.
    """

    @property
    def unmanaged_hint(self) -> str:
        """What a message tells the operator to do about an unmanaged file. A
        subclass can override it.
        """
        return f"set adopt = true to replace it ({self.owner.name} saves the original)"

    def entry_files(self, entry: EtcEntry) -> Files:
        """Return the `Files` that write `entry`: the user of the adapter and
        the group of the entry.

        Raise `Conflict` if the group is not in `/etc/group`.
        """
        gid = self.group_id(entry["group"])
        if gid is None:
            raise Conflict(f"group {entry['group']} of {entry['path']} does not exist")

        return Files(self.files.root, (self.files.identity[0], gid))

    def desired_content(self, entry: EtcEntry) -> Content:
        """Return the content that `entry` declares: a text, the bytes of a
        source, or a link target.

        Raise `Conflict` if the source is not a readable file.
        """
        if entry["target"] is not None:
            return ("link", entry["target"])

        if entry["source"] is not None:
            source = entry["source"]
            if source not in self.sources:
                try:
                    info = os.stat(source)
                    if not stat.S_ISREG(info.st_mode):
                        raise OSError

                    self.sources[source] = Path(source).read_bytes()
                except OSError:
                    raise Conflict(
                        f"the source of {entry['path']} is not a readable file: {source}"
                    ) from None

            return ("file", self.sources[source])

        return ("file", (entry["text"] or "").encode())

    @staticmethod
    def entry_mode(entry: EtcEntry) -> int:
        """Return the declared mode of `entry`, or the fixed mode of a link."""
        return LINK_MODE if entry["target"] is not None else int(entry["mode"], 8)

    def matches(self, entry: EtcEntry, files: Files) -> bool:
        """Return whether the path of `entry` holds its content, mode, user and
        group.
        """
        current = self.state(entry["path"])

        return current == (
            self.desired_content(entry),
            self.entry_mode(entry),
            *files.identity,
        )

    def same_content(self, entry: EtcEntry) -> bool:
        """Return whether the path of `entry` holds its content, with any mode
        and owner.
        """
        current = self.state(entry["path"])

        return current is not None and current[0] == self.desired_content(entry)

    def rewritten(self, entry: EtcEntry) -> bool:
        """Return whether convergence changes a file that the owner wrote
        before.
        """
        return file_key(entry["name"]) in self.records and not self.matches(
            entry, self.entry_files(entry)
        )

    def write_content(self, entry: EtcEntry, files: Files) -> bool:
        """Write the content of `entry` through `files`. Return whether the
        file changed.

        It writes no record. Use `write_entry` for a managed change.
        """
        kind, value = self.desired_content(entry)
        if kind == "link":
            return files.write_link(entry["path"], cast(str, value))

        return files.write_bytes(
            entry["path"], cast(bytes, value), self.entry_mode(entry)
        )

    def check_target(self, entry: EtcEntry) -> None:
        """Raise `Conflict` if `entry` is a link that resolves into the Nix
        store.
        """
        if entry["target"] is None:
            return

        resolved = Path(os.path.realpath(self.files.root / entry["target"].lstrip("/")))
        stores = (Path(STORE), self.files.root / STORE.lstrip("/"))
        if any(resolved == store or resolved.is_relative_to(store) for store in stores):
            raise Conflict(
                f"{entry['path']} links to {entry['target']}, which resolves into "
                "the Nix store; link to a native path"
            )

    @staticmethod
    def recorded(record: FileRecord, current: FileState) -> bool:
        """Return whether `current` is the state that `record` describes."""
        content, mode, uid, gid = current

        return (content_digest(content), mode, uid, gid) == (
            record["sha256"],
            int(record["mode"], 8),
            record["uid"],
            record["gid"],
        )

    def desired_entries(self) -> dict[str, EtcEntry]:
        """Return the declared entries by their record key."""
        return {file_key(entry["name"]): entry for entry in self.desired["etc"]}

    def withdrawn(self, purge: bool = False) -> list[FileRecord]:
        """Return the records that the manifest no longer declares, or all of
        them on `purge`.

        A whole unit comes before the other files, and before the unit that its
        `OnFailure=` names. If the run stops in between, no enabled unit lacks
        a file or a fallback at the next boot.
        """
        desired = {} if purge else self.desired_entries()
        records = [record for key, record in self.records.items() if key not in desired]

        fallbacks: set[str] = set()
        for record in records:
            if record["unit"] is not None and not record["dropin"]:
                current = self.state(record["path"])
                if current is not None:
                    fallbacks |= named_units(content_text(current[0]), "OnFailure")

        return sorted(
            records,
            key=lambda record: (
                record["unit"] is None or record["dropin"],
                record["unit"] in fallbacks,
            ),
        )

    def package_owner(self, name: str) -> tuple[str, str] | None:
        """Return the pacman package that owns the path `name` and its version,
        or None.
        """
        owner = self.run("pacman", "-Qqo", name, check=False)
        if owner.returncode != 0:
            return None

        package = owner.stdout.strip()
        query = self.run("pacman", "-Q", package, check=False).stdout.split()

        return package, query[1] if len(query) > 1 else ""

    def check_withdrawn(self, record: FileRecord) -> None:
        """Raise `Conflict` if a withdrawn file changed since the owner wrote
        it.

        The message names the command that drops the record.
        """
        key = file_key(record["name"])
        current = self.state(record["path"])
        if (
            current is not None
            and not self.recorded(record, current)
            and not self.interrupted_write(key, current)
        ):
            raise Conflict(
                f"{record['path']} changed since {self.owner.name} wrote it; "
                f"restore or delete it, or run `{self.owner.forget} "
                f"{self.forget_prefix}{key}` to leave it unmanaged"
            )

    def interrupted_write(self, key: str, current: FileState) -> bool:
        """Return whether an earlier run wrote `current` and stopped before its
        record.
        """
        intent = self.intent()

        return (
            intent is not None
            and intent["key"] == key
            and "record" in intent
            and self.recorded(intent["record"], current)
        )

    def check_declared(self, entry: EtcEntry, converging: bool) -> None:
        """Raise `Conflict` if the path of `entry` holds a file that must not
        be replaced.

        A file without a record can be replaced in these cases:

        - It already has the declared content.
        - The entry sets `adopt`, or `replaces` holds its digest.
        - An interrupted run wrote it.

        During convergence, a package can also have brought the file after the
        preflight.
        """
        self.check_target(entry)
        if file_key(entry["name"]) in self.records:
            return

        current = self.state(entry["path"])
        if (
            current is None
            or current[0] == self.desired_content(entry)
            or entry["adopt"]
            or content_digest(current[0]) in entry["replaces"]
            or self.interrupted_write(file_key(entry["name"]), current)
        ):
            return

        if not converging:
            raise Conflict(
                f"{entry['path']} exists, differs from the declaration and "
                f"{self.owner.name} does not manage it; {self.unmanaged_hint}"
            )

        # Preflight passed, so the file appeared or changed since then. A
        # package can bring it, unless the entry names what it may replace.
        if entry["replaces"] or self.package_owner(entry["path"]) is None:
            raise Conflict(
                f"{entry['path']} changed after preflight; deployment stopped"
            )

    def check_host(self) -> None:
        """Raise `Conflict` on a host that the owner must not change. A
        subclass overrides this.
        """

    def before_change(self, path: str) -> None:
        """Mark the work that a change of `path` needs, before the change. A
        subclass overrides this.
        """

    def check_etc(self, converging: bool, purge: bool = False) -> None:
        """Check each withdrawn and each declared file before a change.

        `converging` accepts a file that a package brought after the preflight.
        `purge` checks all records and no declaration. Raise `Conflict` as
        `check_host`, `check_withdrawn` and `check_declared` do.
        """
        self.check_host()
        intent = self.intent()
        busy = intent["key"] if intent and intent["op"] == "withdraw" else None
        for record in self.withdrawn(purge):
            if file_key(record["name"]) != busy:
                self.check_withdrawn(record)

        if not purge:
            for entry in self.desired["etc"]:
                self.check_declared(entry, converging)

    def clear_intent(self) -> None:
        """Remove the intent after its change and its record are complete."""
        self.remove(self.intent_path)

    def recover_intent(self) -> None:
        """Complete the record of a change that an earlier run interrupted.

        Call it before the first change of a run. Otherwise the next intent
        replaces the old one.
        """
        intent = self.intent()
        if intent is None:
            return

        key = intent["key"]
        if intent["op"] == "write" and "record" in intent:
            record = intent["record"]
            current = self.state(record["path"])
            if current is not None and content_digest(current[0]) == record["sha256"]:
                self.records[key] = record
                self.save_receipt()
        elif (record := self.records.get(key)) is not None:
            current = self.state(record["path"])
            original = self.saved_original(record)
            if current is None or (
                original and current[0] == original_content(original)
            ):
                self.drop(key)
        else:
            # The record went away, but the run stopped before its original did.
            self.remove(self.original_name(f"/etc/{key.removeprefix(file_key(''))}"))

        self.clear_intent()

    def saved_original(self, record: FileRecord) -> Original | None:
        """Return the file that an adoption saved, or None if the owner created
        the file.

        It can hold secrets. Never print it.
        """
        if record["original"] is None:
            return None

        return cast(
            "Original | None", load_json(self.files, record["original"], "original")
        )

    def save_original(self, name: str, current: FileState) -> str:
        """Save the state `current` of the path `name`. Return the host path of
        the saved file.

        The saved file has mode 0600, because it can hold secrets.
        """
        content, mode, uid, gid = current
        owner = self.package_owner(name)
        original: Original = {
            "path": name,
            "mode": f"{mode:04o}",
            "uid": uid,
            "gid": gid,
            "package": owner[0] if owner else None,
            "version": owner[1] if owner else None,
            "date": datetime.date.today().isoformat(),
        }
        kind, value = content
        if kind == "link":
            original["target"] = cast(str, value)
        else:
            try:
                original["text"] = cast(bytes, value).decode()
            except UnicodeDecodeError:
                original["base64"] = base64.b64encode(cast(bytes, value)).decode()

        saved = self.original_name(name)
        save_json(self.files, saved, original)

        return saved

    def drop(self, key: str) -> None:
        """Drop the record `key` and its saved original. The managed file stays
        as it is.
        """
        record = self.records.pop(key)
        # The receipt first: a record without its original cannot be withdrawn.
        self.save_receipt()
        if record["original"] is not None:
            self.remove(record["original"])

    def owner_created(self, entry: EtcEntry, current: FileState) -> bool:
        """Return whether an unrecorded file belongs to the owner, so that a
        withdrawal removes it.

        It does if its name contains the marker of the owner. A subclass can
        add cases.
        """
        return self.owner.marker in Path(entry["path"]).name

    def write_entry(self, entry: EtcEntry) -> None:
        """Write one declared file, with its intent, its record and its saved
        original.

        It marks the reloads and restarts that the change needs. Call
        `reload_systemd` and `restart_units` later in the same run. A drifted
        file is replaced, and a result line says so.

        Call `check_etc` before, because this method does not check whether the
        file can be replaced.
        """
        key = file_key(entry["name"])
        record = self.records.get(key)
        files = self.entry_files(entry)
        if record is not None and self.matches(entry, files):
            return

        current = self.state(entry["path"])
        drifted = (
            record is not None
            and current is not None
            and not self.recorded(record, current)
        )
        if record is not None:
            original = record["original"]
        elif current is None or self.owner_created(entry, current):
            original = None
        else:
            original = self.save_original(entry["path"], current)

        new: FileRecord = {
            "kind": "file",
            "name": entry["name"],
            "path": entry["path"],
            "sha256": content_digest(self.desired_content(entry)),
            "mode": f"{self.entry_mode(entry):04o}",
            "uid": files.identity[0],
            "gid": files.identity[1],
            "unit": entry["unit"],
            "dropin": entry["dropin"],
            "original": original,
        }
        save_json(
            self.files, self.intent_path, {"op": "write", "key": key, "record": new}
        )
        self.before_change(entry["path"])
        if not self.matches(entry, files):
            # Before the write, so an interrupted run still reloads and restarts.
            self.mark_unit_work(entry, new=record is None)
            self.mark_readers(entry)
            self.write_content(entry, files)
            self.updates += 1
            kind, words = ("-", "overwrote drifted") if drifted else ("+", "updated")
            self.result(kind, words, f" {entry['path']}")

        self.records[key] = new
        self.save_receipt()
        self.clear_intent()

    def mark_unit_work(self, entry: EtcEntry, *, new: bool) -> None:
        """Mark the reload or restart that a changed unit file or drop-in
        needs.

        `new` tells that the file has no record yet. A new unit starts with its
        file. A changed one restarts, or reloads if it has reload triggers and
        must not restart.
        """
        unit = entry["unit"]
        if unit is None:
            return

        self.mark("units")
        if new or entry["dropin"]:
            return

        if entry["restartIfChanged"]:
            self.mark(restart_action(unit))
        elif self.reloadable(unit):
            self.mark(reload_action(unit))

    def mark_readers(self, entry: EtcEntry) -> None:
        """Mark each unit whose triggers cover `entry`, if the content of the
        entry changes.
        """
        if self.same_content(entry):
            return

        for unit in self.desired["units"]:
            if entry["name"] in unit["restartFiles"]:
                self.mark(restart_action(unit["name"]))
            elif entry["name"] in unit["reloadFiles"]:
                self.mark(reload_action(unit["name"]))

    def stale(self, names: list[str]) -> bool:
        """Return whether convergence changes the content of one of the entries
        `names`.
        """
        return any(
            entry["name"] in names and not self.same_content(entry)
            for entry in self.desired["etc"]
        )

    def reloadable(self, name: str) -> bool:
        """Return whether the declared unit `name` has reload triggers."""
        return any(
            unit["name"] == name and unit["reloads"] is not None
            for unit in self.desired["units"]
        )

    def withdraw(self, record: FileRecord) -> None:
        """Restore the saved original of a withdrawn file, or remove the file.

        A whole unit is stopped and disabled first. Call `check_withdrawn`
        before, because this method does not check for a changed file.
        """
        key = file_key(record["name"])
        save_json(self.files, self.intent_path, {"op": "withdraw", "key": key})
        self.before_change(record["path"])
        unit = record["unit"]
        if (
            unit is not None
            and not record["dropin"]
            and (
                self.systemctl_ok("is-enabled", "--quiet", unit)
                or self.systemctl_ok("is-active", "--quiet", unit)
            )
        ):
            # An authored unit stops before its file goes away; a drop-in only reloads.
            self.systemd.disable(unit, now=True)
            self.actions += 1

        if unit is not None and not record["dropin"]:
            # An interrupted socket restart must not start the unit again.
            self.clear(restart_action(unit))

        if self.state(record["path"]) is not None:
            if unit is not None:
                # Before the removal, so an interrupted run still reloads systemd.
                self.mark("units")

            if record["original"] is None:
                self.remove(record["path"])
                self.result("+", "removed", f" {record['path']}")
            else:
                self.restore(record)

            self.updates += 1

        self.drop(key)
        self.clear_intent()

    def restore(self, record: FileRecord) -> None:
        """Put the saved original of `record` back, with its mode and owner.

        It warns if the package that owns the file is newer than the saved
        original. Raise `Conflict` if the original is missing or invalid.
        """
        original = self.saved_original(record)
        if original is None:
            raise Conflict(f"the saved original of {record['path']} is missing")

        files = Files(self.files.root, (self.files.identity[0], original["gid"]))
        kind, value = original_content(original)
        if kind == "link":
            files.write_link(original["path"], cast(str, value))
        else:
            files.write_bytes(
                original["path"], cast(bytes, value), int(original["mode"], 8)
            )

        if original["uid"] != self.files.identity[0]:
            os.chown(
                files.path(original["path"], symlink_leaf=True),
                original["uid"],
                original["gid"],
                follow_symlinks=False,
            )

        self.result("+", "restored", f" {record['path']}")
        if original["package"]:
            owner = self.package_owner(record["path"])
            if owner and owner[1] != original["version"]:
                self.result(
                    "-",
                    "warning:",
                    f" the restored {record['path']} predates "
                    f"{owner[0]} {owner[1]}; merge the package changes by hand",
                )

    def plan_etc(self) -> list[Change]:
        """Return the changes of the files. A line never holds the content of a
        file.
        """
        changes: list[Change] = []
        for record in self.withdrawn():
            if self.state(record["path"]) is None:
                continue

            original = self.saved_original(record)
            stops = record["unit"] is not None and not record["dropin"]
            removal = (
                "withdrawn, stop, disable and remove" if stops else "withdrawn, remove"
            )
            note = f"restore original from {original['date']}" if original else removal
            changes.append(Change("~", f"{record['path']} ({note})"))

        for entry in self.desired["etc"]:
            changes.append(self.plan_entry(entry))

        return changes

    def plan_entry(self, entry: EtcEntry) -> Change:
        """Return the change of one declared file."""
        path = entry["path"]
        record = self.records.get(file_key(entry["name"]))
        current = self.state(path)
        try:
            files = self.entry_files(entry)
        except Conflict:
            return Change("~", f"{path} (group {entry['group']} does not exist yet)")

        if current is None:
            return Change("+", path)

        if record is None:
            note = (
                f"adopt as {self.owner.name}'s"
                if self.owner_created(entry, current)
                else "adopt, save original"
            )
        elif self.matches(entry, files):
            return Change("=", path)
        elif not self.recorded(record, current):
            note = "drifted, overwrite"
        else:
            note = "content differs"

        return Change("~", f"{path} ({note})")
