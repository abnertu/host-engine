"""Test an adapter without a host command.

To test the diagnostics of a real command, use `Native` and patch
`subprocess.run`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .native import COMMAND_DIRECTORY, Native


class FakeProcess(subprocess.CompletedProcess[str]):
    """The result of a fake command: its output and its exit status."""

    def __init__(self, stdout: str = "", stderr: str = "", returncode: int = 0):
        super().__init__(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class FakeNative(Native):
    """A `Native` that runs no command. It records each one and returns a
    prepared result.

    - `available_commands`: the commands that exist. Without any, each command
      exists.
    - `responses`: the result by the tuple of all arguments, such as
      `("systemctl", "daemon-reload")`. A string is the output of a successful
      command.

    `calls` holds the arguments of each command in order. A copy from
    `redacting` adds to the same list. A command without a response succeeds
    without output.
    """

    def __init__(
        self,
        available_commands: set[str] | list[str] | None = None,
        responses: dict[tuple[str, ...], FakeProcess | str] | None = None,
    ):
        super().__init__()
        self.calls: list[tuple[str, ...]] = []
        self.available_commands = set(available_commands or [])
        self.responses: dict[tuple[str, ...], FakeProcess] = {}
        if responses:
            for k, v in responses.items():
                if isinstance(v, str):
                    self.responses[k] = FakeProcess(stdout=v)
                else:
                    self.responses[k] = v

    def available(self, command: str) -> bool:
        """Return whether `command` is in `available_commands`, or True if that
        is empty.
        """
        if not self.available_commands:
            return True

        return command in self.available_commands

    def run(self, *argv: str, check: bool = True) -> FakeProcess:
        """Record the command and return its response.

        It takes the same arguments as `Native.run`. If `check` is set, a
        response with an exit status other than 0 raises `Conflict`, with the
        same redacted message. Use `check=False` to read a failed response.
        """
        if not argv:
            raise ValueError("native command is required")

        self.calls.append(argv)
        cmd = tuple(argv)
        res = self.responses.get(cmd, FakeProcess())
        if check and res.returncode != 0:
            if self.verbose:
                self._emit(res.stdout, res.stderr)

            raise self._failure(
                f"native command failed with exit {res.returncode}",
                self._command_line([COMMAND_DIRECTORY + argv[0], *argv[1:]]),
                res.stdout,
                res.stderr,
            )

        return res


def write_executable(path: Path, text: str) -> None:
    """Write a fake program that a test runs, with mode 0755.

    `text` starts with the `#!` line of its interpreter. An existing file is
    replaced, and a missing parent directory raises `FileNotFoundError`.
    """
    path.write_text(text)
    path.chmod(0o755)
