<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.cli`

The command line of an adapter: `ADAPTER MANIFEST PHASE [--verbose] [--color]`.

The phases are `preflight`, `plan` and `converge`. An adapter adds `purge` through `Purgeable`, and more phases through `ExtraPhases`.

`OPTIONAL_NOT_READY` is the exit status of an adapter whose preparation never completed.

Import from `host_engine`. [All public names](api.md).

## `OPTIONAL_NOT_READY`

```python
OPTIONAL_NOT_READY: int = 20
```

## `Adapter`

```python
class Adapter(Protocol)
```

The phases that each adapter has. `BaseAdapter` implements them.

### `Adapter.preflight`

```python
def preflight(self) -> bool | None
```

Check prerequisites. `False` means that an optional adapter is not ready.

### `Adapter.plan`

```python
def plan(self) -> list[Change]
```

Return what `converge` would change, without a change.

### `Adapter.converge`

```python
def converge(self) -> None
```

Make the host match the manifest.

## `ExtraPhases`

```python
class ExtraPhases(Protocol)
```

An adapter with phases beyond `preflight`, `plan`, `converge` and `purge`.

### `ExtraPhases.phases`

```python
@property
def phases(self) -> Mapping[str, Callable[[], None]]
```

The function of each extra phase by its name.

The command line accepts only a name that is a Python identifier.

## `Purgeable`

```python
class Purgeable(Protocol)
```

An adapter with the phase `purge`.

### `Purgeable.purge`

```python
def purge(self) -> None
```

Withdraw the state that the adapter manages.

## `run_adapter_cli`

```python
def run_adapter_cli(
    factory: AdapterFactory,
    name: str = "Adapter",
    *,
    allow_skip: bool = False,
    require_root: bool = True,
    argv: Sequence[str] | None = None,
) -> int
```

Run one phase from the command line. Return the exit status.

- `factory` makes the adapter from the manifest and the context.
- `name` is the name of the adapter in messages.
- `allow_skip` makes a `preflight` that returns `False` exit with 20.
- `require_root` stops a process that is not root.
- `argv` replaces the arguments of the process.

The exit status is one of these:

- 0: the phase completed.
- 1: the phase raised `Conflict`, `OSError`, `ValueError` or `KeyError`, or the plan holds a `!` line.
- 20: the phase raised `NotReady`, or `allow_skip` applies.

A diagnostic goes to stderr. During `plan`, a `Conflict` goes to stdout as a `!` line.

An error before the phase starts is raised, not returned as a status. Raise `Conflict` for a wrong command line, a process that is not root, a manifest that is not a JSON object, or an unknown phase. An unreadable manifest raises `OSError` or `ValueError`. An error of `factory` also passes through.

## `AdapterFactory`

```python
type AdapterFactory = Callable[[Mapping[str, object], AdapterContext], Adapter]
```

No module exports this type. A signature above names it.
