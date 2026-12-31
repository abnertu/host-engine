# Concepts

This page holds the contracts that several names share. The [API reference](reference/api.md) describes each name.

## Ownership

host-engine does the mechanics: file replacement in one step, command execution, diagnostics, plan output and the phases of the command line.

The adapter that uses it owns all policy:

- each host path, marker name, drop-in name and lock path
- the desired content of each file
- each secret value that `Native` must redact

A missing path fails loudly. A default would silently write state at a new location.

`host_engine.resources` also knows the paths that each host with systemd and Nix has. It takes each path and name of a project from its `Owner`.

## Host requirements

- `Native` runs commands from `/usr/bin` only. A host that has them elsewhere, such as NixOS, is not supported.
- `Systemd` and the subordinate ID helpers need Linux.
- `host_engine.resources` needs pacman, so it supports Arch Linux only.
- A group needs `curl` for its checks and `tailscale` for its routes.

## Two sets of file operations

| | `Files` | `atomic_write`, `read_managed` and the other functions of `io` |
| --- | --- | --- |
| Path | A host path below a root, so a test can use a temporary root | A real path |
| Directories | Each one must belong to the identity, and no other user can write to it | Any owner |
| Symlinks | Refused, but some methods accept one as the last component | Refused |
| Use | The files that an adapter manages | A single file outside an adapter |

Both replace a file atomically, and write nothing if the file already matches.

## Pending markers

A file change often needs a second action, such as a restart. A run that stops between the two leaves a changed file, and the next run sees no difference. A pending marker keeps the action until it is done:

1. `BaseAdapter.write` records the marker of the action, then replaces the file.
2. The adapter does the action while `files.pending(action)` is true. A changed file is no condition, because an earlier run can have changed it.
3. The adapter calls `files.clear(action)` after the action succeeds.

`Units` and `GroupAdapter` keep their own markers in the state directory of the owner.

## Records of resources

An owner has one state directory, and all its adapters share it. These paths are a contract with each deployed host:

| Path below `Owner.state` | Content |
| --- | --- |
| `receipts/<receipt name>.json` | What one adapter changed |
| `receipts/<receipt name>.intent` | The change in progress |
| `adopted/<digest>.json` | The original of a file that the owner replaced. It can hold secrets. |
| `<marker prefix><action>.pending` | An action that is not done |

- An intent or a record comes before each native change. After a crash, the next run can complete the record or withdraw the change.
- A resource without a record belongs to someone else. An adapter stops at it, unless the declaration adopts it.
- A withdrawal restores the original state. It stops at a file that changed since the owner wrote it, so no operator edit is lost.
- A deployment has no rollback. An error stops the run, and the next run continues.

## Core and groups

One adapter of an owner can have the receipt name `core`. It has phases of its own and subclasses `Units`. Each group is a `GroupAdapter` with its own receipt.

A unit can move between them. One of them declares it at a time, so the order of a deployment is fixed:

1. Each group withdraws what it no longer declares. It hands a unit that core now declares over to core.
2. Core converges.
3. Each group converges.

## Tests of an adapter

| Subject | Use |
| --- | --- |
| The commands that an adapter runs | `FakeNative`, with a response for each command that matters |
| The phases of a group | `Machine` of `host_engine.resources.testing`, with its fake `Host` |
| The diagnostics of a failed command | `Native`, with a patched `subprocess.run` |
