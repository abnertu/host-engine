# API

Import each public name from the package `host_engine`. The [README](../README.md) shows a complete adapter. The [API reference](reference/api.md) lists each name by module.

## Errors

An error that needs an operator decision raises `Conflict`.
An optional feature without completed preparation raises `NotReady`.
`run_adapter_cli` maps `Conflict` to exit status 1 and `NotReady` to exit status 20.

## Pending markers

A pending marker records that an action started, so a later run can finish it after a failure.

- Set `pending_template` on the adapter class. It is a host path that contains `{action}`.
- `BaseAdapter.write(path, text, action)` records the marker of `action` before it replaces the file.
- `files.pending(action)` reports whether the marker exists.
- Call `files.clear(action)` after the action ends.

## Resources

`host_engine.resources` converges a group of typed resources that Nix describes as JSON. Import its names from that package, not from its modules.

- Subclass `GroupAdapter` and set `owner`. `run_group` runs the class from the command line.
- `Owner` names the project: its state directory, its name in messages, the command that drops a record, its file name marker and its session units. No field has a default, and a wrong value raises `Conflict`.
- Use one state directory for each owner. All adapters of the owner share it.
- An adapter with phases of its own subclasses `Units`. It sets `owner` and `receipt_name`.
- The adapter with the receipt name `core` has no marker prefix. A group hands a unit that `core` declares over to it.
- The host needs pacman, which names the package of a file or a unit.
- A receipt below the state directory records each change. An intent lets the next run complete an interrupted change.
- A withdrawn file that changed stops the run. The message names the command that drops its record.

## Output

`host_engine.output` returns text, and the caller prints it.

- `decorated(stream)` decides whether a stream takes colors.
- `plan_line`, `result_line` and `converged_line` format the lines of a deployment.
- `BaseAdapter.result` and `BaseAdapter.converged` print the last two in the color of the invocation.

## Subordinate ID ranges

`inspect_subordinate_range(path, user, desired)` reports whether one public sub-ID allocation matches without changing files.
`ensure_subordinate_range` uses the same validation before writing.
`subordinate_allocation(path, user)` returns the account's one allocation, or None, without changing files.
`remove_subordinate_range(path, user, desired)` removes the matching allocation and returns whether the file changed.
It refuses a drifted allocation. Removing the last allocation leaves an empty file.
Pass known numeric owner IDs through `aliases=("1001",)` to all four helpers.
All four helpers treat the named owner and those explicit aliases as one account.
A healthy numeric allocation keeps its original owner field.
All four helpers reject unsafe paths, malformed ranges, overlapping allocations, and multiple allocations for the managed account.
`ensure_subordinate_range` and `inspect_subordinate_range` also reject a desired range that overlaps another account.
Disjoint allocations for other accounts remain valid.
Ranges use canonical decimal positive IDs and counts, ending at or below 4,294,967,294.
Allocation records contain fewer than 1,024 UTF-8 bytes before LF.

## Testing adapters

`FakeNative` records commands and returns configured `FakeProcess` responses without executing native commands.
Its `run` method accepts positional command arguments and the keyword `check`.
Checked failures raise `Conflict` with redacted command output.
Use `check=False` to inspect a failed response.
Test real subprocess diagnostics with `Native` and a patched `subprocess.run`.

`host_engine.resources.testing` has a fake host for a group of resources.
`Host` acts as systemd, Tailscale Serve, curl and pacman.
`Machine(kind, root, manifest, reads)` runs the phases of the adapter class `kind` on a temporary root.

When upgrading from 0.7.x, update adapter tests for the fake's API.
Remove the previously ignored `env`, `timeout`, and other keyword arguments from fake calls.
Replace `allow_failure=True` with `check=False`.
Catch `Conflict` instead of `CalledProcessError` for checked fake failures.

## Ownership

host-engine does the mechanics: safe file replacement, command execution, diagnostics, plan output and the CLI phases.

The adapter that uses it owns all policy:

- each host path, marker name, drop-in name and lock path. `resources` knows only the paths that each host with systemd and Nix has;
- the desired content of each file;
- each secret value that `Native` must redact.
