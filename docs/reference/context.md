<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.context`

How the operator invoked an adapter.

Import from `host_engine`. [All public names](api.md).

## `AdapterContext`

```python
@dataclass(frozen=True)
class AdapterContext:
    verbose: bool = False
    color: bool = False
```

The settings of one invocation.

- `verbose`: print each native command and its output, and each unchanged resource of a plan.
- `color`: use terminal colors in the output of the adapter.

### `AdapterContext.native`

```python
def native(self, *, timeout: int = 300) -> Native
```

Return a command runner with the verbosity of this invocation.

`timeout` is the limit of each command in seconds.
