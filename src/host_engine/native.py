"""Run host commands with complete, redacted diagnostics."""

from __future__ import annotations

import copy
import os
import shlex
import subprocess
import sys
from collections.abc import Iterable, Sequence
from typing import Self, TextIO

from .exceptions import Conflict

COMMAND_DIRECTORY = "/usr/bin/"
COMMAND_ENVIRONMENT = {"PATH": "/usr/bin", "LC_ALL": "C"}
REDACTED = "<redacted>"
DEFAULT_TIMEOUT = 300
"""Seconds a native command may run before it is killed."""


class Native:
    """Run commands of `/usr/bin` and capture their output.

    - `verbose`: print each command and its output.
    - `timeout`: the limit of each command in seconds.
    - `redact`: the secret values to hide.

    Each diagnostic, printed or raised, shows `<redacted>` in place of a
    secret. The result that `run` returns is not redacted.

    Raise `ValueError` if a value of `redact` is empty.
    """

    def __init__(
        self,
        *,
        verbose: bool = False,
        timeout: int = DEFAULT_TIMEOUT,
        redact: Sequence[str] = (),
    ):
        if any(not value for value in redact):
            raise ValueError("redacted values must be non-empty")

        self.verbose = verbose
        self.timeout = timeout
        self._secrets = _longest_first(redact)

    def redacting(self, *values: str) -> Self:
        """Return a copy of this runner that also redacts `values`. Empty
        values are ignored.

        Assign the copy to `BaseAdapter.native`. The `systemd` of the adapter
        then uses it too.
        """
        runner = copy.copy(self)
        runner._secrets = _longest_first([*self._secrets, *filter(None, values)])

        return runner

    def redact(self, text: str) -> str:
        """Return `text` with `<redacted>` in place of each secret."""
        for secret in self._secrets:
            text = text.replace(secret, REDACTED)

        return text

    def available(self, command: str) -> bool:
        """Return whether `/usr/bin/<command>` exists and is executable."""
        return os.access(COMMAND_DIRECTORY + command, os.X_OK)

    def run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        """Run `/usr/bin/<args[0]>` with the other arguments. Return the
        captured result.

        The command runs in `/`. Its environment holds only `PATH=/usr/bin` and
        `LC_ALL=C`.

        Raise `Conflict` if the command cannot start or reaches the timeout. If
        `check` is set, also raise it for an exit status other than 0. The
        message holds the command and both output streams. A verbose runner
        prints the streams instead.

        Raise `ValueError` without an argument.
        """
        if not args:
            raise ValueError("native command is required")

        argv = [COMMAND_DIRECTORY + args[0], *args[1:]]
        command = self._command_line(argv)
        if self.verbose:
            self._print(sys.stderr, f"+ {command}")

        try:
            result = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                env=COMMAND_ENVIRONMENT,
                cwd="/",
            )
        except subprocess.TimeoutExpired as error:
            stdout, stderr = _text(error.stdout), _text(error.stderr)
            if self.verbose:
                self._emit(stdout, stderr)

            summary = f"native command timed out after {self.timeout}s"

            raise self._failure(summary, command, stdout, stderr) from None
        except OSError as error:
            reason = f"{type(error).__name__}: {error}"
            message = f"native command could not start: {command}: {reason}"

            raise Conflict(self.redact(message)) from None

        if self.verbose:
            self._emit(result.stdout, result.stderr)

        if check and result.returncode:
            summary = f"native command failed with exit {result.returncode}"
            raise self._failure(summary, command, result.stdout, result.stderr)

        return result

    def _command_line(self, argv: Iterable[str]) -> str:
        # Redact each argument before quoting: quoting can rewrite a secret.
        return shlex.join(self.redact(argument) for argument in argv)

    def _print(self, stream: TextIO, text: str) -> None:
        text = self.redact(text)
        stream.write(text)
        if not text.endswith("\n"):
            stream.write("\n")

        stream.flush()

    def _emit(self, stdout: str, stderr: str) -> None:
        if stdout:
            self._print(sys.stdout, stdout)

        if stderr:
            self._print(sys.stderr, stderr)

    def _failure(
        self, summary: str, command: str, stdout: str, stderr: str
    ) -> Conflict:
        details = [f"{summary}: {command}"]
        # Verbose operation has already printed both streams.
        if not self.verbose:
            details += [_section("stdout", stdout), _section("stderr", stderr)]

        return Conflict(self.redact("\n".join(details)))


def _longest_first(values: Iterable[str]) -> tuple[str, ...]:
    # A secret that contains another must be replaced before it.
    return tuple(sorted(set(values), key=len, reverse=True))


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""

    if isinstance(value, bytes):
        return value.decode(errors="replace")

    return value


def _section(name: str, value: str) -> str:
    return f"{name}:\n{value}" if value else f"{name}: <empty>"
