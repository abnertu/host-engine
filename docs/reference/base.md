<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.base`

The base class of each adapter: manifest access, plan lines, unit and file changes.

Import from `host_engine`. [All public names](api.md).

## `BaseAdapter`

```python
class BaseAdapter[M: Mapping[str, Any] = dict[str, Any]]:
    pending_template: ClassVar[str | None] = None

    def __init__(
        self,
        desired: M,
        root: Path | str = Path("/"),
        native: Native | None = None,
        files: Files | None = None,
        context: AdapterContext | None = None,
    )
```

Base for adapters that converge native state toward a manifest of type `M`.

A subclass overrides `plan` and `converge`, and `preflight` if it has prerequisites. The constructor sets these attributes:

- `desired`: the manifest.
- `root`: the directory that stands for `/`, for tests. If you also pass `files`, give both the same root.
- `context`: how the operator invoked the adapter.
- `files`: the file operations below `root`. Without `files`, they write as root.
- `native`: the command runner. Without `native`, the context makes it.
- `systemd`: the systemd operations through `native`.
- `updates`: the number of files that `write` changed.
- `actions`: the number of unit changes that `converge_unit` made. A subclass adds its own.

`pending_template` is the host path of the pending markers. It must contain `{action}`. A subclass that calls `write` sets it. A template that `files` already has wins.

### `BaseAdapter.native`

```python
@property
def native(self) -> Native

@native.setter
def native(self, value: Native) -> None
```

The command runner. An assignment also makes `systemd` use the new runner.

### `BaseAdapter.run`

```python
def run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]
```

Run a native command through the runner of this adapter.

Raise `Conflict` as `Native.run` does.

### `BaseAdapter.result`

```python
def result(self, kind: str, words: str, rest: str = "") -> None
```

Print a result line, in the color of the invocation.

`words` has the plan style of `kind`, and `rest` has none. Use `+` for an applied change and `-` for what the operator must know or do.

### `BaseAdapter.converged`

```python
def converged(self, label: str, updates: int) -> None
```

Print the counts of the phase `label`: `updates` files and `self.actions`.

### `BaseAdapter.unit`

```python
def unit(self, name: str) -> dict[str, str]
```

Return the `LoadState`, `ActiveState` and `UnitFileState` of unit `name`.

Raise `Conflict` if `systemctl show` fails. A unit that does not exist is no failure.

### `BaseAdapter.ready_unit`

```python
def ready_unit(self, name: str) -> dict[str, str]
```

Return the state of unit `name`, as `unit` does.

Raise `Conflict` if the unit is not loaded or is masked.

### `BaseAdapter.converge_unit`

```python
def converge_unit(
    self,
    name: str,
    *,
    restart: bool = False,
    before_change: Callable[[], None] | None = None,
) -> None
```

Enable and start a loaded unit, and restart it if `restart` is set.

It changes only what differs, and adds each change to `actions`. `before_change` runs before each change, so a caller can record a pending marker.

Raise `Conflict` if the unit is missing or masked, if `systemctl` fails, or if the unit does not end enabled and active.

### `BaseAdapter.plan`

```python
def plan(self) -> list[Change]
```

Return what `converge` would change. An adapter overrides this.

### `BaseAdapter.plan_file`

```python
def plan_file(self, name: str, text: str) -> Change
```

Compare the file `name` with its declared text, the owner of `files` and mode 0644.

The result is `+` for a missing file, `~` for a different one and `=` for a match. Raise `Conflict` as `Files.read` does.

### `BaseAdapter.plan_unit`

```python
def plan_unit(self, name: str) -> list[Change]
```

Return the changes that `converge_unit` would make without `restart`.

Raise `Conflict` as `ready_unit` does.

### `BaseAdapter.path_str`

```python
def path_str(self, key: str, default: str | None = None) -> str
```

Return the host path that the manifest declares under `key`.

If the manifest has a `paths` object, the key is read only there. Otherwise it is read at the top level. `default` applies if the key is absent.

Raise `Conflict` unless the value is an absolute path without `..`.

### `BaseAdapter.path`

```python
def path(self, key: str, default: str | None = None) -> Path
```

Return the path of `path_str` below `root`. Raise `Conflict` as `path_str` does.

### `BaseAdapter.write`

```python
def write(self, path: str | Path, text: str, action: str, mode: int = 0o644) -> bool
```

Replace the host path `path` with `text` if it differs. Return whether it changed.

The pending marker of `action` is recorded before the write. It stays until the adapter calls `files.clear(action)`. A change adds 1 to `updates`.

Raise `Conflict` if the file differs and `pending_template` is not set, or as `Files.write` does.

### `BaseAdapter.preflight`

```python
def preflight(self) -> bool | None
```

Check prerequisites without a change. An adapter overrides this.

Return `False` if an optional adapter is not ready.

### `BaseAdapter.converge`

```python
def converge(self) -> None
```

Make the host match the manifest. An adapter overrides this.
