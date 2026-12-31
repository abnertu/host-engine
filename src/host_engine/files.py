"""Read and replace files below a root, and parse the configuration files of a
host.

`SYSTEMD_BASES` holds the directories where systemd reads configuration, lowest
priority first. Append `/systemd/<name>` to each for one source.
"""

from __future__ import annotations

import errno
import os
import re
import secrets
import shlex
import stat
import tempfile
from pathlib import Path

from .exceptions import Conflict

KEY = r"[A-Z][A-Z0-9_]*"
ASSIGNMENT = re.compile(rf"\s*({KEY})\s*=\s*(.*?)\s*")
SHELL_EXPANSION = ("$", "`", "\\")


def assignments(text: str, *, source: str) -> dict[str, str]:
    """Parse an environment-style file. It evaluates no shell syntax.

    Each line is blank, a comment, or one `KEY=value` with at most one word. A
    key has uppercase letters, digits and underscores.

    Raise `Conflict` for any other line, a duplicate key, or a value with `$`,
    a backquote or a backslash. The message names `source`, the line and the
    key. It never holds the value, which can be a secret.
    """
    result: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue

        location = f"{source}:{number}"
        match = ASSIGNMENT.fullmatch(line)
        if not match:
            raise Conflict(f"unsupported shared configuration syntax at {location}")

        key, raw = match.groups()
        try:
            words = shlex.split(raw, comments=True)
        except ValueError:
            raise Conflict(f"invalid quoting of {key} at {location}") from None

        if len(words) > 1 or key in result or any(c in raw for c in SHELL_EXPANSION):
            raise Conflict(f"ambiguous assignment of {key} at {location}")

        result[key] = words[0] if words else ""

    return result


def replace_keys(text: str, desired: dict[str, str], *, source: str) -> str:
    """Return the environment-style `text` with the `desired` keys set.

    An existing assignment is replaced in its place, together with a comment on
    its line. A missing key goes to the end. Other lines stay as they are.

    Raise `Conflict` as `assignments` does, also for a line of another owner.
    """
    assignments(text, source=source)  # Validate unowned lines too.
    remaining = dict(desired)
    lines: list[str] = []
    for line in text.splitlines(keepends=True):
        match = re.match(rf"\s*({KEY})\s*=", line)
        if match and match[1] in desired:
            key = match[1]
            lines.append(f"{key}={shlex.quote(remaining.pop(key))}\n")
        else:
            lines.append(line)

    result = "".join(lines)
    if remaining:
        if result and not result.endswith("\n"):
            result += "\n"

        result += "".join(
            f"{key}={shlex.quote(value)}\n" for key, value in remaining.items()
        )

    return result


def locale_gen(text: str, locales: list[str], *, block: str, source: str) -> str:
    """Return the `locale.gen` text with `locales` in a managed block.

    `# BEGIN <block>` and `# END <block>` delimit the block, which goes to the
    end. Each locale gets the character set UTF-8. A locale that is enabled
    outside the block is not added again. The lines outside the block stay as
    they are.

    Raise `Conflict` for a duplicate, unmatched or unterminated block. Also
    raise it for an entry outside the block that is not `<locale> <charset>`.
    """
    begin, end = f"# BEGIN {block}", f"# END {block}"
    outside: list[str] = []
    inside, seen = False, False
    for line in text.splitlines(keepends=True):
        if line.strip() == begin:
            if inside or seen:
                raise Conflict(f"duplicate managed block {block} in {source}")

            inside, seen = True, True
        elif line.strip() == end:
            if not inside:
                raise Conflict(f"unmatched end of managed block {block} in {source}")

            inside = False
        elif not inside:
            entry = line.split("#", 1)[0].strip()
            if entry and not re.fullmatch(r"[A-Za-z0-9_.@-]+\s+[A-Za-z0-9-]+", entry):
                raise Conflict(
                    f"unsupported locale generator syntax in {source}: {entry}"
                )

            outside.append(line)

    if inside:
        raise Conflict(f"unterminated managed block {block} in {source}")

    prefix = "".join(outside)
    enabled = {line.split("#", 1)[0].strip() for line in prefix.splitlines()}
    additions = [
        f"{locale} UTF-8" for locale in locales if f"{locale} UTF-8" not in enabled
    ]
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"

    return (
        prefix + begin + "\n" + "".join(line + "\n" for line in additions) + end + "\n"
    )


def ini(text: str, *, source: str) -> dict[tuple[str, str], str]:
    """Parse a systemd-style INI file into values by `(section, key)`.

    Raise `Conflict` for a duplicate key, a key outside a section, or a line
    that continues. So a systemd list that repeats its key is not supported.
    """
    section: str | None = None
    result: dict[tuple[str, str], str] = {}
    for line in text.splitlines():
        value = line.strip()
        if not value or value.startswith(("#", ";")):
            continue

        if value.startswith("[") and value.endswith("]"):
            section = value[1:-1]
        elif section and "=" in value and not value.endswith("\\"):
            key, val = value.split("=", 1)
            pair = (section, key.strip())
            if pair in result:
                raise Conflict(f"duplicate key [{section}] {pair[1]} in {source}")

            result[pair] = val.strip()
        else:
            raise Conflict(
                f"unsupported systemd configuration syntax in {source}: {value}"
            )

    return result


NO_COMPONENT = (errno.ENOENT, errno.ENOTDIR, errno.ELOOP)
"""Errors of a missing component. The last two come only from the root itself."""

# A consumer and a host know this name from before the rename to host-engine.
TEMPORARY_PREFIX = ".nix-adapter."
SYSTEMD_BASES: tuple[str, ...] = ("/usr/lib", "/usr/local/lib", "/run", "/etc")
"""Where systemd reads configuration, from vendor (lowest) to admin (highest)."""


class Files:
    """Files below `root`, replaced atomically and with a fixed owner.

    - `root`: the directory that stands for `/`. Each method takes a host path.
    - `identity`: the UID and GID of each written file. Each existing directory
      on a path must belong to this UID.
    - `pending_template`: the host path of the pending markers. It must contain
      `{action}`. The marker methods need it.

    A pending marker is a file that records a started action. A later run then
    finishes the action after a failure.

    Raise `Conflict` if `pending_template` lacks `{action}`.
    """

    def __init__(
        self,
        root: Path | str = Path("/"),
        identity: tuple[int, int] = (0, 0),
        *,
        pending_template: str | None = None,
    ):
        self.root = Path(root)
        self.identity = identity
        if pending_template is not None and "{action}" not in pending_template:
            raise Conflict(
                f"pending marker template lacks {{action}}: {pending_template}"
            )

        self.pending_template = pending_template

    def with_pending_template(self, template: str) -> Files:
        """Return a copy of these files with `template` for the pending
        markers.

        Raise `Conflict` if `template` lacks `{action}`.
        """
        return type(self)(self.root, self.identity, pending_template=template)

    def system_name(self, path: Path) -> str:
        """Return the host path of a path below `root`, for a message."""
        return "/" + str(path.relative_to(self.root))

    def path(self, name: str, symlink_leaf: bool = False) -> Path:
        """Return the checked path below `root` of the host path `name`.

        The path need not exist. `symlink_leaf` permits a symlink as the last
        component.

        Raise `Conflict` for a path that is relative or has `..`, for a symlink
        in it, or for an unsafe directory. A directory is unsafe if another
        user than the identity owns it, or if its group or others can write to
        it.
        """
        relative = Path(name)
        if not relative.is_absolute() or ".." in relative.parts:
            raise Conflict(f"invalid private system path: {name}")

        inside = str(relative).lstrip("/")
        path = self.root / inside
        leaf = str(path)
        # `leaf` ends in `inside`, so each component is a prefix of `leaf`.
        # Slicing it is much cheaper than a `Path` for each component.
        end = len(leaf) - len(inside) - 1
        for component in relative.parts[1:]:
            end += 1 + len(component)
            location = leaf[:end]
            try:
                info = os.lstat(location)
            except OSError as error:
                if error.errno not in NO_COMPONENT:
                    raise

                # Go on: a component that appears during the walk is still checked.
                continue
            except ValueError:  # No file can have this name.
                continue

            is_leaf = end == len(leaf)
            if stat.S_ISLNK(info.st_mode):
                if is_leaf and symlink_leaf:
                    continue

                raise Conflict(
                    "symlink in managed system path: "
                    f"{self.system_name(Path(location))}"
                )

            if not is_leaf:
                self._check_ancestor(location, info)

        return path

    def _check_ancestor(self, location: str, info: os.stat_result) -> None:
        """Raise `Conflict` unless the state `info` of an ancestor is safe."""
        if not stat.S_ISDIR(info.st_mode):
            raise Conflict(
                "non-directory in managed system path: "
                f"{self.system_name(Path(location))}"
            )

        if info.st_uid != self.identity[0] or info.st_mode & 0o022:
            raise Conflict(
                "unsafe ownership or permissions in system path: "
                f"{self.system_name(Path(location))} (owner {info.st_uid}, "
                f"mode {stat.S_IMODE(info.st_mode):04o})"
            )

    def read(self, name: str) -> str:
        """Return the text of `name`, or an empty string if it does not exist.

        Raise `Conflict` as `path` does, or if it is not a regular file with
        valid text.
        """
        path = self.path(name)
        if not path.exists():
            return ""

        if not path.is_file():
            raise Conflict(f"managed configuration is not a regular file: {name}")

        try:
            return path.read_text()
        except UnicodeError:
            raise Conflict(f"configuration is not valid text: {name}") from None

    def matches(self, name: str, text: str, mode: int = 0o644) -> bool:
        """Return whether `name` holds `text`, with `mode` and the identity.

        Raise `Conflict` as `read` does.
        """
        old = self.read(name)
        path = self.path(name)
        if not path.exists():
            return False

        info = path.stat()

        return (
            old == text
            and stat.S_IMODE(info.st_mode) == mode
            and (info.st_uid, info.st_gid) == self.identity
        )

    def write(self, name: str, text: str, mode: int = 0o644) -> bool:
        """Replace `name` atomically with `text`. Return whether it changed.

        A file that matches is not written. Missing directories are created.
        Raise `Conflict` as `read` does.
        """
        if self.matches(name, text, mode):
            return False

        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=TEMPORARY_PREFIX, dir=path.parent
        )
        try:
            with os.fdopen(descriptor, "w") as stream:
                os.fchmod(stream.fileno(), mode)
                os.fchown(stream.fileno(), *self.identity)
                stream.write(text)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary, path)
            self.sync_dir(path.parent)
        finally:
            Path(temporary).unlink(missing_ok=True)

        return True

    def read_bytes(self, name: str) -> bytes | None:
        """Return the bytes of the regular file `name`, or None if nothing is
        there.

        Raise `Conflict` as `path` does, or if `name` is a symlink, a directory
        or another special file.
        """
        path = self.path(name, symlink_leaf=True)
        if not os.path.lexists(path):
            return None

        if not stat.S_ISREG(path.lstat().st_mode):
            raise Conflict(f"managed path is not a regular file: {name}")

        return path.read_bytes()

    def read_link(self, name: str) -> str | None:
        """Return the target of the symlink `name`, or None if nothing is
        there.

        Raise `Conflict` as `path` does, or if `name` is not a symlink.
        """
        path = self.path(name, symlink_leaf=True)
        if not os.path.lexists(path):
            return None

        if not path.is_symlink():
            raise Conflict(f"managed path is not a symlink: {name}")

        return os.readlink(path)

    def _replaceable(self, name: str) -> Path:
        """The checked leaf of `name`, which a write may replace: a file or link."""
        path = self.path(name, symlink_leaf=True)
        if os.path.lexists(path) and stat.S_ISDIR(path.lstat().st_mode):
            raise Conflict(f"managed path is a directory: {name}")

        return path

    def write_bytes(self, name: str, data: bytes, mode: int = 0o644) -> bool:
        """Replace `name` atomically with `data`. Return whether it changed.

        A symlink at `name` is replaced, never followed. Missing directories
        are created. Raise `Conflict` as `path` does, or if `name` is a
        directory.
        """
        path = self._replaceable(name)
        if not path.is_symlink() and path.exists():
            info = path.lstat()
            if (
                stat.S_ISREG(info.st_mode)
                and stat.S_IMODE(info.st_mode) == mode
                and (info.st_uid, info.st_gid) == self.identity
                and path.read_bytes() == data
            ):
                return False

        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=TEMPORARY_PREFIX, dir=path.parent
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                os.fchmod(stream.fileno(), mode)
                os.fchown(stream.fileno(), *self.identity)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())

            os.replace(temporary, path)
            self.sync_dir(path.parent)
        finally:
            Path(temporary).unlink(missing_ok=True)

        return True

    def write_link(self, name: str, target: str) -> bool:
        """Make `name` a symlink to `target` atomically. Return whether it
        changed.

        A file or a symlink at `name` is replaced, never followed. The link
        gets the identity. Raise `Conflict` as `path` does, or if `name` is a
        directory.
        """
        path = self._replaceable(name)
        if path.is_symlink():
            info = path.lstat()
            if (
                os.readlink(path) == target
                and (info.st_uid, info.st_gid) == self.identity
            ):
                return False

        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.parent / f"{TEMPORARY_PREFIX}{secrets.token_hex(8)}"
        os.symlink(target, temporary)
        try:
            os.chown(temporary, *self.identity, follow_symlinks=False)
            os.replace(temporary, path)
            self.sync_dir(path.parent)
        finally:
            if os.path.lexists(temporary):
                temporary.unlink()

        return True

    @staticmethod
    def sync_dir(path: Path) -> None:
        """Flush the changed entries of the directory `path` to the disk.

        `path` is a real path, not a host path below `root`.
        """
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def zone_exists(self, name: str) -> bool:
        """Return whether `name` is a time zone in `/usr/share/zoneinfo`.

        Raise `Conflict` if `name` leaves that directory, also through a
        symlink.
        """
        base = self.path("/usr/share/zoneinfo")
        candidate = base / name
        resolved = candidate.resolve()
        if not resolved.is_relative_to(base):
            raise Conflict(f"zoneinfo alias {name} escapes the native database")

        return resolved.is_file()

    def metadata_matches(self, name: str, symlink: bool = False) -> bool:
        """Return whether `name` exists with the identity and mode 0644.

        With `symlink`, `name` can be a symlink and its mode does not count.
        Raise `Conflict` as `path` does.
        """
        path = self.path(name, symlink_leaf=symlink)
        if not path.exists() and not path.is_symlink():
            return False

        info = path.lstat()

        return (info.st_uid, info.st_gid) == self.identity and (
            symlink or stat.S_IMODE(info.st_mode) == 0o644
        )

    def repair_metadata(self, name: str, symlink: bool = False) -> bool:
        """Give `name` the identity and mode 0644. Return whether it changed.

        With `symlink`, `name` can be a symlink and its mode stays. Raise
        `Conflict` as `path` does, and `OSError` if `name` does not exist.
        """
        path = self.path(name, symlink_leaf=symlink)
        if not self.metadata_matches(name, symlink):
            os.chown(path, *self.identity, follow_symlinks=False)
            if not symlink:
                os.chmod(path, 0o644, follow_symlinks=False)

            self.sync_dir(path.parent)

            return True

        return False

    def marker(self, action: str) -> str:
        """Return the host path of the pending marker of `action`.

        Raise `Conflict` without a `pending_template`. The other marker methods
        raise it too, and also as `path` does.
        """
        if self.pending_template is None:
            raise Conflict(f"no pending marker template for action {action}")

        return self.pending_template.format(action=action)

    def pending(self, action: str) -> bool:
        """Return whether the pending marker of `action` exists."""
        name = self.marker(action)
        self.read(name)

        return self.path(name).exists()

    def mark(self, action: str, value: str = "pending\n") -> None:
        """Record that `action` started. The marker holds `value` and has mode
        0600.
        """
        self.write(self.marker(action), value, 0o600)

    def clear(self, action: str) -> None:
        """Remove the pending marker of `action`, if it exists. Call it after
        the action ends.
        """
        path = self.path(self.marker(action))
        if path.exists():
            path.unlink()
            self.sync_dir(path.parent)

    def dropin(self, name: str, text: str, *, file_name: str) -> str:
        """Return the path `/etc/systemd/<name>.conf.d/<file_name>` for a
        drop-in with `text`.

        It writes nothing. Each other source that systemd reads for `name` must
        agree with the declared values. A source that is a symlink to
        `/dev/null` does not count.

        Raise `Conflict` for a source that disagrees, with each value in the
        message. Also raise it for a source that `ini` rejects, or as `read`
        does.
        """
        target = f"/etc/systemd/{name}.conf.d/{file_name}"
        desired = ini(text, source=f"declared {name} configuration")
        self.read(target)  # Validate the target path before trusting others.
        for source in self.systemd_sources(name):
            if source != target and not self._masked(source):
                self._check_agreement(name, source, desired)

        return target

    def systemd_sources(self, name: str) -> list[str]:
        """Return the host paths that systemd reads for `<name>.conf`, lowest
        priority first.

        The main file comes from the base directory with the highest priority.
        The drop-ins follow in the order of their names. A drop-in hides one
        with the same name in a lower base directory.

        Raise `Conflict` as `path` does for each of these directories.
        """
        main = next(
            (
                f"{base}/systemd/{name}.conf"
                for base in reversed(SYSTEMD_BASES)
                if self.path(f"{base}/systemd/{name}.conf").exists()
            ),
            None,
        )
        dropins: dict[str, str] = {}
        for base in SYSTEMD_BASES:
            directory = self.path(f"{base}/systemd/{name}.conf.d")
            if directory.exists():
                for path in directory.glob("*.conf"):
                    dropins[path.name] = self.system_name(path)

        return ([main] if main else []) + [dropins[key] for key in sorted(dropins)]

    def _masked(self, source: str) -> bool:
        path = self.path(source, symlink_leaf=True)
        return path.is_symlink() and os.readlink(path) == "/dev/null"

    def _check_agreement(
        self, name: str, source: str, desired: dict[tuple[str, str], str]
    ) -> None:
        values = ini(self.read(source), source=source)
        conflicts = [
            f"[{section}] {key}={values[(section, key)]} (expected: {value})"
            for (section, key), value in desired.items()
            if values.get((section, key), value) != value
        ]
        if conflicts:
            details = ", ".join(conflicts)
            raise Conflict(
                f"conflicting {name} configuration in {source} ({details}); "
                "review other overrides"
            )
