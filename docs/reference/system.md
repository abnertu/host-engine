<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.system`

Manage the host name and subordinate ID ranges, and check the discard support.

These rules apply to each function that takes a `path`, which is `/etc/subuid` or `/etc/subgid`:

- The account can have at most one allocation. `aliases` holds other owner names of the same account, such as its numeric UID. The caller must supply them.
- A range has the integers `start` and `count`, both above 0. Its last ID is at most 4,294,967,294.
- A line of the file has fewer than 1,024 bytes. Its numbers are decimal, without a leading zero.
- Allocations of other accounts are valid if no two ranges overlap.

These functions raise `Conflict` if the file, the account or an argument breaks a rule. They also raise it for a file that is a symlink, has hard links or cannot be read.

Import from `host_engine`. [All public names](api.md).

## `check_discard_support`

```python
def check_discard_support(native: Native) -> bool
```

Return True if a mounted block device supports discard.

It never returns False. Raise `Conflict` if no mounted device supports discard, if a mounted device is encrypted, or if `lsblk` fails. Encryption needs a separate decision, because discard shows which blocks are unused.

## `ensure_subordinate_range`

```python
def ensure_subordinate_range(
    path: Path | str,
    user: str,
    desired: dict[str, int],
    uid: int | None = None,
    gid: int | None = None,
    *,
    aliases: tuple[str, ...] = (),
) -> None
```

Give `user` the range `desired` in the file `path`.

An existing allocation of the account is replaced in its place, with its owner name. The file gets mode 0644, `uid` and `gid`. Their defaults are the effective user and group of the process.

Raise `Conflict` as `inspect_subordinate_range` does, before a write. Also raise as `atomic_write` does.

## `get_hostname`

```python
def get_hostname(native: Native, kind: str = "--static") -> str
```

Return the host name that `hostnamectl` reports.

`kind` is an option of `hostnamectl`: `--static`, `--transient` or `--pretty`. Raise `Conflict` if the command fails.

## `inspect_subordinate_range`

```python
def inspect_subordinate_range(
    path: Path | str,
    user: str,
    desired: dict[str, int],
    *,
    aliases: tuple[str, ...] = (),
) -> bool
```

Return whether the allocation of `user` in the file `path` is `desired`.

It changes no file. Raise `Conflict` by the rules of the module, and if `desired` overlaps the range of another account.

## `ranges_overlap`

```python
def ranges_overlap(left: dict[str, int], right: dict[str, int]) -> bool
```

Return whether two ranges with `start` and `count` share an ID.

## `remove_subordinate_range`

```python
def remove_subordinate_range(
    path: Path | str,
    user: str,
    desired: dict[str, int],
    uid: int | None = None,
    gid: int | None = None,
    *,
    aliases: tuple[str, ...] = (),
) -> bool
```

Remove the range `desired` of `user` from the file `path`. Return whether it changed.

Without an allocation of the account, it writes nothing. After the last allocation goes, an empty file stays. `uid` and `gid` apply as in `ensure_subordinate_range`.

Raise `Conflict` by the rules of the module, and if the allocation is not `desired`. Also raise as `atomic_write` does.

## `set_hostname`

```python
def set_hostname(hostname: str, native: Native, kind: str = "--static") -> None
```

Set the host name through `hostnamectl`.

`kind` is an option as in `get_hostname`, and only that name changes. Raise `Conflict` if the command fails.

## `subordinate_allocation`

```python
def subordinate_allocation(
    path: Path | str,
    user: str,
    *,
    aliases: tuple[str, ...] = (),
) -> dict[str, int] | None
```

Return the allocation of `user` in the file `path`, or None without one.

It changes no file. A missing file has no allocation. Raise `Conflict` by the rules of the module.
