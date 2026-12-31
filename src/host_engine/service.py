"""The base class of an adapter that manages one service, its account and its
unit file.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .base import BaseAdapter
from .context import AdapterContext
from .exceptions import Conflict
from .files import Files
from .native import Native


class BaseServiceAdapter[M: Mapping[str, Any] = dict[str, Any]](BaseAdapter[M]):
    """A `BaseAdapter` with the checks and changes that one service needs."""

    def __init__(
        self,
        desired: M,
        root: Path | str = Path("/"),
        native: Native | None = None,
        files: Files | None = None,
        context: AdapterContext | None = None,
    ):
        super().__init__(
            desired=desired, root=root, native=native, files=files, context=context
        )

    def validate_file(self, key: str, mode_mask: int = 0o022) -> Path:
        """Return the path that the manifest declares under `key`, after a
        check of its file.

        Raise `Conflict` as `path_str` does. Also raise it unless the file is
        regular, has one link and has none of the `mode_mask` permission bits.
        On the host itself, root must own the file.
        """
        path = self.path(key)
        if path.is_symlink() or not path.is_file():
            raise Conflict(f"path {key} must be a regular file")

        info = path.stat()
        if info.st_nlink != 1 or (info.st_uid != 0 and self.root == Path("/")):
            raise Conflict(f"path {key} has unsafe ownership")

        if stat.S_IMODE(info.st_mode) & mode_mask:
            raise Conflict(f"path {key} has unsafe permissions")

        return path

    def write_unit(
        self,
        path: Path,
        unit: object,
        receipt: Path,
        pending: Path,
        mode: int = 0o644,
    ) -> bool:
        """Install the text `unit` at `path` with `mode`. Return whether it
        changed.

        The paths are real paths, not host paths below `root`. `receipt` is a
        file that exists if the adapter adopted the unit before. `pending` is
        created before the write, and its directory must exist.

        Raise `Conflict` in these cases:

        - `unit` is not text.
        - `path` exists and is not a regular file with one link.
        - `path` holds another text and `receipt` does not exist.
        """
        if not isinstance(unit, str):
            raise Conflict(f"unit content for {path} is not text")

        if path.exists() and (
            path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1
        ):
            raise Conflict(f"unit {path.name} has conflicting type")

        if path.exists() and not receipt.exists() and path.read_text() != unit:
            raise Conflict(
                f"existing unit {path.name} requires removal before adoption"
            )

        if (
            path.exists()
            and path.read_text() == unit
            and stat.S_IMODE(path.stat().st_mode) == mode
        ):
            return False

        pending.touch()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.pending")
        temporary.write_text(unit)
        temporary.chmod(mode)
        os.replace(temporary, path)

        return True

    def ensure_metadata(self, path: Path, user: str, group: str, mode: int) -> None:
        """Give the real path `path` the owner `user:group` and `mode`.

        The owner is checked and set only if `root` is `/`.

        Raise `OSError` if `path` cannot be read. Raise `Conflict` if the
        `stat`, `chown` or `chmod` command fails.
        """
        info = path.stat()
        desired = f"{user}:{group}"
        if self.root == Path("/"):
            current = self.native.run("stat", "-c", "%U:%G", str(path)).stdout.strip()
            if current != desired:
                self.native.run("chown", desired, str(path))

        if stat.S_IMODE(info.st_mode) != mode:
            self.native.run("chmod", f"{mode:04o}", str(path))

    def ensure_system_account(
        self,
        username: str,
        group: str | None = None,
        home: str | None = None,
        shell: str = "/usr/bin/nologin",
        create: bool = True,
    ) -> None:
        """Check the system account `username`, or create it with its group.

        The default of `group` is the user name. The default of `home` is
        `/var/lib/<username>`, and the directory is not created. Without
        `create`, a missing account is no error.

        Raise `Conflict` if an existing account has another primary group, home
        or shell. Also raise it if a command fails.
        """
        group_name = group or username
        home_dir = home or f"/var/lib/{username}"

        group_res = self.native.run("getent", "group", group_name, check=False)
        user_res = self.native.run("getent", "passwd", username, check=False)

        if user_res.returncode == 0:
            if group_res.returncode != 0:
                raise Conflict(f"existing account {username} has no dedicated group")

            fields = user_res.stdout.strip().split(":")
            if len(fields) != 7 or fields[5:] != [home_dir, shell]:
                raise Conflict(f"existing account {username} has conflicting identity")

            primary = self.native.run("id", "-gn", username).stdout.strip()
            if primary != group_name:
                raise Conflict(
                    f"existing account {username} has conflicting primary group"
                )

            return

        if not create:
            return

        if group_res.returncode != 0:
            self.native.run("groupadd", "--system", group_name)

        self.native.run(
            "useradd",
            "--system",
            "--gid",
            group_name,
            "--home-dir",
            home_dir,
            "--shell",
            shell,
            username,
        )
