<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# API reference

Import each name from the package `host_engine`, unless its section names another.

## `base`

The base class of each adapter: manifest access, plan lines, unit and file changes.

| Name | Description |
| --- | --- |
| `BaseAdapter` | Base for adapters that converge native state toward a manifest of type `M`. |

## `cli`

The command line of an adapter: `ADAPTER MANIFEST PHASE [--verbose] [--color]`.

| Name | Description |
| --- | --- |
| `Adapter` | The phases that each adapter has. `BaseAdapter` implements them. |
| `ExtraPhases` | An adapter with phases beyond `preflight`, `plan`, `converge` and `purge`. |
| `Purgeable` | An adapter with the phase `purge`. |
| `run_adapter_cli` | Run one phase from the command line. Return the exit status. |

## `context`

How the operator invoked an adapter.

| Name | Description |
| --- | --- |
| `AdapterContext` | The settings of one invocation. |

## `exceptions`

The errors that stop an adapter.

| Name | Description |
| --- | --- |
| `Conflict` | A state that needs a decision of the operator. The deployment stops. |
| `NotReady` | The operator never completed the preparation of an optional adapter. |

## `files`

Read and replace files below a root, and parse the configuration files of a host.

| Name | Description |
| --- | --- |
| `Files` | Files below `root`, replaced atomically and with a fixed owner. |
| `assignments` | Parse an environment-style file. It evaluates no shell syntax. |
| `ini` | Parse a systemd-style INI file into values by `(section, key)`. |
| `locale_gen` | Return the `locale.gen` text with `locales` in a managed block. |
| `replace_keys` | Return the environment-style `text` with the `desired` keys set. |

## `io`

Read and replace one file by its real path, without a root or a manifest.

| Name | Description |
| --- | --- |
| `atomic_write` | Replace `path` atomically with `content`. Return whether it changed. |
| `ensure_directory` | Create the directory `path` with its parents. Give it `mode`, `uid` and `gid`. |
| `read_managed` | Return the text of `path`, or an empty string if it does not exist. |
| `regular_file` | Open the file `name` in the open directory `parent`. Yield the stream and its status. |
| `remove_managed_file` | Remove the regular file `path`. Return whether it existed. |

## `lock`

Let only one process do an operation at a time.

| Name | Description |
| --- | --- |
| `operation_lock` | Hold an exclusive lock on the file `path` for the `with` block. |

## `manifest`

Check a manifest from Nix against the `TypedDict` that the adapter expects.

| Name | Description |
| --- | --- |
| `validate` | Return `data` as the type `schema` if its keys match exactly. |

## `native`

Run host commands with complete, redacted diagnostics.

| Name | Description |
| --- | --- |
| `Native` | Run commands of `/usr/bin` and capture their output. |

## `output`

Format the output of an adapter: the color decision, the palette and each line. Import these names from `host_engine.output`.

| Name | Description |
| --- | --- |
| `STYLES` | A constant of type `dict`. |
| `Style` | The meaning of a style, with its SGR parameters. |
| `converged_line` | Return the line with the counts of the phase `label`. |
| `decorated` | Return whether `stream` takes colors and a progress display. |
| `plan_line` | Return the line of a planned change: the marker `kind` and `text` in one style. |
| `result_line` | Return a result line: `words` in the plan style of `kind`, then `rest` without a style. |
| `styled` | Return `text` in the SGR style `style` if `color` is set, or else unchanged. |

## `plan`

The plan of an adapter: what `converge` would change.

| Name | Description |
| --- | --- |
| `Change` | One line of a plan. `text` names the resource. |
| `render` | Return one line for each change, then a summary line. |

## `progress`

Show the progress of tasks on a terminal, or as plain lines in a log.

| Name | Description |
| --- | --- |
| `Progress` | The display of sequential or nested tasks on one stream. |
| `Task` | One running task of a `Progress`. `Progress.task` and `Progress.start` make it. |

## `resources`

Converge and withdraw typed resources: files, units, routes and prepared assets. Import these names from `host_engine.resources`.

| Name | Description |
| --- | --- |
| `Assets` | What an operator prepares. The owner only verifies it. |
| `Check` | An address that must answer after the units start. `name` names it in messages. |
| `EtcEntry` | One file or symlink below `/etc`. |
| `FileState` | The type `tuple[Content, int, int, int]`. |
| `GroupAdapter` | The phases of one group of resources that Nix describes in one manifest. |
| `GroupRequest` | The manifest of a `GroupAdapter`: `Resources` with these keys. |
| `Owner` | The project that owns the records, with the paths and names that it gives them. |
| `Receipt` | What an owner changed on the host, for one adapter. |
| `Resources` | The files and units of one manifest. |
| `Route` | A Tailscale Serve route from the HTTPS `port` of the tailnet to the local address `target`. |
| `UnitEntry` | One enabled unit. A unit that has only a drop-in is listed if it has triggers. |
| `Units` | The files and units of one receipt, for an adapter with phases of its own. |
| `file_key` | Return the record key of the entry `name` below `/etc`. |
| `named_units` | Return the units that the lines `<key>=` of the unit file `text` name. |
| `run_group` | Run one phase of a group from the command line. Return its exit status. |
| `upgrade_action` | Return the pending action that restarts `unit` after an upgrade of its package. |

## `resources.testing`

A fake host for the tests of a group: systemd, Tailscale Serve, curl and pacman. Import these names from `host_engine.resources.testing`.

| Name | Description |
| --- | --- |
| `Host` | A `FakeNative` that acts as the host below `root`. |
| `Machine` | A temporary host with the prepared assets of `manifest`, and the phases of its group. |

## `service`

The base class of an adapter that manages one service, its account and its unit file.

| Name | Description |
| --- | --- |
| `BaseServiceAdapter` | A `BaseAdapter` with the checks and changes that one service needs. |

## `system`

Read and change the subordinate ID ranges of an account in `/etc/subuid` and `/etc/subgid`.

| Name | Description |
| --- | --- |
| `ensure_subordinate_range` | Give `user` the range `desired` in the file `path`. |
| `inspect_subordinate_range` | Return whether the allocation of `user` in the file `path` is `desired`. |
| `ranges_overlap` | Return whether two ranges with `start` and `count` share an ID. |
| `remove_subordinate_range` | Remove the range `desired` of `user` from the file `path`. Return whether it changed. |
| `subordinate_allocation` | Return the allocation of `user` in the file `path`, or None without one. |

## `systemd`

Read and change systemd units through `systemctl`.

| Name | Description |
| --- | --- |
| `Systemd` | Units of the system manager, or of the user manager if `user` is set. |

## `testing`

Test an adapter without a host command.

| Name | Description |
| --- | --- |
| `FakeNative` | A `Native` that runs no command. It records each one and returns a prepared result. |
| `FakeProcess` | The result of a fake command: its output and its exit status. |

## `toml`

Read and write TOML with the standard library only.

| Name | Description |
| --- | --- |
| `dump_toml` | Return `data` as TOML text. |
| `parse_toml` | Return the tables of TOML text. Bytes must be UTF-8. |
