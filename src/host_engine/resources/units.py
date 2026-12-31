"""Converge, restart and withdraw systemd units together with their files."""

from __future__ import annotations

import json
import os
from typing import Any, Literal, cast

from host_engine import Change, Conflict
from host_engine.resources.etc import Etc, content_text, named_units
from host_engine.resources.receipts import load_receipt
from host_engine.resources.schema import EtcEntry, Resources, UnitEntry
from host_engine.resources.store import (
    invocation_action,
    reload_action,
    restart_action,
    upgrade_action,
)

# What a withdrawn session unit that ran before the owner does.
KEEPS_CONFIGURATION = "keeps its withdrawn configuration until its next restart"


def withdrawn_entry(name: str) -> UnitEntry:
    """A unit that the owner no longer declares: it has no reason to restart."""
    return {
        "name": name,
        "start": False,
        "package": None,
        "triggers": None,
        "reloads": None,
        "restartFiles": [],
        "reloadFiles": [],
        "restartIfChanged": False,
    }


class Units[R: Resources](Etc[R]):
    """The files and units of one receipt, for an adapter with phases of its
    own.

    A subclass sets `owner` and `receipt_name`. The class attributes keep two
    adapters of one owner apart:

    - `receipt_name`: the name of the receipt file. `core` is reserved for the
      one adapter without a marker prefix. A group hands over a unit that core
      declares.
    - `marker_prefix`: the start of each marker name of this adapter.
    - `forget_prefix`: the start of each record key in the command that drops a
      record.

    A `converge` calls the methods in this order:

    1. `recover_intent`, then `check_etc`.
    2. `write_entry` for each file.
    3. `reload_systemd`.
    4. `start_unit` for each unit to start.
    5. `restart_units`.

    The constructor raises `Conflict` if the class sets no `owner`. The host
    needs pacman, which names the package of a file or a unit.
    """

    def start_unit(self, unit: UnitEntry) -> None:
        """Enable and start a unit.

        For a packaged unit, it first records the enabled and active state,
        which a withdrawal restores. A unit that starts now needs no restart
        for its triggers. Raise `Conflict` as `converge_unit` does.
        """
        name = unit["name"]
        running = self.systemctl_ok("is-active", "--quiet", name)
        key = f"unit:{name}"
        if self.packaged(name) and key not in self.state_records:
            # Record its state before the owner, which withdrawal restores.
            enabled = self.systemctl_ok("is-enabled", "--quiet", name)
            self.record_state(
                key,
                {"kind": "unit", "name": name, "enabled": enabled, "active": running},
            )

        self.converge_unit(name)
        # A socket restart that stopped after its stops still has units to start.
        if not running and self.saved_triggered(name) is None:
            self.settle(unit)

    def unit_text(self, name: str) -> str:
        """Return the declared text of the whole unit file of `name`, or an
        empty string.
        """
        authored = self.unit_file(name)

        return content_text(self.desired_content(authored)) if authored else ""

    def before_network(self, name: str) -> bool:
        """Return whether an authored unit runs before the network, as a packet
        filter does.

        Such a unit names `network-pre.target` in `Before=`.
        """
        return "network-pre.target" in named_units(self.unit_text(name), "Before")

    def start_before_withdrawal(self) -> None:
        """Start each new unit that runs before the network, with the files
        that it needs.

        Call it before a withdrawal. A renamed packet filter is then active
        before its old unit stops. It also writes the unit that `OnFailure=`
        names, because the next boot can need it.

        Raise `Conflict` if the new unit does not start. The old filter then
        stays active.
        """
        old = self.withdrawn_filters()
        for unit in self.desired["units"]:
            name = unit["name"]
            if (
                not unit["start"]
                or not self.before_network(name)
                or self.systemctl_ok("is-active", "--quiet", name)
            ):
                continue

            fallbacks = named_units(self.unit_text(name), "OnFailure")
            needed = {name, *fallbacks}
            reads = {
                file
                for other in self.desired["units"]
                if other["name"] in needed
                for file in (*other["restartFiles"], *other["reloadFiles"])
            }
            for entry in self.desired["etc"]:
                if entry["name"] in reads or (
                    entry["unit"] in needed and not entry["dropin"]
                ):
                    self.write_entry(entry)

            self.reload_systemd()
            try:
                self.start_unit(unit)
            except Conflict as error:
                if not old:
                    raise

                self.stop_failed_filter(name, fallbacks)

                raise Conflict(f"{error}; {', '.join(old)} stays") from error

    def withdrawn_filters(self) -> list[str]:
        """Return the running units that filter packets and that this
        deployment withdraws.
        """
        filters: list[str] = []
        for record in self.withdrawn():
            unit, current = record["unit"], self.state(record["path"])
            if (
                unit is not None
                and not record["dropin"]
                and current is not None
                and "network-pre.target"
                in named_units(content_text(current[0]), "Before")
                and self.systemctl_ok("is-active", "--quiet", unit)
            ):
                filters.append(unit)

        return filters

    def stop_failed_filter(self, name: str, fallbacks: set[str]) -> None:
        """Stop a new packet filter that did not start while the old one still
        runs.

        Its fallback drops each new connection, also after a boot while the
        unit is enabled. So the fallbacks stop too. The files and records stay,
        and the next deployment tries again.
        """
        self.systemd.disable(name, now=True)
        for fallback in sorted(fallbacks):
            self.systemd.stop(fallback)

    def reload_systemd(self) -> None:
        """Run `daemon-reload` if a unit file or a drop-in changed."""
        if self.pending("units"):
            self.systemd.daemon_reload()
            self.clear("units")
            self.actions += 1

    def restart_units(self) -> None:
        """Restart or reload each running unit whose files, triggers or package
        changed.

        A restart also applies changed reload triggers. The applied hashes are
        saved before the restart, because a restart can end the session that
        runs the deployment. A marker lets the next run see whether systemd
        took the restart. A restart that fails stays pending.
        """
        declared = {unit["name"]: unit for unit in self.desired["units"]}
        for name, unit in declared.items():
            restart = (
                self.changed("triggers", name, unit["triggers"])
                or self.pending(restart_action(name))
                or self.upgraded(unit)
                or self.lost_restart(name)
            )
            reload = self.changed("reloads", name, unit["reloads"])
            running = self.systemctl_ok("is-active", "--quiet", name)
            saved = self.saved_triggered(name)
            if saved is not None:
                self.start_socket(name, saved)
                self.actions += 1
            elif restart and running:
                self.restart_and_settle(unit)
                self.actions += 1

                continue
            elif (reload or self.pending(reload_action(name))) and running:
                # Before the reload: a run that stops after it leaves a unit whose
                # loaded files are unknown, so the next run reloads it again.
                self.mark(reload_action(name))
                self.systemd.reload(name)
                self.actions += 1

            self.settle(unit)

        self.restart_withdrawn(set(declared))
        self.forget_withdrawn_units(declared)

    def restart_and_settle(self, unit: UnitEntry) -> None:
        """Restart one unit, with its hashes recorded before the restart.

        If the restart fails, the reasons to restart are restored, and the
        `Conflict` passes through.
        """
        name = unit["name"]
        triggers = self.receipt["triggers"].get(name)
        reloads = self.receipt["reloads"].get(name)
        markers = {
            action: self.files.read(self.marker(action))
            for action in (
                restart_action(name),
                reload_action(name),
                upgrade_action(name),
            )
            if self.pending(action)
        }
        if self.lost_restart(name):
            # Its reasons are settled already, so a failure needs one again.
            markers.setdefault(restart_action(name), "")

        self.files.write(self.marker(invocation_action(name)), self.invocation(name))
        self.record_applied(unit)
        try:
            self.restart_unit(name)
        except Conflict:
            for action, contents in markers.items():
                # A socket restart can leave a newer list of units to start.
                if not self.pending(action):
                    self.files.write(self.marker(action), contents)

            self.apply("triggers", name, triggers)
            self.apply("reloads", name, reloads)
            self.clear(invocation_action(name))

            raise

        self.clear(restart_action(name))
        self.clear(invocation_action(name))

    def invocation(self, name: str) -> str:
        """Return the systemd `InvocationID` of the present or last run of
        `name`.
        """
        props = self.systemd.show(name, properties=["InvocationID"])

        return props.get("InvocationID", "")

    def lost_restart(self, name: str) -> bool:
        """Return whether an earlier run recorded a restart of `name` that
        systemd never did.
        """
        action = invocation_action(name)
        if not self.pending(action):
            return False

        return self.files.read(self.marker(action)) == self.invocation(name)

    def forget_withdrawn_units(self, declared: dict[str, UnitEntry]) -> None:
        """Drop the hashes and the markers of each unit that is not in
        `declared`.
        """
        for name in set(self.receipt["triggers"]) | set(self.receipt["reloads"]):
            if name not in declared:
                self.apply("triggers", name, None)
                self.apply("reloads", name, None)

        for action in ("restart-", "reload-", "upgrade-", "invocation-"):
            prefix = f"{self.marker_prefix}{action}"
            for marker in self.files.path(self.owner.state).glob(f"{prefix}*.pending"):
                unit = marker.name.removeprefix(prefix).removesuffix(".pending")
                if unit not in declared:
                    marker.unlink()

    def settle(self, unit: UnitEntry) -> None:
        """Record that the running `unit` has all that the owner applied."""
        self.record_applied(unit)
        self.clear(invocation_action(unit["name"]))

    def record_applied(self, unit: UnitEntry) -> None:
        """Record the hashes of `unit`, and clear its restart, reload and
        upgrade markers.
        """
        name = unit["name"]
        self.apply("triggers", name, unit["triggers"])
        self.apply("reloads", name, unit["reloads"])
        self.clear(restart_action(name))
        self.clear(reload_action(name))
        self.clear(upgrade_action(name))

    def changed(
        self, kind: Literal["triggers", "reloads"], name: str, wanted: str | None
    ) -> bool:
        """Return whether the hash `wanted` of `name` is set and differs from
        the applied one.
        """
        return wanted is not None and self.receipt[kind].get(name) != wanted

    def apply(
        self, kind: Literal["triggers", "reloads"], name: str, wanted: str | None
    ) -> None:
        """Record `wanted` as the applied hash of `name`, or drop the hash if
        it is None.
        """
        applied = self.receipt[kind]
        if applied.get(name) == wanted:
            return

        if wanted is None:
            del applied[name]
        else:
            applied[name] = wanted

        self.save_receipt()

    def stopping_triggers(self, name: str) -> list[str] | None:
        """Return the units that a restart of `name` must stop, or None for a
        plain restart.

        systemd refuses to restart a socket with `Accept=no` while its service
        runs. A socket with `Accept=yes` restarts and keeps its connections.
        """
        if not name.endswith(".socket"):
            return None

        props = self.systemd.show(name, properties=["Accept", "Triggers"])
        if props.get("Accept") == "yes":
            return None

        return props.get("Triggers", "").split()

    def restart_unit(self, name: str) -> None:
        """Restart `name`. For a socket, first stop the units that it triggers,
        then start them again.

        Prefer `restart_and_settle`, which also records the applied hashes.
        """
        triggered = self.stopping_triggers(name)
        if triggered is None:
            self.systemd.restart(name)
            return

        active = [
            unit
            for unit in triggered
            if self.systemctl_ok("is-active", "--quiet", unit)
        ]
        # Record the units to start again before the first stop.
        self.files.write(self.marker(restart_action(name)), json.dumps(active) + "\n")
        self.systemd.stop(name)
        for unit in triggered:
            self.systemd.stop(unit)

        self.start_socket(name, active)

    def saved_triggered(self, name: str) -> list[str] | None:
        """Return the units that an interrupted socket restart still has to
        start, or None.

        Raise `Conflict` if the marker is not valid.
        """
        text = self.files.read(self.marker(restart_action(name))).strip()
        if not text:
            return None

        try:
            saved = json.loads(text)
        except json.JSONDecodeError:
            saved = None

        if not isinstance(saved, list) or not all(
            isinstance(unit, str) for unit in cast(list[Any], saved)
        ):
            raise Conflict(f"invalid restart marker of {name}")

        return cast(list[str], saved)

    def start_socket(self, name: str, triggered: list[str]) -> None:
        """Start the socket `name`, then the units `triggered`."""
        self.systemd.start(name)
        for unit in triggered:
            self.systemd.start(unit)

    def upgraded(self, unit: UnitEntry) -> bool:
        """Return whether the package of `unit` changed since its upgrade
        marker.
        """
        package = unit["package"]
        action = upgrade_action(unit["name"])
        if package is None or not unit["restartIfChanged"] or not self.pending(action):
            return False

        before = self.files.read(self.marker(action)).strip()

        return before != self.package_version(package, unit["name"])

    def plan_restart(self, unit: UnitEntry) -> list[Change]:
        """Return the changes of one declared unit: enable, start, restart or
        reload.
        """
        name = unit["name"]
        authored = self.unit_file(name)
        if authored is not None and self.state(authored["path"]) is None:
            # systemd cannot know a unit whose file convergence writes first.
            return [Change("+", f"enable and start {name}")] if unit["start"] else []

        if takeover := self.plan_takeover(unit):
            return takeover

        if (
            unit["start"]
            and (package := unit["package"])
            and self.package_missing(package)
        ):
            state = self.unit(name)
            if state.get("LoadState") == "not-found" and not state.get(
                "UnitFileState", ""
            ).startswith("masked"):
                return [
                    Change("+", f"enable and start {name} after installing {package}")
                ]

        changes = self.plan_unit(name) if unit["start"] else []
        if not self.systemctl_ok("is-active", "--quiet", name):
            return changes

        if reason := self.restart_reason(unit, authored):
            changes.append(Change("~", f"{self.restart_label(name)} ({reason})"))
        elif reason := self.reload_reason(unit, authored):
            changes.append(Change("~", f"reload {name} ({reason})"))

        return changes

    def plan_takeover(self, unit: UnitEntry) -> list[Change]:
        """Return the start of a packaged unit that its earlier owner stops
        first.

        Core and each group converge apart, and only one of them declares a
        unit at a time. An adapter that still has a record of the unit
        withdraws it in the same deployment.
        """
        name = unit["name"]
        if not unit["start"] or not self.packaged(name):
            return []

        directory = os.path.dirname(self.receipt_path)
        groups = self.files.path(directory).glob("group-*.json")
        others = ["core.json", *sorted(path.name for path in groups)]
        for other in others:
            path = f"{directory}/{other}"
            receipt = load_receipt(self.files, path)
            if receipt is None or path == self.receipt_path:
                continue

            # An authored unit file stops its unit before it goes away.
            authored = any(
                record["unit"] == name and not record["dropin"]
                for record in receipt["records"].values()
            )
            before = {"enabled": False, "active": False}
            before = before if authored else receipt["state"].get(f"unit:{name}")
            if before is None or (before["enabled"] and before["active"]):
                continue

            enabled = before["enabled"] and self.systemctl_ok(
                "is-enabled", "--quiet", name
            )
            active = before["active"] and self.systemctl_ok(
                "is-active", "--quiet", name
            )
            verbs = ["enable"] * (not enabled) + ["start"] * (not active)

            return [
                Change("~", f"{' and '.join(verbs)} {name} after its earlier owner")
            ]

        return []

    def restart_reason(self, unit: UnitEntry, authored: EtcEntry | None) -> str | None:
        """Return why convergence restarts a running unit, or None.

        `authored` is the entry of its whole unit file, or None.
        """
        name = unit["name"]
        if self.pending(restart_action(name)) or self.lost_restart(name):
            return "pending"

        if self.changed("triggers", name, unit["triggers"]):
            return "triggers changed"

        if self.stale(unit["restartFiles"]):
            return "trigger file differs"

        if authored and authored["restartIfChanged"] and self.rewritten(authored):
            return "unit file changed"

        if self.upgraded(unit):
            return f"after the upgrade of {unit['package']}"

        return None

    def reload_reason(self, unit: UnitEntry, authored: EtcEntry | None) -> str | None:
        """Return why convergence reloads a running unit that it does not
        restart, or None.

        `authored` is the entry of its whole unit file, or None.
        """
        name = unit["name"]
        if self.pending(reload_action(name)):
            return "pending"

        if self.changed("reloads", name, unit["reloads"]):
            return "reload triggers changed"

        if self.stale(unit["reloadFiles"]):
            return "trigger file differs"

        if authored and unit["reloads"] is not None and self.rewritten(authored):
            return "unit file changed"

        return None

    def restart_label(self, name: str) -> str:
        """Return the words of a plan line for a restart of `name`."""
        triggered = self.stopping_triggers(name) or []
        if any(self.systemctl_ok("is-active", "--quiet", unit) for unit in triggered):
            return f"restart {name} and its service"

        return f"restart {name}"

    def purge_units(self, network: bool) -> None:
        """Disable the authored units, and restore the packaged ones.

        `network` selects the units in `Owner.session_units`, or else all other
        units. Purge the session units last, because their stop can end the
        session.
        """
        d = self.desired
        for unit in d["units"]:
            name = unit["name"]
            if (
                unit["start"]
                and not self.packaged(name)
                and (name in self.owner.session_units) == network
                and self.systemctl_ok("is-enabled", "--quiet", name)
            ):
                self.systemd.disable(name, now=True)

        for key in self.state_withdrawn("unit", set(), purge=True):
            if (self.state_records[key]["name"] in self.owner.session_units) == network:
                self.restore_unit(key)

    def unit_file(self, name: str) -> EtcEntry | None:
        """Return the declared entry of the whole unit file of `name`, or None."""
        return next(
            (
                entry
                for entry in self.desired["etc"]
                if entry["unit"] == name and not entry["dropin"]
            ),
            None,
        )

    def packaged(self, name: str) -> bool:
        """Return whether the declaration has no whole unit file of `name`, so
        a package supplies it.
        """
        return self.unit_file(name) is None

    def unit_changes(self, key: str) -> list[str]:
        """Return the verbs `disable` and `stop` that restore the recorded
        state of a packaged unit.

        `key` is the record key `unit:<name>`.
        """
        record = self.state_records[key]
        name = record["name"]
        verbs: list[str] = []
        if not record["enabled"] and self.systemctl_ok("is-enabled", "--quiet", name):
            verbs.append("disable")

        if not record["active"] and self.systemctl_ok("is-active", "--quiet", name):
            verbs.append("stop")

        return verbs

    def restore_unit(self, key: str) -> None:
        """Return a packaged unit to its state before the owner, and drop its
        record.
        """
        name = self.state_records[key]["name"]
        for verb in self.unit_changes(key):
            if verb == "disable":
                self.systemd.disable(name)
            else:
                self.systemd.stop(name)

            self.actions += 1
            done = "disabled" if verb == "disable" else "stopped"
            self.result("+", done, f" {name}, as before {self.owner.name}")

        if not self.state_records[key]["active"]:
            # It stays stopped, also after an interrupted socket restart.
            self.clear(restart_action(name))

        self.drop_state(key)

    def withdraw_units(self) -> None:
        """Restore each packaged unit that the manifest no longer starts."""
        declared = {unit["name"] for unit in self.desired["units"] if unit["start"]}
        for key in self.state_withdrawn("unit", declared, purge=False):
            self.restore_unit(key)

    def plan_withdrawn_units(
        self, handed: frozenset[str] = frozenset()
    ) -> list[Change]:
        """Return the changes of the withdrawn units, in the order that they
        happen.

        `handed` holds the units that core restarts or reloads later.
        """

        def when(name: str) -> str:
            return (
                "after core converges"
                if name in handed
                else f"as before {self.owner.name}"
            )

        units = self.desired["units"]
        declared = {unit["name"] for unit in units}
        started = {unit["name"] for unit in units if unit["start"]}
        changes = [
            Change(
                "~",
                f"{verb} {self.state_records[key]['name']}, as before {self.owner.name}",
            )
            for key in self.state_withdrawn("unit", started, purge=False)
            for verb in self.unit_changes(key)
        ]
        changes += [
            Change("~", f"reload {name}, {when(name)}")
            for name in self.reloads_withdrawn(declared)
        ]

        return changes + [
            Change("-", f"{name} {KEEPS_CONFIGURATION}")
            if name in self.owner.session_units
            else Change("~", f"restart {name}, {when(name)}")
            for name in self.restarts_withdrawn(declared)
        ]

    def ran_before(self, name: str) -> bool:
        """Return whether a withdrawn unit ran before the owner, so it stays
        active.
        """
        # An authored unit file stops before it goes away.
        authored = any(
            record["unit"] == name and not record["dropin"]
            for record in self.records.values()
        )

        # Without a record, its withdrawal is done or was never the owner's.
        before = self.state_records.get(f"unit:{name}", {"active": True})

        return not authored and before["active"]

    def keeps_running(self, name: str) -> bool:
        """Return whether a withdrawn unit runs and its withdrawal does not
        stop it.
        """
        return self.ran_before(name) and self.systemctl_ok("is-active", "--quiet", name)

    def marked_units(self, action: str) -> set[str]:
        """Return the units with a pending marker that starts with `action`,
        such as `reload-`.
        """
        prefix = f"{self.marker_prefix}{action}"

        return {
            marker.name.removeprefix(prefix).removesuffix(".pending")
            for marker in self.files.path(self.owner.state).glob(f"{prefix}*.pending")
        }

    def reloads_withdrawn(self, declared: set[str]) -> list[str]:
        """Return the withdrawn units to reload: they have reload triggers and
        keep running.

        `declared` holds the names of the declared units. A unit that restarts
        needs no reload.
        """
        names = self.receipt["reloads"].keys() | self.marked_units(reload_action(""))
        restarts = set(self.restarts_withdrawn(declared)) - self.owner.session_units

        return [
            name
            for name in sorted(names - declared - restarts)
            if self.keeps_running(name)
        ]

    def restarts_withdrawn(self, declared: set[str]) -> list[str]:
        """Return the withdrawn units to restart: they have restart triggers
        and keep running.

        `declared` holds the names of the declared units.
        """
        names = self.receipt["triggers"].keys() | self.marked_units(restart_action(""))
        names |= set(
            filter(self.lost_restart, self.marked_units(invocation_action("")))
        )

        return [
            name
            for name in sorted(names - declared)
            if self.keeps_running(name)
            or (self.saved_triggered(name) is not None and self.ran_before(name))
        ]

    def restart_withdrawn(self, declared: set[str]) -> None:
        """Restart each withdrawn unit that keeps running, after its files
        went.

        The unit then drops the withdrawn configuration. A session unit is not
        restarted, because that can end the session. A result line tells the
        operator.
        """
        for name in self.restarts_withdrawn(declared):
            if name in self.owner.session_units:
                self.result("-", name, f" {KEEPS_CONFIGURATION}")
                continue

            if (saved := self.saved_triggered(name)) is not None:
                # As in restart_units: the units of the interrupted restart.
                self.start_socket(name, saved)
                self.clear(restart_action(name))
            else:
                self.restart_and_settle(withdrawn_entry(name))

            self.actions += 1
            self.result("+", "restarted", f" {name}, as before {self.owner.name}")

    def reload_withdrawn(self, declared: set[str]) -> None:
        """Reload each withdrawn unit with reload triggers that keeps running,
        after its files went.

        The unit then drops the withdrawn configuration.
        """
        for name in self.reloads_withdrawn(declared):
            # As in restart_units: a run that stops here can declare it again.
            self.mark(reload_action(name))
            self.systemd.reload(name)
            self.actions += 1
            self.result("+", "reloaded", f" {name}, as before {self.owner.name}")

        for name in set(self.receipt["reloads"]) - declared:
            self.apply("reloads", name, None)
