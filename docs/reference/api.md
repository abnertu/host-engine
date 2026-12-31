<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# API reference

Each section names the module to import from. A name links to its signature and its full description.

## `host_engine`

Build adapters that make a Linux host match a JSON manifest.

An adapter subclasses `BaseAdapter`, and `run_adapter_cli` runs one phase of it.

| Name | Description |
| --- | --- |
| [`OPTIONAL_NOT_READY`](cli.md#optional_not_ready) | A constant. |
| [`STYLES`](output.md#styles) | A constant. |
| [`SYSTEMD_BASES`](files.md#systemd_bases) | A constant. |
| [`Adapter`](cli.md#adapter) | The phases that each adapter has. `BaseAdapter` implements them. |
| [`AdapterContext`](context.md#adaptercontext) | The settings of one invocation. |
| [`BaseAdapter`](base.md#baseadapter) | Base for adapters that converge native state toward a manifest of type `M`. |
| [`BaseServiceAdapter`](service.md#baseserviceadapter) | A `BaseAdapter` with the checks and changes that one service needs. |
| [`Change`](plan.md#change) | One line of a plan. `text` names the resource. |
| [`Conflict`](exceptions.md#conflict) | A state that needs a decision of the operator. The deployment stops. |
| [`ExtraPhases`](cli.md#extraphases) | An adapter with phases beyond `preflight`, `plan`, `converge` and `purge`. |
| [`FakeNative`](testing.md#fakenative) | A `Native` that runs no command. It records each one and returns a prepared result. |
| [`FakeProcess`](testing.md#fakeprocess) | The result of a fake command: its output and its exit status. |
| [`Files`](files.md#files) | Files below `root`, replaced atomically and with a fixed owner. |
| [`Kind`](plan.md#kind) | A type alias. |
| [`Look`](progress.md#look) | The look of the running row of a `Progress`. |
| [`Native`](native.md#native) | Run commands of `/usr/bin` and capture their output. |
| [`NotReady`](exceptions.md#notready) | The operator never completed the preparation of an optional adapter. |
| [`Progress`](progress.md#progress) | The display of sequential or nested tasks on one stream. |
| [`Purgeable`](cli.md#purgeable) | An adapter with the phase `purge`. |
| [`Systemd`](systemd.md#systemd) | Units of the system manager, or of the user manager if `user` is set. |
| [`Task`](progress.md#task) | One running task of a `Progress`. `Progress.task` and `Progress.start` make it. |
| [`assignments`](files.md#assignments) | Parse an environment-style file. It evaluates no shell syntax. |
| [`atomic_write`](io.md#atomic_write) | Replace `path` atomically with `content`. Return whether it changed. |
| [`check_discard_support`](system.md#check_discard_support) | Return True if a mounted block device supports discard. |
| [`directory_fd`](io.md#directory_fd) | Open the directory `path` for the `with` block, and yield its descriptor. |
| [`dump_toml`](toml.md#dump_toml) | Return `data` as TOML text. |
| [`ensure_directory`](io.md#ensure_directory) | Create the directory `path` with its parents. Give it `mode`, `uid` and `gid`. |
| [`ensure_subordinate_range`](system.md#ensure_subordinate_range) | Give `user` the range `desired` in the file `path`. |
| [`get_hostname`](system.md#get_hostname) | Return the host name that `hostnamectl` reports. |
| [`ini`](files.md#ini) | Parse a systemd-style INI file into values by `(section, key)`. |
| [`inspect_subordinate_range`](system.md#inspect_subordinate_range) | Return whether the allocation of `user` in the file `path` is `desired`. |
| [`locale_gen`](files.md#locale_gen) | Return the `locale.gen` text with `locales` in a managed block. |
| [`operation_lock`](lock.md#operation_lock) | Hold an exclusive lock on the file `path` for the `with` block. |
| [`parse_toml`](toml.md#parse_toml) | Return the tables of TOML text. Bytes must be UTF-8. |
| [`ranges_overlap`](system.md#ranges_overlap) | Return whether two ranges with `start` and `count` share an ID. |
| [`read_managed`](io.md#read_managed) | Return the text of `path`, or an empty string if it does not exist. |
| [`regular_file`](io.md#regular_file) | Open the file `name` in the open directory `parent`. Yield the stream and its status. |
| [`remove_managed_file`](io.md#remove_managed_file) | Remove the regular file `path`. Return whether it existed. |
| [`remove_subordinate_range`](system.md#remove_subordinate_range) | Remove the range `desired` of `user` from the file `path`. Return whether it changed. |
| [`render`](plan.md#render) | Return one line for each change, then a summary line. |
| [`replace_keys`](files.md#replace_keys) | Return the environment-style `text` with the `desired` keys set. |
| [`run_adapter_cli`](cli.md#run_adapter_cli) | Run one phase from the command line. Return the exit status. |
| [`set_hostname`](system.md#set_hostname) | Set the host name through `hostnamectl`. |
| [`subordinate_allocation`](system.md#subordinate_allocation) | Return the allocation of `user` in the file `path`, or None without one. |
| [`validate`](manifest.md#validate) | Return `data` as the type `schema` if its keys match exactly. |
| [`write_executable`](testing.md#write_executable) | Write a fake program that a test runs, with mode 0755. |

## `host_engine.output`

Format the output of an adapter: the color decision, the palette and each line.

The functions return text, and the caller prints it. The module needs only the standard library, but `color_depth` loads `rich` for a terminal. `STYLES` holds the style of each change kind.

| Name | Description |
| --- | --- |
| [`RESET`](output.md#reset) | A constant. |
| [`STYLES`](output.md#styles) | A constant. |
| [`ColorDepth`](output.md#colordepth) | The number of colors that a stream shows. The values compare as numbers. |
| [`Style`](output.md#style) | The meaning of a style, with its SGR parameters. |
| [`color_depth`](output.md#color_depth) | Return how many colors `stream` shows. |
| [`converged_line`](output.md#converged_line) | Return the line with the counts of the phase `label`. |
| [`decorated`](output.md#decorated) | Return whether `stream` takes colors and a progress display. |
| [`plan_line`](output.md#plan_line) | Return the line of a planned change: the marker `kind` and `text` in one style. |
| [`result_line`](output.md#result_line) | Return a result line: `words` in the plan style of `kind`, then `rest` without a style. |
| [`styled`](output.md#styled) | Return `text` in the SGR style `style` if `color` is set, or else unchanged. |

## `host_engine.resources`

Converge and withdraw typed resources: files, units, routes and prepared assets.

An adapter gets the resources that Nix declares. It converges them, records what it changed, and withdraws what the declaration no longer holds.

| Name | Description |
| --- | --- |
| [`Assets`](resources.schema.md#assets) | What an operator prepares. The owner only verifies it. |
| [`Check`](resources.schema.md#check) | An address that must answer after the units start. `name` names it in messages. |
| [`EtcEntry`](resources.schema.md#etcentry) | One file or symlink below `/etc`. |
| [`FileState`](resources.store.md#filestate) | A type alias. |
| [`GroupAdapter`](resources.group.md#groupadapter) | The phases of one group of resources that Nix describes in one manifest. |
| [`GroupRequest`](resources.schema.md#grouprequest) | The manifest of a `GroupAdapter`: `Resources` with these keys. |
| [`Owner`](resources.receipts.md#owner) | The project that owns the records, with the paths and names that it gives them. |
| [`Receipt`](resources.receipts.md#receipt) | What an owner changed on the host, for one adapter. |
| [`Resources`](resources.schema.md#resources) | The files and units of one manifest. |
| [`Route`](resources.schema.md#route) | A Tailscale Serve route from the HTTPS `port` of the tailnet to the local address `target`. |
| [`UnitEntry`](resources.schema.md#unitentry) | One enabled unit. A unit that has only a drop-in is listed if it has triggers. |
| [`Units`](resources.units.md#units) | The files and units of one receipt, for an adapter with phases of its own. |
| [`file_key`](resources.receipts.md#file_key) | Return the record key of the entry `name` below `/etc`. |
| [`named_units`](resources.etc.md#named_units) | Return the units that the lines `<key>=` of the unit file `text` name. |
| [`run_group`](resources.group.md#run_group) | Run one phase of a group from the command line. Return its exit status. |
| [`upgrade_action`](resources.store.md#upgrade_action) | Return the pending action that restarts `unit` after an upgrade of its package. |

## `host_engine.resources.testing`

A fake host for the tests of a group: systemd, Tailscale Serve, curl and pacman.

| Name | Description |
| --- | --- |
| [`Host`](resources.testing.md#host) | A `FakeNative` that acts as the host below `root`. |
| [`Machine`](resources.testing.md#machine) | A temporary host with the prepared assets of `manifest`, and the phases of its group. |
