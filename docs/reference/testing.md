<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.testing`

Test an adapter without a host command.

To test the diagnostics of a real command, use `Native` and patch `subprocess.run`.

Import from `host_engine`. [All public names](api.md).

## `FakeNative`

```python
class FakeNative(Native):
    def __init__(
        self,
        available_commands: set[str] | list[str] | None = None,
        responses: dict[tuple[str, ...], FakeProcess | str] | None = None,
    )
```

A `Native` that runs no command. It records each one and returns a prepared result.

- `available_commands`: the commands that exist. Without any, each command exists.
- `responses`: the result by the tuple of all arguments, such as `("systemctl", "daemon-reload")`. A string is the output of a successful command.

`calls` holds the arguments of each command in order. A copy from `redacting` adds to the same list. A command without a response succeeds without output.

It inherits the members of [`Native`](native.md#native).

### `FakeNative.available`

```python
def available(self, command: str) -> bool
```

Return whether `command` is in `available_commands`, or True if that is empty.

### `FakeNative.run`

```python
def run(self, *argv: str, check: bool = True) -> FakeProcess
```

Record the command and return its response.

It takes the same arguments as `Native.run`. If `check` is set, a response with an exit status other than 0 raises `Conflict`, with the same redacted message. Use `check=False` to read a failed response.

## `FakeProcess`

```python
class FakeProcess(CompletedProcess[str]):
    def __init__(self, stdout: str = "", stderr: str = "", returncode: int = 0)
```

The result of a fake command: its output and its exit status.

## `write_executable`

```python
def write_executable(path: Path, text: str) -> None
```

Write a fake program that a test runs, with mode 0755.

`text` starts with the `#!` line of its interpreter. An existing file is replaced, and a missing parent directory raises `FileNotFoundError`.
