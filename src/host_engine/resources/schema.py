"""The shape of the resources in a manifest.

Nix writes these types as JSON objects. Each path is a host path.
"""

from __future__ import annotations

from typing import TypedDict


class EtcEntry(TypedDict):
    """One file or symlink below `/etc`.

    - `name`: the name below `/etc`. It is part of the record key.
    - `path`: the host path.
    - `text`, `source` and `target`: the content. Exactly one is set: a text, a
      store file to copy, or the target of a symlink.
    - `mode`: the mode in octal digits. A symlink ignores it.
    - `group`: the name of the group. The user is the one of the adapter.
    - `adopt`: replace an unmanaged file, and save it for the withdrawal.
    - `replaces`: the SHA-256 digest of each unmanaged content that the entry
      replaces without `adopt`.
    - `unit`: the unit that the file belongs to, or None.
    - `dropin`: whether the file is a drop-in of `unit`, not the whole unit.
    - `restartIfChanged`: restart `unit` after a change of its whole unit file.
    """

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


class UnitEntry(TypedDict):
    """One enabled unit. A unit that has only a drop-in is listed if it has
    triggers.

    - `name`: the full unit name, such as `example.service`.
    - `package`: the pacman package that supplies the unit, or None.
    - `start`: enable the unit and keep it active.
    - `triggers`: the hash of the restart triggers, or None. A new hash
      restarts a running unit.
    - `reloads`: the hash of the reload triggers, or None. A new hash reloads a
      running unit.
    - `restartFiles` and `reloadFiles`: the entry names whose content the
      hashes cover. A repair of such a file restarts or reloads the unit,
      although the hash stays.
    - `restartIfChanged`: restart the unit after an upgrade of `package`.
    """

    name: str
    package: str | None
    start: bool
    triggers: str | None
    reloads: str | None
    restartFiles: list[str]
    reloadFiles: list[str]
    restartIfChanged: bool


class Resources(TypedDict):
    """The files and units of one manifest."""

    etc: list[EtcEntry]
    units: list[UnitEntry]


class Selector(TypedDict):
    """The symlink that a completed preparation leaves, with its exact target."""

    path: str
    target: str


class AssetFile(TypedDict):
    """A prepared file. `text` is its exact text, or None if Nix does not know
    it.
    """

    path: str
    text: str | None


class StampedFile(TypedDict):
    """A prepared file with a receipt of its own.

    The file `receipt` holds `lines`, then a fingerprint of the prepared file.
    The fingerprint has its device, inode, size and times.
    """

    path: str
    receipt: str
    lines: list[str]


class Assets(TypedDict):
    """What an operator prepares. The owner only verifies it.

    - `selector`: the link that shows a completed preparation.
    - `files`: the prepared files.
    - `stamped`: the prepared files with a receipt, for content that is too
      large to compare.
    """

    selector: Selector
    files: list[AssetFile]
    stamped: list[StampedFile]


class Check(TypedDict):
    """An address that must answer after the units start. `name` names it in
    messages.
    """

    name: str
    url: str


class Route(TypedDict):
    """A Tailscale Serve route from the HTTPS `port` of the tailnet to the
    local address `target`.
    """

    port: int
    target: str


class Group(Resources):
    """Resources that become ready, converge and go away together.

    `GroupRequest` describes each key.
    """

    group: str
    label: str
    assets: Assets | None
    checks: list[Check]
    serve: list[Route]
    coreUnits: list[str]


class GroupRequest(Group, total=False):
    """The manifest of a `GroupAdapter`: `Resources` with these keys.

    - `group`: the name in records and markers.
    - `label`: the name in messages.
    - `assets`: the prepared assets, or None if the group needs none.
    - `checks`: the addresses that must answer.
    - `serve`: the Tailscale Serve routes.
    - `coreUnits`: the units that core declares. Core is the adapter with the
      receipt name `core`.
    - `forget`: the record that the phase `forget` drops.
    """

    forget: str
