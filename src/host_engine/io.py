"""Read and replace one file by its real path, without a root or a manifest.

Each function that takes a path opens it from `/`, one directory at a time, and follows no
symlink. It then works relative to the open directory. So a directory that
another process replaces cannot redirect the change.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import stat
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path

from .exceptions import Conflict


@contextmanager
def directory_fd(path: Path, *, create: bool = False):
    """Open the directory `path` for the `with` block, and yield its
    descriptor.

    It opens one component at a time from `/`, and follows no symlink. Use the
    descriptor for each later operation in the directory. A process that
    replaces a parent then cannot redirect the operation.

    `create` makes each missing directory with mode 0755.

    Raise `Conflict` for a relative path, a path with `..`, or a component that
    is a symlink or no directory. Without `create`, a missing directory raises
    `FileNotFoundError`.
    """
    if not path.is_absolute() or ".." in path.parts:
        raise Conflict(f"managed path must be absolute without traversal: {path}")

    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for part in path.parts[1:]:
            if create:
                try:
                    os.mkdir(part, 0o755, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
                except OSError as error:
                    raise Conflict(
                        f"failed to create directory {part} of {path}: {error}"
                    ) from None

            try:
                child = os.open(
                    part,
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                    dir_fd=fd,
                )
            except FileNotFoundError:
                raise
            except OSError as error:
                raise Conflict(
                    f"failed to open directory {part} of {path}: {error}"
                ) from None

            os.close(fd)
            fd = child

        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular_file(
    parent: int,
    name: str,
    *,
    encoding: str | None = None,
    preserve_newlines: bool = False,
):
    """Open the file `name` in the open directory `parent`. Yield the stream
    and its status.

    `parent` is a directory descriptor. `encoding` is the text encoding, and
    None selects the one of the locale. `preserve_newlines` turns newline
    translation off.

    Raise `Conflict` unless `name` is a regular file with one link. Raise
    `OSError` if it cannot be opened, also because it is a symlink.
    """
    fd = os.open(
        name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
    )
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise Conflict(f"managed file {name} has an unexpected type or hard links")

        with os.fdopen(
            fd,
            "r",
            encoding=encoding,
            newline="" if preserve_newlines else None,
            closefd=False,
        ) as stream:
            yield stream, info
    finally:
        os.close(fd)


def read_managed(path: Path) -> str:
    """Return the text of `path`, or an empty string if it does not exist.

    Raise `Conflict` for a relative path, a path with `..`, or a directory that
    is a symlink. Also raise it for a file that is not regular or has hard
    links. Raise `OSError` if the file itself is a symlink.
    """
    try:
        with (
            directory_fd(path.parent) as parent,
            regular_file(parent, path.name) as (stream, _),
        ):
            return stream.read()
    except FileNotFoundError:
        return ""


def ensure_directory(path: Path, *, mode: int, uid: int, gid: int) -> None:
    """Create the directory `path` with its parents. Give it `mode`, `uid` and
    `gid`.

    A new parent gets mode 0755 and the owner of the process.

    Raise `Conflict` if a component is not a directory or cannot be created. A
    process that is not root also raises it for a directory of another user.
    """
    with directory_fd(path, create=True) as fd:
        info = os.fstat(fd)
        if info.st_uid not in (os.geteuid(), uid) and os.geteuid() != 0:
            raise Conflict(f"managed directory {path} has an unexpected owner")

        if (info.st_uid, info.st_gid) != (uid, gid):
            os.fchown(fd, uid, gid)

        if stat.S_IMODE(info.st_mode) != mode:
            os.fchmod(fd, mode)

        os.fsync(fd)


def remove_managed_file(
    path: Path, before_change: Callable[[], None] | None = None
) -> bool:
    """Remove the regular file `path`. Return whether it existed.

    `before_change` runs just before the removal. Raise as `read_managed` does.
    """
    try:
        with directory_fd(path.parent) as parent:
            with regular_file(parent, path.name):
                pass

            if before_change is not None:
                before_change()

            os.unlink(path.name, dir_fd=parent)
            os.fsync(parent)

            return True
    except FileNotFoundError:
        return False


def atomic_write(
    path: Path,
    content: str,
    *,
    mode: int = 0o644,
    uid: int = 0,
    gid: int = 0,
    before_change: Callable[[], None] | None = None,
    encoding: str | None = None,
    preserve_newlines: bool = False,
) -> bool:
    """Replace `path` atomically with `content`. Return whether it changed.

    A file with the same content, mode and owner is not written. Missing
    directories are created with mode 0755.

    - `mode`, `uid` and `gid` apply to the new file. The default owner is root.
    - `before_change` runs just before the replacement.
    - `encoding` applies to the comparison and to the write. None selects the
      one of the locale.
    - `preserve_newlines` turns newline translation off for both.

    Raise as `read_managed` does. A process that is not root raises `Conflict`
    for a file of another user. It raises `OSError` if it cannot set the owner.
    """
    with directory_fd(path.parent, create=True) as parent:
        try:
            with regular_file(
                parent,
                path.name,
                encoding=encoding,
                preserve_newlines=preserve_newlines,
            ) as (
                stream,
                current,
            ):
                if current.st_uid not in (os.geteuid(), uid) and os.geteuid() != 0:
                    raise Conflict(f"managed file {path} has an unexpected owner")

                if (
                    stream.read() == content
                    and stat.S_IMODE(current.st_mode) == mode
                    and current.st_uid == uid
                    and current.st_gid == gid
                ):
                    return False
        except FileNotFoundError:
            pass

        if before_change is not None:
            before_change()

        # A consumer and a host know this name from before the rename to host-engine.
        temporary = f".nix-adapter-{secrets.token_hex(16)}"
        fd = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=parent,
        )
        try:
            with os.fdopen(
                fd, "w", encoding=encoding, newline="" if preserve_newlines else None
            ) as stream:
                stream.write(content)
                stream.flush()
                os.fchown(stream.fileno(), uid, gid)
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())

            os.replace(temporary, path.name, src_dir_fd=parent, dst_dir_fd=parent)
            os.fsync(parent)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=parent)

    return True
