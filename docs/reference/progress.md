<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.progress`

Show the progress of tasks on a terminal, or as plain lines in a log.

This module loads `rich`. The package loads it on the first use of `Progress` or `Task`.

Import from `host_engine`. [All public names](api.md).

## `Look`

```python
@dataclass(frozen=True)
class Look:
    frames: tuple[str, ...]
    color: str
```

The look of the running row of a `Progress`.

- `frames`: the glyphs of the animation, each one cell wide. Each stays for 100 ms, counted from the start of the task.
- `color`: the color of the glyph, the bar and the count, as `#RRGGBB`. A terminal with 16 colors shows them in cyan.

A stream without UTF-8 and the Linux console get an ASCII animation in place of the frames. No frame, a frame of another width or another form of the color raises `ValueError`.

## `Progress`

```python
class Progress:
    def __init__(
        self,
        scope: str = "",
        verbose: bool = False,
        *,
        stream: IO[str] | None = None,
        look: Look | None = None,
    )
```

The display of sequential or nested tasks on one stream.

- `scope`: a label that the caller can read back. The display does not show it.
- `verbose`: print plain lines instead of the animation.
- `stream`: where to write. The default is stderr.
- `look`: the frames and the color of the running row. The default is the dots of `rich` in cyan.

`decorated` decides whether the stream gets the animation. Otherwise each start and end of a task prints one plain line.

Use it as a context manager, which calls `close` at the end. An error of the display turns it off. It never replaces the result of the work, and the display shows no text of an exception.

### `Progress.active`

```python
def active(self) -> Task | None
```

Return the innermost running task, or None.

### `Progress.refresh`

```python
def refresh(self) -> None
```

Draw the active task again. Without a running task, stop the display.

### `Progress.start`

```python
def start(
    self,
    label: str,
    total: int | None = None,
    *,
    transient: bool = False,
) -> Task
```

Start a task and return it. The caller must call `Task.finish`.

A `transient` task shows only the running row. It leaves no line, and a stream without the animation gets no line of it.

Prefer `task`, which finishes the task itself.

### `Progress.task`

```python
@contextmanager
def task(
    self,
    label: str,
    total: int | None = None,
    *,
    transient: bool = False,
) -> Generator[Task]
```

Run the `with` block as a task.

The task ends as `done`, or as `failed` if the block raises. The error passes through. `transient` is as in `start`.

### `Progress.finish_task`

```python
def finish_task(self, task: Task, status: str) -> None
```

Print the last line of `task`. `Task.finish` calls it, so call that instead.

### `Progress.suspend`

```python
def suspend(self) -> None
```

Hide the display until the matching `resume`. The calls can nest.

### `Progress.resume`

```python
def resume(self) -> None
```

End one `suspend`, and show the display again after the last one.

### `Progress.external_output`

```python
@contextmanager
def external_output(self)
```

Hide the display for the `with` block, and yield the stream.

A child process can then write to the terminal.

### `Progress.close`

```python
def close(self) -> None
```

End each running task as `failed`, and stop the display.

## `Task`

```python
@dataclass
class Task:
    label: str
    total: int | None = None
    completed: int = 0
    started: float = ...
    spinner: Spinner = ...
    transient: bool = False
```

One running task of a `Progress`. `Progress.task` and `Progress.start` make it.

- `label`: the text of the line.
- `total`: the number of steps, or None if it is not known.
- `completed`: the number of completed steps.
- `started`: the start on the monotonic clock.
- `spinner`: the animation of `rich`, for a row without a `Look`.
- `transient`: the task leaves no last line, and a stream without the animation gets no line of it.

### `Task.rename`

```python
def rename(self, label: str) -> None
```

Show `label` in the running row from now on.

A stream without the animation gets no line for it. A finished task ignores the call.

### `Task.update`

```python
def update(self, completed: int, total: int | None = None) -> None
```

Set the completed steps, and `total` if given.

A value below 0 or above the total is limited to that range. A finished task ignores the call.

### `Task.finish`

```python
def finish(self, status: str = "done") -> None
```

End the task and print its last line. Later calls do nothing. A transient task prints no line.

`status` is `done`, `skip` or `failed`. Any other value counts as `failed`.

### `Task.external_output`

```python
def external_output(self)
```

Hide the display for a `with` block, as `Progress.external_output` does.
