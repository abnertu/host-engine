<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.testing`

A fake host for the tests of a group: systemd, Tailscale Serve, curl and pacman.

Import from `host_engine.resources.testing`. [All public names](api.md).

## `Host`

```python
class Host(FakeNative):
    def __init__(self, root: Path, reads: dict[str, list[str]])
```

A `FakeNative` that acts as the host below `root`.

A unit loads files as in systemd: its unit file at `daemon-reload`, and the files that `reads` lists when it starts or reloads. Another command needs a method with its name in a subclass, with `_` for `-`.

A test can read and set these attributes:

- `enabled`: the enabled units.
- `running`: the texts that each running unit loaded, its unit file first.
- `loaded`: the unit files that systemd knows.
- `starts`: how many times each unit started.
- `absent`: the units that systemd does not find.
- `broken`: the units that do not become active.
- `accepting`: the sockets with `Accept=yes`.
- `triggers`: the services that each socket starts.
- `serve`: the target of each Tailscale Serve port.
- `other_serve`: other parts of the Serve status, such as a route of a service.
- `tailscale_down`: whether Tailscale fails.
- `silent`: the addresses that do not answer curl.
- `owners`: the pacman package that owns each path.
- `versions`: the version of each package. The default is 1.0.
- `missing`: the packages that are not installed.
- `virtual`: the packages that another package provides.

It inherits the members of [`FakeNative`](testing.md#fakenative).

### `Host.text`

```python
def text(self, name: str) -> str | None
```

Return the text of the host path `name`, or None if it does not exist.

### `Host.files`

```python
def files(self, unit: str) -> list[str | None]
```

Return the texts of the files that `unit` reads.

### `Host.run`

```python
def run(self, *args: str, check: bool = True, **kwargs: object) -> FakeProcess
```

Record the command and run the method with its name.

Raise `Conflict` if the command fails and `check` is set. Other keyword arguments are ignored.

### `Host.systemctl`

```python
def systemctl(self, *args: str) -> tuple[int, str]
```

Act as `systemctl`. Return the exit status and the output.

### `Host.refuses_restart`

```python
def refuses_restart(self, name: str) -> bool
```

Return whether systemd refuses to restart `name`: a socket with `Accept=no` whose service runs.

### `Host.start`

```python
def start(self, name: str) -> None
```

Start a unit. If it is in `broken`, start the units that its `OnFailure=` names.

### `Host.query`

```python
def query(self, verb: str, name: str) -> tuple[int, str]
```

Answer the `systemctl` verbs `show`, `is-enabled` and `is-active` for a unit.

### `Host.tailscale`

```python
def tailscale(self, _serve: str, *args: str) -> tuple[int, str]
```

Act as `tailscale serve`. Return the exit status and the output.

### `Host.curl`

```python
def curl(self, *args: str) -> tuple[int, str]
```

Act as curl. Return 22 for an address in `silent`, or else 0.

### `Host.pacman`

```python
def pacman(self, query: str, *args: str) -> tuple[int, str]
```

Act as `pacman` for one query: `-Qqo`, `-T` or `-Q`.

## `Machine`

```python
class Machine:
    def __init__(
        self,
        kind: type[GroupAdapter],
        root: Path,
        manifest: Mapping[str, Any],
        reads: dict[str, list[str]],
    )
```

A temporary host with the prepared assets of `manifest`, and the phases of its group.

- `kind`: the adapter class of the consumer, which sets `owner`.
- `root`: an empty directory.
- `manifest`: the manifest of the group, with `assets`.
- `reads`: the files that each unit reads, as in `Host`.

The attribute `host` is the `Host`. `context` is the context of each adapter.

### `Machine.prepare`

```python
def prepare(self, name: str, text: str) -> Path
```

Write the host path `name` with `text`, as an operator does. Return its real path.

### `Machine.adapter`

```python
def adapter(self, manifest: Mapping[str, Any]) -> GroupAdapter
```

Return a new adapter for `manifest` on this host.

### `Machine.deploy`

```python
def deploy(self, manifest: Mapping[str, Any]) -> bool
```

Run the phases of one deployment. Return False if the group is not ready.

They are `preflight`, `withdraw` and, if the manifest has units, `converge`. Each phase gets a new adapter, as on a real host.

### `Machine.uninstall`

```python
def uninstall(self, manifest: Mapping[str, Any]) -> None
```

Run `purgecheck` and `purge`.

### `Machine.native_state`

```python
def native_state(self) -> dict[str, Any]
```

Return what the host holds and runs, without the records of the owner.

Compare two results to prove that a second run or a withdrawal changes nothing else.
