<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.exceptions`

The errors that stop an adapter.

Import from `host_engine`. [All public names](api.md).

## `Conflict`

```python
class Conflict(Exception)
```

A state that needs a decision of the operator. The deployment stops.

`run_adapter_cli` maps it to exit status 1. The message names the path, unit, command or key. It must never hold a secret, such as a value of an environment-style file. `Native` redacts the command output in its messages.

## `NotReady`

```python
class NotReady(Exception)
```

The operator never completed the preparation of an optional adapter.

`run_adapter_cli` maps it to exit status 20.
