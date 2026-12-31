"""How the operator invoked an adapter."""

from __future__ import annotations

from dataclasses import dataclass

from .native import DEFAULT_TIMEOUT, Native


@dataclass(frozen=True)
class AdapterContext:
    """The settings of one invocation.

    - `verbose`: print each native command and its output, and each unchanged
      resource of a plan.
    - `color`: use terminal colors in the output of the adapter.
    """

    verbose: bool = False
    color: bool = False

    def native(self, *, timeout: int = DEFAULT_TIMEOUT) -> Native:
        """Return a command runner with the verbosity of this invocation.

        `timeout` is the limit of each command in seconds.
        """
        return Native(verbose=self.verbose, timeout=timeout)
