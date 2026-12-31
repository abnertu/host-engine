"""The base class of each adapter: manifest access, plan lines, unit and file
changes.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, ClassVar, cast

from .context import AdapterContext
from .exceptions import Conflict
from .files import Files
from .native import Native
from .output import converged_line, result_line
from .plan import Change
from .systemd import UNIT_STATE, Systemd


class BaseAdapter[M: Mapping[str, Any] = dict[str, Any]]:
    """Base for adapters that converge native state toward a manifest of type
    `M`.

    A subclass overrides `plan` and `converge`, and `preflight` if it has
    prerequisites. The constructor sets these attributes:

    - `desired`: the manifest.
    - `root`: the directory that stands for `/`, for tests. If you also pass
      `files`, give both the same root.
    - `context`: how the operator invoked the adapter.
    - `files`: the file operations below `root`. Without `files`, they write as
      root.
    - `native`: the command runner. Without `native`, the context makes it.
    - `systemd`: the systemd operations through `native`.
    - `updates`: the number of files that `write` changed.
    - `actions`: the number of unit changes that `converge_unit` made. A
      subclass adds its own.

    `pending_template` is the host path of the pending markers. It must contain
    `{action}`. A subclass that calls `write` sets it. A template that `files`
    already has wins.
    """

    pending_template: ClassVar[str | None] = None

    def __init__(
        self,
        desired: M,
        root: Path | str = Path("/"),
        native: Native | None = None,
        files: Files | None = None,
        context: AdapterContext | None = None,
    ):
        self.desired = desired
        self.root = Path(root)
        self.context = context or AdapterContext()
        self.files = self._files(files)
        self.native = native or self.context.native()
        self.updates: int = 0
        self.actions: int = 0

    def _files(self, files: Files | None) -> Files:
        """The adapter's files, given this adapter's pending-marker template."""
        template = self.pending_template
        if files is None:
            return Files(self.root, pending_template=template)

        if files.pending_template is None and template is not None:
            return files.with_pending_template(template)

        return files

    @property
    def native(self) -> Native:
        """The command runner. An assignment also makes `systemd` use the new
        runner.
        """
        return self._native

    @native.setter
    def native(self, value: Native) -> None:
        self._native = value
        self.systemd = Systemd(value)

    def run(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        """Run a native command through the runner of this adapter.

        Raise `Conflict` as `Native.run` does.
        """
        return self.native.run(*args, check=check)

    def result(self, kind: str, words: str, rest: str = "") -> None:
        """Print a result line, in the color of the invocation.

        `words` has the plan style of `kind`, and `rest` has none. Use `+` for
        an applied change and `-` for what the operator must know or do.
        """
        print(result_line(kind, words, rest, color=self.context.color))

    def converged(self, label: str, updates: int) -> None:
        """Print the counts of the phase `label`: `updates` files and
        `self.actions`.
        """
        print(converged_line(label, updates, self.actions, color=self.context.color))

    def unit(self, name: str) -> dict[str, str]:
        """Return the `LoadState`, `ActiveState` and `UnitFileState` of unit
        `name`.

        Raise `Conflict` if `systemctl show` fails. A unit that does not exist
        is no failure.
        """
        return self.systemd.show(name, properties=UNIT_STATE)

    def ready_unit(self, name: str) -> dict[str, str]:
        """Return the state of unit `name`, as `unit` does.

        Raise `Conflict` if the unit is not loaded or is masked.
        """
        return self.systemd.ready_unit(name)

    def converge_unit(
        self,
        name: str,
        *,
        restart: bool = False,
        before_change: Callable[[], None] | None = None,
    ) -> None:
        """Enable and start a loaded unit, and restart it if `restart` is set.

        It changes only what differs, and adds each change to `actions`.
        `before_change` runs before each change, so a caller can record a
        pending marker.

        Raise `Conflict` if the unit is missing or masked, if `systemctl`
        fails, or if the unit does not end enabled and active.
        """
        state = self.ready_unit(name)
        if state.get("UnitFileState") != "enabled":
            if before_change is not None:
                before_change()

            self.systemd.enable(name)
            self.actions += 1

        if state.get("ActiveState") != "active" or restart:
            if before_change is not None:
                before_change()

            if restart:
                self.systemd.restart(name)
            else:
                self.systemd.start(name)

            self.actions += 1

        state = self.ready_unit(name)
        if (
            state.get("ActiveState") != "active"
            or state.get("UnitFileState") != "enabled"
        ):
            raise Conflict(f"required unit {name} did not become enabled and active")

    def plan(self) -> list[Change]:
        """Return what `converge` would change. An adapter overrides this."""
        return []

    def plan_file(self, name: str, text: str) -> Change:
        """Compare the file `name` with its declared text, the owner of `files`
        and mode 0644.

        The result is `+` for a missing file, `~` for a different one and `=`
        for a match. Raise `Conflict` as `Files.read` does.
        """
        if not self.files.path(name).exists():
            return Change("+", name)

        if self.files.read(name) != text:
            return Change("~", f"{name} (content differs)")

        if not self.files.matches(name, text):
            return Change("~", f"{name} (mode or owner differs)")

        return Change("=", name)

    def plan_unit(self, name: str) -> list[Change]:
        """Return the changes that `converge_unit` would make without
        `restart`.

        Raise `Conflict` as `ready_unit` does.
        """
        state = self.ready_unit(name)
        enabled = state.get("UnitFileState") == "enabled"
        active = state.get("ActiveState") == "active"
        changes: list[Change] = []
        if not enabled:
            changes.append(Change("~", f"enable {name}"))

        if not active:
            changes.append(Change("~", f"start {name}"))

        return changes or [Change("=", name)]

    def path_str(self, key: str, default: str | None = None) -> str:
        """Return the host path that the manifest declares under `key`.

        If the manifest has a `paths` object, the key is read only there.
        Otherwise it is read at the top level. `default` applies if the key is
        absent.

        Raise `Conflict` unless the value is an absolute path without `..`.
        """
        paths: object = self.desired.get("paths")
        if isinstance(paths, dict):
            value = cast("dict[str, object]", paths).get(key)
        else:
            value = self.desired.get(key)

        if value is None and default is not None:
            value = default

        if (
            not isinstance(value, str)
            or not value.startswith("/")
            or ".." in Path(value).parts
        ):
            raise Conflict(f"invalid manifest path for {key}")

        return value

    def path(self, key: str, default: str | None = None) -> Path:
        """Return the path of `path_str` below `root`. Raise `Conflict` as
        `path_str` does.
        """
        raw = self.path_str(key, default)

        return self.root / raw.lstrip("/")

    def write(
        self, path: str | Path, text: str, action: str, mode: int = 0o644
    ) -> bool:
        """Replace the host path `path` with `text` if it differs. Return
        whether it changed.

        The pending marker of `action` is recorded before the write. It stays
        until the adapter calls `files.clear(action)`. A change adds 1 to
        `updates`.

        Raise `Conflict` if the file differs and `pending_template` is not set,
        or as `Files.write` does.
        """
        p_str = str(path)
        if not self.files.matches(p_str, text, mode=mode):
            self.files.mark(action)
            changed = self.files.write(p_str, text, mode=mode)
            self.updates += int(changed)

            return changed

        return False

    def preflight(self) -> bool | None:
        """Check prerequisites without a change. An adapter overrides this.

        Return `False` if an optional adapter is not ready.
        """
        return None

    def converge(self) -> None:
        """Make the host match the manifest. An adapter overrides this."""
        pass
