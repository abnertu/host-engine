"""Converge and withdraw one group of resources from the command line."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

from host_engine import (
    AdapterContext,
    Change,
    Conflict,
    Files,
    Native,
    NotReady,
    run_adapter_cli,
    validate,
)
from host_engine.resources.assets import AssetChecks
from host_engine.resources.routes import Routes
from host_engine.resources.schema import Check, Group, GroupRequest
from host_engine.resources.store import reload_action, restart_action
from host_engine.resources.units import withdrawn_entry

# A service can load for a while before it answers.
CHECK_TRIES = 10
CHECK_DELAY = 2.0
# A service that accepts a connection and never answers fails the check.
CHECK_TIMEOUT = 10


class GroupAdapter(Routes, AssetChecks[Group]):
    """The phases of one group of resources that Nix describes in one manifest.

    A subclass sets `owner`, and `run_group` runs it. The manifest is a
    `GroupRequest`. Its group name gives the receipt name `group-<name>` and
    the prefixes of the markers and records.

    Beside `preflight`, `plan`, `converge` and `purge`, it has the phases
    `withdraw`, `purgecheck` and `forget`.
    """

    @property
    def unmanaged_hint(self) -> str:
        """What a message tells the operator to do about an unmanaged file.

        The path of a group file is reserved, so no declaration can adopt it.
        """
        return "move it away, then deploy again"

    def __init__(
        self,
        desired: Mapping[str, Any],
        files: Files | None = None,
        native: Native | None = None,
        context: AdapterContext | None = None,
    ):
        super().__init__(desired, files, native, context)
        name = self.desired["group"]
        self.receipt_name = f"group-{name}"
        self.marker_prefix = f"{name}-"
        self.forget_prefix = f"{name}:"

    @property
    def phases(self) -> dict[str, Callable[[], None]]:
        """The phases `withdraw`, `purgecheck` and `forget` with their methods."""
        return {
            "withdraw": self.withdraw_undeclared,
            "purgecheck": self.purge_check,
            "forget": self.forget,
        }

    def forget(self) -> None:
        """Drop the record that the manifest names under `forget`, with its
        saved original.

        The resource stays on the host as it is, and the owner no longer
        manages it. Raise `Conflict` if the record does not exist.
        """
        record = cast("GroupRequest", self.desired).get("forget", "")
        key = record.removeprefix(self.forget_prefix)
        if key in self.records:
            self.drop(key)
        elif key in self.state_records:
            self.drop_state(key)
        else:
            raise Conflict(f"{self.owner.name} has no record {record}")

        self.result(
            "-", "forgot", f" {record}; the native state stays as it is, unmanaged"
        )

    def recorded_before(self) -> bool:
        """Return whether an earlier run changed anything for this group."""
        return bool(self.records or self.state_records or self.intent())

    def preflight(self) -> bool:
        """Return whether the group is prepared. It changes nothing.

        A group without assets needs no preparation. Raise `Conflict` for
        assets that do not match, and for a file or a route that belongs to
        another owner.
        """
        assets = self.desired["assets"]
        if assets is not None:
            if not self.selected(assets):
                if self.recorded_before():
                    raise Conflict(
                        f"prepared selector {assets['selector']['path']} is missing"
                    )

                return False

            self.check_assets(assets)

        self.check_etc(converging=False)
        self.check_routes()

        return True

    def check_native(self) -> None:
        """Raise `Conflict` if a needed command or a packaged unit is missing."""
        commands = {"systemctl"}
        if self.desired["checks"]:
            commands.add("curl")

        if self.desired["serve"]:
            commands.add("tailscale")

        missing = sorted(c for c in commands if not self.native.available(c))
        if missing:
            raise Conflict("required native commands are missing: " + " ".join(missing))

        for unit in self.desired["units"]:
            if self.packaged(unit["name"]):
                self.ready_unit(unit["name"])

    def purge_check(self) -> None:
        """Raise `Conflict` if a recorded file changed. Run it before `purge`."""
        self.check_etc(converging=False, purge=True)

    def withdraw_undeclared(self) -> None:
        """Withdraw each resource that the group no longer declares.

        Raise `Conflict` before the first withdrawal if a file changed since
        the owner wrote it.
        """
        self.recover_intent()
        self.check_etc(converging=False)
        self.withdraw_all(purge=False)

    def purge(self) -> None:
        """Withdraw each recorded resource. Prepared assets and packages stay.

        Raise `Conflict` before the first withdrawal if a file changed since
        the owner wrote it.
        """
        self.recover_intent()
        self.purge_check()
        self.withdraw_all(purge=True)
        print(f"{self.desired['label']} withdrawn; prepared assets were kept.")

    def withdraw_all(self, *, purge: bool) -> None:
        """Withdraw routes, then units, then files: the opposite order of
        `converge`.

        With `purge`, withdraw also what the group still declares. It does no
        check. Use `withdraw_undeclared` or `purge` instead.
        """
        units = [] if purge else self.desired["units"]
        self.withdraw_routes(purge=purge)

        started = {unit["name"] for unit in units if unit["start"]}
        for key in self.state_withdrawn("unit", started, purge=purge):
            self.restore_unit(key)

        for record in self.withdrawn(purge):
            self.withdraw(record)

        self.reload_systemd()
        declared = {unit["name"] for unit in units}
        if not purge:
            self.hand_over(declared)

        self.reload_withdrawn(declared)
        self.restart_withdrawn(declared)
        self.forget_withdrawn_units({unit["name"]: unit for unit in units})

    def hand_over(self, declared: set[str]) -> None:
        """Leave the restart or reload of a withdrawn unit to core, if core now
        declares it.

        Core writes its files later, so the unit must not restart without them.
        `declared` holds the units that the group still declares.
        """
        core = set(self.desired["coreUnits"])
        for action, names in (
            (restart_action, self.restarts_withdrawn(declared)),
            (reload_action, self.reloads_withdrawn(declared)),
        ):
            for name in core.intersection(names):
                # Core has no marker prefix. The text can name units to start.
                text = self.files.read(self.marker(action(name)))
                self.files.write(f"{self.owner.state}/{action(name)}.pending", text)
                self.record_applied(withdrawn_entry(name))

    def converge(self) -> None:
        """Converge the files, the units and the routes, and wait until each
        check answers.

        Raise `NotReady` if the preparation never completed. Raise `Conflict`
        if a resource belongs to another owner or does not converge.
        """
        if not self.preflight():
            raise NotReady("preparation never completed")

        self.check_native()
        self.recover_intent()
        self.check_etc(converging=True)
        for entry in self.desired["etc"]:
            self.write_entry(entry)

        self.reload_systemd()
        for unit in self.desired["units"]:
            if unit["start"]:
                self.start_unit(unit)

        self.restart_units()
        for check in self.desired["checks"]:
            self.await_answer(check)

        self.converge_routes()
        self.converged(self.desired["label"], self.updates)

    def await_answer(self, check: Check) -> None:
        """Request the address of `check` until it answers.

        A service can load for a while, so it tries several times. Raise
        `Conflict` after the last try.
        """
        for attempt in range(1, CHECK_TRIES + 1):
            try:
                self.run(
                    "curl",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    str(CHECK_TIMEOUT),
                    check["url"],
                )
                return
            except Conflict as error:
                if attempt == CHECK_TRIES:
                    raise Conflict(
                        f"{check['name']} does not answer at {check['url']}: {error}"
                    ) from None

                time.sleep(CHECK_DELAY)

    def plan(self) -> list[Change]:
        """Return what `withdraw` and `converge` would change, without a
        change.

        Raise as `preflight` does, and `NotReady` if the preparation never
        completed.
        """
        if not self.preflight():
            raise NotReady("preparation never completed")

        changes = self.plan_etc()
        if self.pending("units"):
            changes.append(Change("~", "reload systemd units"))

        for unit in self.desired["units"]:
            changes += self.plan_restart(unit)

        return (
            changes
            + self.plan_withdrawn_units(frozenset(self.desired["coreUnits"]))
            + self.plan_routes()
        )


def manifest_label() -> str:
    """The name of the group in messages, from the manifest argument."""
    try:
        return str(json.loads(Path(sys.argv[1]).read_text())["label"])
    except (IndexError, OSError, ValueError, KeyError, TypeError):
        return "Group"


def run_group(adapter: type[GroupAdapter]) -> int:
    """Run one phase of a group from the command line. Return its exit status.

    `adapter` is the subclass that sets `owner`. The arguments and the exit
    status are those of `run_adapter_cli`, with `allow_skip`. The label of the
    manifest names the group in messages.
    """
    return run_adapter_cli(
        lambda desired, context: adapter(
            validate(GroupRequest, desired, "group manifest"), context=context
        ),
        manifest_label(),
        allow_skip=True,
    )
