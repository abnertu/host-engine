<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# API reference

Import each name from the package `host_engine`, unless its section names another.

## `base`

Base adapter class defining standard lifecycle and resource contracts.

| Name | Description |
| --- | --- |
| `BaseAdapter` | Base for adapters that converge native state toward a manifest of type M. |

## `cli`

Command-line harness for privileged native adapters.

| Name | Description |
| --- | --- |
| `Adapter` | The phases that every adapter implements. |
| `ExtraPhases` | An adapter with phases beyond the standard four, keyed by name. |
| `Purgeable` | An adapter that can withdraw the state it manages. |
| `run_adapter_cli` | Run one adapter phase from the command line and return its exit status. |

## `context`

Invocation settings, such as `--verbose` and `--color`, that the CLI harness hands to each adapter.

| Name | Description |
| --- | --- |
| `AdapterContext` | How the operator invoked an adapter. |

## `exceptions`

Standard exceptions for host-engine.

| Name | Description |
| --- | --- |
| `Conflict` | A state that needs an operator decision; deployment stops. |
| `NotReady` | Required operator-owned configuration has never been prepared. |

## `files`

Safe file ownership, atomic replacement and configuration parsing.

| Name | Description |
| --- | --- |
| `Files` | Owned files under `root`, written atomically with a fixed identity. |
| `assignments` | Parse an environment-style file without evaluating shell syntax. |
| `ini` | Parse a systemd-style INI file into `(section, key)` pairs. |
| `locale_gen` | Add locales to a locale.gen text inside the managed block named `block`. |
| `replace_keys` | Set the `desired` keys of an environment-style file and keep all else. |

## `io`

High-security POSIX directory traversal and atomic file operations.

| Name | Description |
| --- | --- |
| `atomic_write` | Replace `path` atomically with `content`; return whether it changed. |
| `ensure_directory` | Create `path` if needed and give it `mode`, `uid` and `gid`. |
| `read_managed` | The text of `path`, read without following symlinks, or an empty string. |
| `regular_file` | Open `name` under the directory descriptor `parent` without following symlinks; yield the stream and its status. |
| `remove_managed_file` | Remove the regular file `path`; return whether it existed. |

## `lock`

Inter-process locking operations.

| Name | Description |
| --- | --- |
| `operation_lock` | Hold an exclusive lock on the file `path` for the `with` block. |

## `manifest`

Check a Nix-generated manifest against the adapter's TypedDict schema.

| Name | Description |
| --- | --- |
| `validate` | Return `data` typed as `schema` if its top-level keys match exactly. |

## `native`

Native command runner with lossless, redacted failure diagnostics.

| Name | Description |
| --- | --- |
| `Native` | Run host commands while preserving complete diagnostics. |

## `output`

The output of an adapter: the color decision, the palette and each line format. Import these names from `host_engine.output`.

| Name | Description |
| --- | --- |
| `STYLES` | A constant of type `dict`. |
| `Style` | What a style says, with its SGR parameters. |
| `converged_line` | The counts of a phase: one above 0 stands out, a line of zeros steps back. |
| `decorated` | Whether `stream` is a terminal that takes colors and a progress display. |
| `plan_line` | A planned change: its marker `kind` and what it names, in one style. |
| `result_line` | A result whose `words` have the plan style of `kind`; `rest` has none. |
| `styled` | `text` wrapped in the SGR `style` when `color` is set. |

## `plan`

Plan output with `= ~ + ! -` markers: what converge would change, reported without changing anything.

| Name | Description |
| --- | --- |
| `Change` | One planned outcome: its kind and a line that names the resource. |
| `render` | One line per change, then a summary of what would be updated. |

## `progress`

Shared, best-effort task presentation; callers retain ownership of work and I/O.

| Name | Description |
| --- | --- |
| `Progress` | One renderer for sequential/nested tasks, always separate from child I/O. |
| `Task` | One running task line; finish it exactly once. |

## `resources`

Typed native resources: files, units, routes and prepared assets, with their receipts. Import these names from `host_engine.resources`.

| Name | Description |
| --- | --- |
| `Assets` | What an operator prepares and the owner only verifies. |
| `Check` | An address that answers while the units run. |
| `EtcEntry` | One enabled environment.etc entry. |
| `FileState` | The type `tuple[Content, int, int, int]`. |
| `GroupAdapter` | The phases of one group of resources; a subclass sets its `owner`. |
| `GroupRequest` | The group, plus the record that its `forget` phase drops. |
| `Owner` | The project that owns the records, with the names that it gives them. |
| `Receipt` | What an owner changed on the host, for one adapter. |
| `Resources` | The files and units of one manifest. |
| `Route` | A Tailscale Serve route from a tailnet HTTPS port to a local address. |
| `UnitEntry` | An enabled unit. A drop-in is one only with triggers. |
| `Units` | The files and units of one receipt; an adapter adds its phases. |
| `file_key` | The record key of the `environment.etc` entry `name`. |
| `named_units` | The units that the `key` lines of a unit file name, such as `OnFailure`. |
| `run_group` | Run one phase of a group from the command line; return its exit status. |
| `upgrade_action` | The pending action that restarts `unit` after an upgrade of its package. |

## `resources.testing`

A fake host for group tests: systemd, Tailscale Serve, curl and pacman. Import these names from `host_engine.resources.testing`.

| Name | Description |
| --- | --- |
| `Host` | Units load files as systemd does: a unit file at `daemon-reload`, and the files in `reads` when the unit starts or reloads. |
| `Machine` | A temporary host with the prepared assets of `manifest`. |

## `service`

Base service adapter for systemd service and identity reconciliation.

| Name | Description |
| --- | --- |
| `BaseServiceAdapter` | Adapter specialized for single-service lifecycle, account, and unit file management. |

## `system`

Linux system primitives: hostname, timezone, NTP, discard support and subordinate ID ranges.

| Name | Description |
| --- | --- |
| `ensure_subordinate_range` | Give `user` the `desired` range in a subuid or subgid file. |
| `inspect_subordinate_range` | Return whether one allocation matches, without creating or changing files. |
| `ranges_overlap` | Return whether two [start, start + count) ranges overlap. |
| `remove_subordinate_range` | Remove the `desired` allocation of `user`; return whether the file changed. |
| `subordinate_allocation` | Return the one allocation of `user` or an explicit alias, or None. |

## `systemd`

Systemd unit inspection and control through `systemctl`.

| Name | Description |
| --- | --- |
| `Systemd` | `systemctl` for the system manager, or for the user manager if `user`. |

## `testing`

Test utilities and mock classes for adapters.

| Name | Description |
| --- | --- |
| `FakeNative` | Mock runner for Native commands in adapter tests. |
| `FakeProcess` | Mock CompletedProcess return value. |

## `toml`

TOML serialization and parsing utilities using standard library tomllib.

| Name | Description |
| --- | --- |
| `dump_toml` | Serialize a dictionary to a TOML formatted string. |
| `parse_toml` | Parse TOML content from a string or bytes. |
