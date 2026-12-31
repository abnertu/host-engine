<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.group`

Converge and withdraw one group of resources from the command line.

Import from `host_engine.resources`. [All public names](api.md).

## `GroupAdapter`

```python
class GroupAdapter(Routes, AssetChecks[Group]):
    def __init__(
        self,
        desired: Mapping[str, Any],
        files: Files | None = None,
        native: Native | None = None,
        context: AdapterContext | None = None,
    )
```

The phases of one group of resources that Nix describes in one manifest.

A subclass sets `owner`, and `run_group` runs it. The manifest is a `GroupRequest`. Its group name gives the receipt name `group-<name>` and the prefixes of the markers and records.

Beside `preflight`, `plan`, `converge` and `purge`, it has the phases `withdraw`, `purgecheck` and `forget`.

It inherits the members of [`Units`](resources.units.md#units).

### `GroupAdapter.unmanaged_hint`

```python
@property
def unmanaged_hint(self) -> str
```

What a message tells the operator to do about an unmanaged file.

The path of a group file is reserved, so no declaration can adopt it.

### `GroupAdapter.phases`

```python
@property
def phases(self) -> dict[str, Callable[[], None]]
```

The phases `withdraw`, `purgecheck` and `forget` with their methods.

### `GroupAdapter.forget`

```python
def forget(self) -> None
```

Drop the record that the manifest names under `forget`, with its saved original.

The resource stays on the host as it is, and the owner no longer manages it. Raise `Conflict` if the record does not exist.

### `GroupAdapter.recorded_before`

```python
def recorded_before(self) -> bool
```

Return whether an earlier run changed anything for this group.

### `GroupAdapter.preflight`

```python
def preflight(self) -> bool
```

Return whether the group is prepared. It changes nothing.

A group without assets needs no preparation. Raise `Conflict` for assets that do not match, and for a file or a route that belongs to another owner.

### `GroupAdapter.check_native`

```python
def check_native(self) -> None
```

Raise `Conflict` if a needed command or a packaged unit is missing.

### `GroupAdapter.purge_check`

```python
def purge_check(self) -> None
```

Raise `Conflict` if a recorded file changed. Run it before `purge`.

### `GroupAdapter.withdraw_undeclared`

```python
def withdraw_undeclared(self) -> None
```

Withdraw each resource that the group no longer declares.

Raise `Conflict` before the first withdrawal if a file changed since the owner wrote it.

### `GroupAdapter.purge`

```python
def purge(self) -> None
```

Withdraw each recorded resource. Prepared assets and packages stay.

Raise `Conflict` before the first withdrawal if a file changed since the owner wrote it.

### `GroupAdapter.withdraw_all`

```python
def withdraw_all(self, *, purge: bool) -> None
```

Withdraw routes, then units, then files: the opposite order of `converge`.

With `purge`, withdraw also what the group still declares. It does no check. Use `withdraw_undeclared` or `purge` instead.

### `GroupAdapter.hand_over`

```python
def hand_over(self, declared: set[str]) -> None
```

Leave the restart or reload of a withdrawn unit to core, if core now declares it.

Core writes its files later, so the unit must not restart without them. `declared` holds the units that the group still declares.

### `GroupAdapter.converge`

```python
def converge(self) -> None
```

Converge the files, the units and the routes, and wait until each check answers.

Raise `NotReady` if the preparation never completed. Raise `Conflict` if a resource belongs to another owner or does not converge.

### `GroupAdapter.await_answer`

```python
def await_answer(self, check: Check) -> None
```

Request the address of `check` until it answers.

A service can load for a while, so it tries several times. Raise `Conflict` after the last try.

### `GroupAdapter.plan`

```python
def plan(self) -> list[Change]
```

Return what `withdraw` and `converge` would change, without a change.

Raise as `preflight` does, and `NotReady` if the preparation never completed.

### `GroupAdapter.served`

```python
def served(self) -> set[Served] | None
```

Return the current routes, or None if Tailscale is missing or does not answer.

### `GroupAdapter.withdrawn_routes`

```python
def withdrawn_routes(self, *, purge: bool = False) -> list[str]
```

Return the keys of the recorded routes that the group no longer declares, or all on `purge`.

### `GroupAdapter.missing_routes`

```python
def missing_routes(self, served: set[Served]) -> list[Route]
```

Return the declared routes that `served` does not hold.

Raise `Conflict` if a route is missing and another owner already uses Tailscale Serve.

### `GroupAdapter.check_routes`

```python
def check_routes(self) -> None
```

Raise `Conflict` as `missing_routes` does. Without an answer of Tailscale, check nothing.

### `GroupAdapter.converge_routes`

```python
def converge_routes(self) -> None
```

Record and add each missing route.

Raise `Conflict` if Tailscale does not answer, or if another owner already uses Tailscale Serve.

### `GroupAdapter.serve`

```python
def serve(self, route: Route) -> None
```

Add one route and check that Tailscale serves it. Raise `Conflict` if it does not.

### `GroupAdapter.withdraw_routes`

```python
def withdraw_routes(self, *, purge: bool = False) -> None
```

Remove each route that the group no longer declares, or all on `purge`, with its record.

Raise `Conflict` if Tailscale does not answer. The message names the command that drops the record.

### `GroupAdapter.plan_routes`

```python
def plan_routes(self) -> list[Change]
```

Return the changes of the routes.

### `GroupAdapter.selected`

```python
def selected(self, assets: Assets) -> bool
```

Return whether the selector link exists, which means that the preparation completed.

Raise `Conflict` if the path holds anything other than the declared link.

### `GroupAdapter.check_assets`

```python
def check_assets(self, assets: Assets) -> None
```

Raise `Conflict` unless each prepared file exists and matches the declaration.

### `GroupAdapter.require_asset`

```python
def require_asset(self, name: str) -> None
```

Raise `Conflict` unless the host path `name` is a regular file.

### `GroupAdapter.check_stamp`

```python
def check_stamp(self, file: StampedFile) -> None
```

Raise `Conflict` unless the receipt of a prepared file matches it.

The receipt holds the declared lines, then the fingerprint of the file. It has the owner of `files` and mode 0644.

## `run_group`

```python
def run_group(adapter: type[GroupAdapter]) -> int
```

Run one phase of a group from the command line. Return its exit status.

`adapter` is the subclass that sets `owner`. The arguments and the exit status are those of `run_adapter_cli`, with `allow_skip`. The label of the manifest names the group in messages.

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

## `Served`

```python
type Served = tuple[int, str]
```

No module exports this type. A signature above names it.
