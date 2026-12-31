<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.files`

Read and replace files below a root, and parse the configuration files of a host.

`SYSTEMD_BASES` holds the directories where systemd reads configuration, lowest priority first. Append `/systemd/<name>` to each for one source.

Import from `host_engine`. [All public names](api.md).

## `SYSTEMD_BASES`

```python
SYSTEMD_BASES: tuple[str, ...] = ("/usr/lib", "/usr/local/lib", "/run", "/etc")
```

## `Files`

```python
class Files:
    def __init__(
        self,
        root: Path | str = Path("/"),
        identity: tuple[int, int] = (0, 0),
        *,
        pending_template: str | None = None,
    )
```

Files below `root`, replaced atomically and with a fixed owner.

- `root`: the directory that stands for `/`. Each method takes a host path.
- `identity`: the UID and GID of each written file. Each existing directory on a path must belong to this UID.
- `pending_template`: the host path of the pending markers. It must contain `{action}`. The marker methods need it.

A pending marker is a file that records a started action. A later run then finishes the action after a failure.

Raise `Conflict` if `pending_template` lacks `{action}`.

### `Files.with_pending_template`

```python
def with_pending_template(self, template: str) -> Files
```

Return a copy of these files with `template` for the pending markers.

Raise `Conflict` if `template` lacks `{action}`.

### `Files.system_name`

```python
def system_name(self, path: Path) -> str
```

Return the host path of a path below `root`, for a message.

### `Files.path`

```python
def path(self, name: str, symlink_leaf: bool = False) -> Path
```

Return the checked path below `root` of the host path `name`.

The path need not exist. `symlink_leaf` permits a symlink as the last component.

Raise `Conflict` for a path that is relative or has `..`, for a symlink in it, or for an unsafe directory. A directory is unsafe if another user than the identity owns it, or if its group or others can write to it.

### `Files.read`

```python
def read(self, name: str) -> str
```

Return the text of `name`, or an empty string if it does not exist.

Raise `Conflict` as `path` does, or if it is not a regular file with valid text.

### `Files.matches`

```python
def matches(self, name: str, text: str, mode: int = 0o644) -> bool
```

Return whether `name` holds `text`, with `mode` and the identity.

Raise `Conflict` as `read` does.

### `Files.write`

```python
def write(self, name: str, text: str, mode: int = 0o644) -> bool
```

Replace `name` atomically with `text`. Return whether it changed.

A file that matches is not written. Missing directories are created. Raise `Conflict` as `read` does.

### `Files.read_bytes`

```python
def read_bytes(self, name: str) -> bytes | None
```

Return the bytes of the regular file `name`, or None if nothing is there.

Raise `Conflict` as `path` does, or if `name` is a symlink, a directory or another special file.

### `Files.read_link`

```python
def read_link(self, name: str) -> str | None
```

Return the target of the symlink `name`, or None if nothing is there.

Raise `Conflict` as `path` does, or if `name` is not a symlink.

### `Files.write_bytes`

```python
def write_bytes(self, name: str, data: bytes, mode: int = 0o644) -> bool
```

Replace `name` atomically with `data`. Return whether it changed.

A symlink at `name` is replaced, never followed. Missing directories are created. Raise `Conflict` as `path` does, or if `name` is a directory.

### `Files.write_link`

```python
def write_link(self, name: str, target: str) -> bool
```

Make `name` a symlink to `target` atomically. Return whether it changed.

A file or a symlink at `name` is replaced, never followed. The link gets the identity. Raise `Conflict` as `path` does, or if `name` is a directory.

### `Files.sync_dir`

```python
@staticmethod
def sync_dir(path: Path) -> None
```

Flush the changed entries of the directory `path` to the disk.

`path` is a real path, not a host path below `root`.

### `Files.zone_exists`

```python
def zone_exists(self, name: str) -> bool
```

Return whether `name` is a time zone in `/usr/share/zoneinfo`.

Raise `Conflict` if `name` leaves that directory, also through a symlink.

### `Files.metadata_matches`

```python
def metadata_matches(self, name: str, symlink: bool = False) -> bool
```

Return whether `name` exists with the identity and mode 0644.

With `symlink`, `name` can be a symlink and its mode does not count. Raise `Conflict` as `path` does.

### `Files.repair_metadata`

```python
def repair_metadata(self, name: str, symlink: bool = False) -> bool
```

Give `name` the identity and mode 0644. Return whether it changed.

With `symlink`, `name` can be a symlink and its mode stays. Raise `Conflict` as `path` does, and `OSError` if `name` does not exist.

### `Files.marker`

```python
def marker(self, action: str) -> str
```

Return the host path of the pending marker of `action`.

Raise `Conflict` without a `pending_template`. The other marker methods raise it too, and also as `path` does.

### `Files.pending`

```python
def pending(self, action: str) -> bool
```

Return whether the pending marker of `action` exists.

### `Files.mark`

```python
def mark(self, action: str, value: str = "pending\n") -> None
```

Record that `action` started. The marker holds `value` and has mode 0600.

### `Files.clear`

```python
def clear(self, action: str) -> None
```

Remove the pending marker of `action`, if it exists. Call it after the action ends.

### `Files.dropin`

```python
def dropin(self, name: str, text: str, *, file_name: str) -> str
```

Return the path `/etc/systemd/<name>.conf.d/<file_name>` for a drop-in with `text`.

It writes nothing. Each other source that systemd reads for `name` must agree with the declared values. A source that is a symlink to `/dev/null` does not count.

Raise `Conflict` for a source that disagrees, with each value in the message. Also raise it for a source that `ini` rejects, or as `read` does.

### `Files.systemd_sources`

```python
def systemd_sources(self, name: str) -> list[str]
```

Return the host paths that systemd reads for `<name>.conf`, lowest priority first.

The main file comes from the base directory with the highest priority. The drop-ins follow in the order of their names. A drop-in hides one with the same name in a lower base directory.

Raise `Conflict` as `path` does for each of these directories.

## `assignments`

```python
def assignments(text: str, *, source: str) -> dict[str, str]
```

Parse an environment-style file. It evaluates no shell syntax.

Each line is blank, a comment, or one `KEY=value` with at most one word. A key has uppercase letters, digits and underscores.

Raise `Conflict` for any other line, a duplicate key, or a value with `$`, a backquote or a backslash. The message names `source`, the line and the key. It never holds the value, which can be a secret.

## `ini`

```python
def ini(text: str, *, source: str) -> dict[tuple[str, str], str]
```

Parse a systemd-style INI file into values by `(section, key)`.

Raise `Conflict` for a duplicate key, a key outside a section, or a line that continues. So a systemd list that repeats its key is not supported.

## `locale_gen`

```python
def locale_gen(text: str, locales: list[str], *, block: str, source: str) -> str
```

Return the `locale.gen` text with `locales` in a managed block.

`# BEGIN <block>` and `# END <block>` delimit the block, which goes to the end. Each locale gets the character set UTF-8. A locale that is enabled outside the block is not added again. The lines outside the block stay as they are.

Raise `Conflict` for a duplicate, unmatched or unterminated block. Also raise it for an entry outside the block that is not `<locale> <charset>`.

## `replace_keys`

```python
def replace_keys(text: str, desired: dict[str, str], *, source: str) -> str
```

Return the environment-style `text` with the `desired` keys set.

An existing assignment is replaced in its place, together with a comment on its line. A missing key goes to the end. Other lines stay as they are.

Raise `Conflict` as `assignments` does, also for a line of another owner.
