"""Show the progress of tasks on a terminal, or as plain lines in a log.

This module loads `rich`. The package loads it on the first use of `Progress`
or `Task`.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from types import TracebackType
from typing import IO, Literal

from rich.cells import cell_len
from rich.console import Console, ConsoleOptions, RenderableType, RenderResult
from rich.live import Live
from rich.progress_bar import ProgressBar
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from .output import ColorDepth, color_depth, decorated


def _clean(value: str) -> str:
    return "".join(
        " " if unicodedata.category(char).startswith("C") else char for char in value
    )


STATUS_STYLES = {"done": "green", "skip": "yellow", "failed": "red"}
STATUS_ICONS = {"done": "✓", "skip": "↷", "failed": "✗"}
STATUS_ASCII_ICONS = {"done": "+", "skip": "-", "failed": "!"}
COMPACT_WIDTH = 38
"""Below this width a task renders as one plain line."""
PROGRESS_BAR_WIDTH = 60
"""From this width a task with a total also shows a progress bar."""
FRAME_TIME = 0.1
"""The seconds that each frame of a `Look` stays."""
COLOR_SYSTEMS: dict[ColorDepth, Literal["standard", "256", "truecolor"] | None] = {
    ColorDepth.NONE: None,
    ColorDepth.BASIC: "standard",
    ColorDepth.EXTENDED: "256",
    ColorDepth.TRUECOLOR: "truecolor",
}


@dataclass(frozen=True)
class Look:
    """The look of the running row of a `Progress`.

    - `frames`: the glyphs of the animation, each one cell wide. Each stays for
      100 ms, counted from the start of the task.
    - `color`: the color of the glyph, the bar and the count, as `#RRGGBB`. A
      terminal with 16 colors shows them in cyan.

    A stream without UTF-8 and the Linux console get an ASCII animation in
    place of the frames. No frame, a frame of another width or another form of
    the color raises `ValueError`.
    """

    frames: tuple[str, ...]
    color: str

    def __post_init__(self) -> None:
        """Check the values."""
        if not self.frames:
            raise ValueError("a look needs a frame")

        for frame in self.frames:
            if cell_len(frame) != 1:
                raise ValueError(f"the frame {frame!r} is not one cell wide")

        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", self.color):
            raise ValueError(f"the color {self.color!r} is not #RRGGBB")


@dataclass
class _AsciiBar:
    """A bar that uses ASCII on each stream."""

    bar: ProgressBar

    def __rich_console__(
        self, console: Console, options: ConsoleOptions
    ) -> RenderResult:
        ascii_options = options.copy()
        ascii_options.encoding = "ascii"
        yield from console.render(self.bar, ascii_options)


@dataclass
class Task:
    """One running task of a `Progress`. `Progress.task` and `Progress.start`
    make it.

    - `label`: the text of the line.
    - `total`: the number of steps, or None if it is not known.
    - `completed`: the number of completed steps.
    - `started`: the start on the monotonic clock.
    - `spinner`: the animation of `rich`, for a row without a `Look`.
    - `transient`: the task leaves no last line, and a stream without the
      animation gets no line of it.
    """

    _owner: Progress
    label: str
    total: int | None = None
    completed: int = 0
    started: float = field(default_factory=time.monotonic)
    _finished: bool = False
    spinner: Spinner = field(default_factory=lambda: Spinner("dots", style="cyan"))
    transient: bool = False

    def rename(self, label: str) -> None:
        """Show `label` in the running row from now on.

        A stream without the animation gets no line for it. A finished task
        ignores the call.
        """
        if not self._finished:
            self.label = _clean(label)
            self._owner.refresh()

    def update(self, completed: int, total: int | None = None) -> None:
        """Set the completed steps, and `total` if given.

        A value below 0 or above the total is limited to that range. A finished
        task ignores the call.
        """
        if self._finished:
            return

        if total is not None:
            self.total = max(0, total)

        self.completed = max(0, completed)
        if self.total is not None:
            self.completed = min(self.completed, self.total)

        self._owner.refresh()

    def finish(self, status: str = "done") -> None:
        """End the task and print its last line. Later calls do nothing. A
        transient task prints no line.

        `status` is `done`, `skip` or `failed`. Any other value counts as
        `failed`.
        """
        if not self._finished:
            self._finished = True
            self._owner.finish_task(self, status)

    def external_output(self):
        """Hide the display for a `with` block, as `Progress.external_output`
        does.
        """
        return self._owner.external_output()


class Progress:
    """The display of sequential or nested tasks on one stream.

    - `scope`: a label that the caller can read back. The display does not show
      it.
    - `verbose`: print plain lines instead of the animation.
    - `stream`: where to write. The default is stderr.
    - `look`: the frames and the color of the running row. The default is the
      dots of `rich` in cyan.

    `decorated` decides whether the stream gets the animation. Otherwise each
    start and end of a task prints one plain line.

    Use it as a context manager, which calls `close` at the end. An error of
    the display turns it off. It never replaces the result of the work, and the
    display shows no text of an exception.
    """

    def __init__(
        self,
        scope: str = "",
        verbose: bool = False,
        *,
        stream: IO[str] | None = None,
        look: Look | None = None,
    ):
        self.scope = _clean(scope)
        self.stream = stream if stream is not None else sys.stderr
        self._tasks: list[Task] = []
        self._live: Live | None = None
        self._suspended = 0
        self._disabled = False
        self._closed = False
        depth = ColorDepth.NONE
        try:
            self._animated = decorated(self.stream, verbose=verbose)
            depth = color_depth(self.stream, verbose=verbose)
        except Exception:
            self._animated = False
            self._disabled = True

        # The font of the Linux console has no glyph for the animation, the bar
        # and the end states.
        self._unicode = (
            "utf" in (getattr(self.stream, "encoding", "") or "").lower()
            and os.environ.get("TERM") != "linux"
        )
        self._frames = look.frames if look and self._unicode else ()
        deep = depth >= ColorDepth.EXTENDED
        self._running_color = look.color if look and deep else "cyan"
        self._console = Console(
            file=self.stream,
            force_terminal=self._animated,
            color_system=COLOR_SYSTEMS[depth],
            no_color=not self._animated,
            highlight=False,
            markup=False,
        )

    def __enter__(self) -> Progress:
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        _error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.close()

    def _safe(self, operation: Callable[[], object]) -> None:
        if self._disabled:
            return

        try:
            operation()
        except Exception:
            self._disabled = True
            # Stop Rich's refresh thread even if the stream stopped accepting
            # writes. No exception details or task payloads are diagnostic data.
            live, self._live = self._live, None
            if live is not None:
                with contextlib.suppress(Exception):
                    live.stop()

    def active(self) -> Task | None:
        """Return the innermost running task, or None."""
        return self._tasks[-1] if self._tasks else None

    def _row(
        self, task: Task | None = None, status: str | None = None
    ) -> RenderableType:
        current = task or self.active()
        if current is None:
            return Text("")

        width = max(1, self._console.width - 1)
        elapsed = f"{max(0.0, time.monotonic() - current.started):.1f}s"
        label = Text(current.label, style=STATUS_STYLES.get(status or "", "bold"))
        if width < COMPACT_WIDTH:
            return self._compact_row(current, label, elapsed, status, width)

        return self._table_row(current, label, elapsed, status, width)

    def _icons(self) -> dict[str, str]:
        return STATUS_ICONS if self._unicode else STATUS_ASCII_ICONS

    def _frame(self, task: Task) -> Text:
        # The time picks the frame, so a redraw never skips or repeats one.
        elapsed = max(0.0, time.monotonic() - task.started)
        frame = self._frames[int(elapsed / FRAME_TIME) % len(self._frames)]

        return Text(frame, style=self._running_color)

    def _compact_row(
        self, task: Task, label: Text, elapsed: str, status: str | None, width: int
    ) -> Text:
        running = Text("·" if self._unicode else "*")
        if self._frames:
            running = self._frame(task)

        line = Text(self._icons()[status]) if status else running
        line = Text.assemble(line, " ", label)
        line.append(f"  {elapsed}", style="dim")
        line.truncate(width, overflow="ellipsis" if self._unicode else "crop")

        return line

    def _table_row(
        self, task: Task, label: Text, elapsed: str, status: str | None, width: int
    ) -> Table:
        show_bar = (
            status is None and task.total is not None and width >= PROGRESS_BAR_WIDTH
        )
        table = Table.grid(expand=True, padding=(0, 1))
        table.width = width
        table.add_column(width=1)
        table.add_column(
            ratio=1, no_wrap=True, overflow="ellipsis" if self._unicode else "crop"
        )
        if show_bar:
            table.add_column(width=min(22, width // 4))
            table.add_column(justify="right", no_wrap=True)

        table.add_column(justify="right", no_wrap=True)
        icon: RenderableType = self._frame(task) if self._frames else task.spinner
        if status:
            icon = Text(self._icons()[status], style=STATUS_STYLES[status])

        cells: list[RenderableType] = [icon, label]
        if show_bar and task.total is not None:  # Repeated for type narrowing.
            cells += [
                self._bar(task, task.total),
                Text(f"{task.completed}/{task.total}", style=self._running_color),
            ]

        cells.append(Text(elapsed, style="dim"))
        table.add_row(*cells)

        return table

    def _bar(self, task: Task, total: int) -> RenderableType:
        bar = ProgressBar(
            total=max(1, total),
            completed=task.completed,
            style="grey23",
            complete_style=self._running_color,
            finished_style="green",
        )

        return bar if self._unicode else _AsciiBar(bar)

    def _stop(self) -> None:
        live, self._live = self._live, None
        if live is not None:
            live.stop()

    def refresh(self) -> None:
        """Draw the active task again. Without a running task, stop the
        display.
        """

        def render() -> None:
            if not self._animated or self._suspended or self._closed or not self._tasks:
                self._stop()
                return

            if self._live is None:
                self._live = Live(
                    console=self._console,
                    get_renderable=self._row,
                    refresh_per_second=10,
                    transient=True,
                    screen=False,
                    redirect_stdout=False,
                    redirect_stderr=False,
                )
                self._live.start(refresh=True)
            else:
                self._live.refresh()

        self._safe(render)

    def _plain(self, task: Task, status: str) -> None:
        # Logs retain the complete task label, without terminal-width wrapping.
        elapsed = max(0.0, time.monotonic() - task.started)
        self.stream.write(f"[{status}] {task.label} ({elapsed:.1f}s)\n")
        self.stream.flush()

    def start(
        self, label: str, total: int | None = None, *, transient: bool = False
    ) -> Task:
        """Start a task and return it. The caller must call `Task.finish`.

        A `transient` task shows only the running row. It leaves no line, and a
        stream without the animation gets no line of it.

        Prefer `task`, which finishes the task itself.
        """
        task = Task(
            self,
            _clean(label),
            max(0, total) if total is not None else None,
            transient=transient,
        )
        if not self._unicode:
            task.spinner = Spinner("line", style=self._running_color)

        self._tasks.append(task)
        if not self._animated and not transient:
            self._safe(lambda: self._plain(task, "start"))

        self.refresh()

        return task

    @contextmanager
    def task(
        self, label: str, total: int | None = None, *, transient: bool = False
    ) -> Generator[Task]:
        """Run the `with` block as a task.

        The task ends as `done`, or as `failed` if the block raises. The error
        passes through. `transient` is as in `start`.
        """
        task = self.start(label, total, transient=transient)
        try:
            yield task
        except BaseException:
            task.finish("failed")
            raise
        else:
            task.finish("done")

    def finish_task(self, task: Task, status: str) -> None:
        """Print the last line of `task`. `Task.finish` calls it, so call that
        instead.
        """
        status = status if status in {"done", "skip", "failed"} else "failed"
        self._safe(self._stop)
        if task in self._tasks:
            self._tasks.remove(task)

        if self._animated and not task.transient:
            self._safe(lambda: self._console.print(self._row(task, status)))
        elif not task.transient:
            self._safe(lambda: self._plain(task, status))

        self.refresh()

    def suspend(self) -> None:
        """Hide the display until the matching `resume`. The calls can nest."""
        self._suspended += 1
        self._safe(self._stop)

    def resume(self) -> None:
        """End one `suspend`, and show the display again after the last one."""
        self._suspended = max(0, self._suspended - 1)
        self.refresh()

    @contextmanager
    def external_output(self):
        """Hide the display for the `with` block, and yield the stream.

        A child process can then write to the terminal.
        """
        self.suspend()
        try:
            yield self.stream
        finally:
            self.resume()

    def close(self) -> None:
        """End each running task as `failed`, and stop the display."""
        self._closed = True
        for task in reversed(self._tasks.copy()):
            task.finish("failed")

        self._safe(self._stop)
