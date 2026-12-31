<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.systemd`

Read and change systemd units through `systemctl`.

Import from `host_engine`. [All public names](api.md).

## `Systemd`

```python
class Systemd:
    def __init__(self, native: Native, user: bool = False)
```

Units of the system manager, or of the user manager if `user` is set.

Each method runs `systemctl` through `native`. It raises `Conflict` if the command cannot start or reaches the timeout. Each method other than `is_active` and `is_enabled` also raises it if the command fails.

### `Systemd.show`

```python
def show(self, unit: str, properties: Sequence[str] | None = None) -> dict[str, str]
```

Return the `properties` of a unit from `systemctl show`, or all of them.

A unit that does not exist is no failure. Its `LoadState` is `not-found`.

### `Systemd.ready_unit`

```python
def ready_unit(self, unit: str) -> dict[str, str]
```

Return the `LoadState`, `ActiveState` and `UnitFileState` of a unit.

Raise `Conflict` if the unit is not loaded or is masked.

### `Systemd.is_active`

```python
def is_active(self, unit: str) -> bool
```

Return whether the unit is active.

### `Systemd.is_enabled`

```python
def is_enabled(self, unit: str) -> bool
```

Return whether `systemctl is-enabled` accepts the unit, which includes a static one.

### `Systemd.enable`

```python
def enable(self, unit: str, now: bool = False) -> None
```

Enable the unit. With `now`, also start it.

### `Systemd.disable`

```python
def disable(self, unit: str, now: bool = False) -> None
```

Disable the unit. With `now`, also stop it.

### `Systemd.start`

```python
def start(self, unit: str) -> None
```

Start the unit.

### `Systemd.stop`

```python
def stop(self, unit: str) -> None
```

Stop the unit.

### `Systemd.restart`

```python
def restart(self, unit: str) -> None
```

Restart the unit.

### `Systemd.reload`

```python
def reload(self, unit: str) -> None
```

Make the unit load its configuration again, without a restart.

### `Systemd.daemon_reload`

```python
def daemon_reload(self) -> None
```

Make systemd read the unit files again.
