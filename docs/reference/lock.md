<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.lock`

Let only one process do an operation at a time.

Import from `host_engine`. [All public names](api.md).

## `operation_lock`

```python
@contextmanager
def operation_lock(
    path: Path | str,
    *,
    timeout: float | None = 0,
    label: str = "operation",
)
```

Hold an exclusive lock on the file `path` for the `with` block.

The file and its directories are created if they are missing. The file stays after the block. `label` names the operation in messages.

`timeout` is the time in seconds to wait for another process. With 0 or `None`, the lock is tried once.

Raise `Conflict` if another process still holds the lock. Also raise it if `path` is not a regular file, or if a process that is not root finds a file of another user. Raise `OSError` if `path` is a symlink.
