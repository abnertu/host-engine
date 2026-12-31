<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.schema`

The shape of the resources in a manifest.

Nix writes these types as JSON objects. Each path is a host path.

Import from `host_engine.resources`. [All public names](api.md).

## `Assets`

```python
class Assets(TypedDict):
    selector: Selector
    files: list[AssetFile]
    stamped: list[StampedFile]
```

What an operator prepares. The owner only verifies it.

- `selector`: the link that shows a completed preparation.
- `files`: the prepared files.
- `stamped`: the prepared files with a receipt, for content that is too large to compare.

## `Check`

```python
class Check(TypedDict):
    name: str
    url: str
```

An address that must answer after the units start. `name` names it in messages.

## `EtcEntry`

```python
class EtcEntry(TypedDict):
    name: str
    path: str
    text: str | None
    source: str | None
    target: str | None
    mode: str
    group: str
    adopt: bool
    replaces: list[str]
    unit: str | None
    dropin: bool
    restartIfChanged: bool
```

One file or symlink below `/etc`.

- `name`: the name below `/etc`. It is part of the record key.
- `path`: the host path.
- `text`, `source` and `target`: the content. Exactly one is set: a text, a store file to copy, or the target of a symlink.
- `mode`: the mode in octal digits. A symlink ignores it.
- `group`: the name of the group. The user is the one of the adapter.
- `adopt`: replace an unmanaged file, and save it for the withdrawal.
- `replaces`: the SHA-256 digest of each unmanaged content that the entry replaces without `adopt`.
- `unit`: the unit that the file belongs to, or None.
- `dropin`: whether the file is a drop-in of `unit`, not the whole unit.
- `restartIfChanged`: restart `unit` after a change of its whole unit file.

## `GroupRequest`

```python
class GroupRequest(Group):
    etc: list[EtcEntry]
    units: list[UnitEntry]
    group: str
    label: str
    assets: Assets | None
    checks: list[Check]
    serve: list[Route]
    coreUnits: list[str]
    forget: NotRequired[str]
```

The manifest of a `GroupAdapter`: `Resources` with these keys.

- `group`: the name in records and markers.
- `label`: the name in messages.
- `assets`: the prepared assets, or None if the group needs none.
- `checks`: the addresses that must answer.
- `serve`: the Tailscale Serve routes.
- `coreUnits`: the units that core declares. Core is the adapter with the receipt name `core`.
- `forget`: the record that the phase `forget` drops.

## `Resources`

```python
class Resources(TypedDict):
    etc: list[EtcEntry]
    units: list[UnitEntry]
```

The files and units of one manifest.

## `Route`

```python
class Route(TypedDict):
    port: int
    target: str
```

A Tailscale Serve route from the HTTPS `port` of the tailnet to the local address `target`.

## `UnitEntry`

```python
class UnitEntry(TypedDict):
    name: str
    package: str | None
    start: bool
    triggers: str | None
    reloads: str | None
    restartFiles: list[str]
    reloadFiles: list[str]
    restartIfChanged: bool
```

One enabled unit. A unit that has only a drop-in is listed if it has triggers.

- `name`: the full unit name, such as `example.service`.
- `package`: the pacman package that supplies the unit, or None.
- `start`: enable the unit and keep it active.
- `triggers`: the hash of the restart triggers, or None. A new hash restarts a running unit.
- `reloads`: the hash of the reload triggers, or None. A new hash reloads a running unit.
- `restartFiles` and `reloadFiles`: the entry names whose content the hashes cover. A repair of such a file restarts or reloads the unit, although the hash stays.
- `restartIfChanged`: restart the unit after an upgrade of `package`.

## `StampedFile`

```python
class StampedFile(TypedDict):
    path: str
    receipt: str
    lines: list[str]
```

A prepared file with a receipt of its own.

The file `receipt` holds `lines`, then a fingerprint of the prepared file. The fingerprint has its device, inode, size and times.

No module exports this type. A signature above names it.

## `Selector`

```python
class Selector(TypedDict):
    path: str
    target: str
```

The symlink that a completed preparation leaves, with its exact target.

No module exports this type. A signature above names it.

## `AssetFile`

```python
class AssetFile(TypedDict):
    path: str
    text: str | None
```

A prepared file. `text` is its exact text, or None if Nix does not know it.

No module exports this type. A signature above names it.
