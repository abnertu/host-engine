<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.native`

Run host commands with complete, redacted diagnostics.

Import from `host_engine`. [All public names](api.md).

## `Native`

```python
class Native:
    def __init__(
        self,
        *,
        verbose: bool = False,
        timeout: int = 300,
        redact: Sequence[str] = (),
    )
```

Run commands of `/usr/bin` and capture their output.

- `verbose`: print each command and its output.
- `timeout`: the limit of each command in seconds.
- `redact`: the secret values to hide.

Each diagnostic, printed or raised, shows `<redacted>` in place of a secret. The result that `run` returns is not redacted.

Raise `ValueError` if a value of `redact` is empty.

### `Native.redacting`

```python
def redacting(self, *values: str) -> Self
```

Return a copy of this runner that also redacts `values`. Empty values are ignored.

Assign the copy to `BaseAdapter.native`. The `systemd` of the adapter then uses it too.

### `Native.redact`

```python
def redact(self, text: str) -> str
```

Return `text` with `<redacted>` in place of each secret.

### `Native.available`

```python
def available(self, command: str) -> bool
```

Return whether `/usr/bin/<command>` exists and is executable.

### `Native.run`

```python
def run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]
```

Run `/usr/bin/<args[0]>` with the other arguments. Return the captured result.

The command runs in `/`. Its environment holds only `PATH=/usr/bin` and `LC_ALL=C`.

Raise `Conflict` if the command cannot start or reaches the timeout. If `check` is set, also raise it for an exit status other than 0. The message holds the command and both output streams. A verbose runner prints the streams instead.

Raise `ValueError` without an argument.
