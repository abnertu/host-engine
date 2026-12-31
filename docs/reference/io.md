<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.io`

Read and replace one file by its real path, without a root or a manifest.

Each function that takes a path opens it from `/`, one directory at a time, and follows no symlink. It then works relative to the open directory. So a directory that another process replaces cannot redirect the change.

Import from `host_engine`. [All public names](api.md).

## `atomic_write`

```python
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
) -> bool
```

Replace `path` atomically with `content`. Return whether it changed.

A file with the same content, mode and owner is not written. Missing directories are created with mode 0755.

- `mode`, `uid` and `gid` apply to the new file. The default owner is root.
- `before_change` runs just before the replacement.
- `encoding` applies to the comparison and to the write. None selects the one of the locale.
- `preserve_newlines` turns newline translation off for both.

Raise as `read_managed` does. A process that is not root raises `Conflict` for a file of another user. It raises `OSError` if it cannot set the owner.

## `directory_fd`

```python
@contextmanager
def directory_fd(path: Path, *, create: bool = False)
```

Open the directory `path` for the `with` block, and yield its descriptor.

It opens one component at a time from `/`, and follows no symlink. Use the descriptor for each later operation in the directory. A process that replaces a parent then cannot redirect the operation.

`create` makes each missing directory with mode 0755.

Raise `Conflict` for a relative path, a path with `..`, or a component that is a symlink or no directory. Without `create`, a missing directory raises `FileNotFoundError`.

## `ensure_directory`

```python
def ensure_directory(path: Path, *, mode: int, uid: int, gid: int) -> None
```

Create the directory `path` with its parents. Give it `mode`, `uid` and `gid`.

A new parent gets mode 0755 and the owner of the process.

Raise `Conflict` if a component is not a directory or cannot be created. A process that is not root also raises it for a directory of another user.

## `read_managed`

```python
def read_managed(path: Path) -> str
```

Return the text of `path`, or an empty string if it does not exist.

Raise `Conflict` for a relative path, a path with `..`, or a directory that is a symlink. Also raise it for a file that is not regular or has hard links. Raise `OSError` if the file itself is a symlink.

## `regular_file`

```python
@contextmanager
def regular_file(
    parent: int,
    name: str,
    *,
    encoding: str | None = None,
    preserve_newlines: bool = False,
)
```

Open the file `name` in the open directory `parent`. Yield the stream and its status.

`parent` is a directory descriptor. `encoding` is the text encoding, and None selects the one of the locale. `preserve_newlines` turns newline translation off.

Raise `Conflict` unless `name` is a regular file with one link. Raise `OSError` if it cannot be opened, also because it is a symlink.

## `remove_managed_file`

```python
def remove_managed_file(
    path: Path,
    before_change: Callable[[], None] | None = None,
) -> bool
```

Remove the regular file `path`. Return whether it existed.

`before_change` runs just before the removal. Raise as `read_managed` does.
