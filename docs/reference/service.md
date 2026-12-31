<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.service`

The base class of an adapter that manages one service, its account and its unit file.

Import from `host_engine`. [All public names](api.md).

## `BaseServiceAdapter`

```python
class BaseServiceAdapter[M: Mapping[str, Any] = dict[str, Any]](BaseAdapter[M]):
    def __init__(
        self,
        desired: M,
        root: Path | str = Path("/"),
        native: Native | None = None,
        files: Files | None = None,
        context: AdapterContext | None = None,
    )
```

A `BaseAdapter` with the checks and changes that one service needs.

It inherits the members of [`BaseAdapter`](base.md#baseadapter).

### `BaseServiceAdapter.validate_file`

```python
def validate_file(self, key: str, mode_mask: int = 0o22) -> Path
```

Return the path that the manifest declares under `key`, after a check of its file.

Raise `Conflict` as `path_str` does. Also raise it unless the file is regular, has one link and has none of the `mode_mask` permission bits. On the host itself, root must own the file.

### `BaseServiceAdapter.write_unit`

```python
def write_unit(
    self,
    path: Path,
    unit: object,
    receipt: Path,
    pending: Path,
    mode: int = 0o644,
) -> bool
```

Install the text `unit` at `path` with `mode`. Return whether it changed.

The paths are real paths, not host paths below `root`. `receipt` is a file that exists if the adapter adopted the unit before. `pending` is created before the write, and its directory must exist.

Raise `Conflict` in these cases:

- `unit` is not text.
- `path` exists and is not a regular file with one link.
- `path` holds another text and `receipt` does not exist.

### `BaseServiceAdapter.ensure_metadata`

```python
def ensure_metadata(self, path: Path, user: str, group: str, mode: int) -> None
```

Give the real path `path` the owner `user:group` and `mode`.

The owner is checked and set only if `root` is `/`.

Raise `OSError` if `path` cannot be read. Raise `Conflict` if the `stat`, `chown` or `chmod` command fails.

### `BaseServiceAdapter.ensure_system_account`

```python
def ensure_system_account(
    self,
    username: str,
    group: str | None = None,
    home: str | None = None,
    shell: str = "/usr/bin/nologin",
    create: bool = True,
) -> None
```

Check the system account `username`, or create it with its group.

The default of `group` is the user name. The default of `home` is `/var/lib/<username>`, and the directory is not created. Without `create`, a missing account is no error.

Raise `Conflict` if an existing account has another primary group, home or shell. Also raise it if a command fails.
