"""An adapter that owns files and units, on a temporary root.

A consumer with its own phases, such as Core of Forma, has no group manifest.
It calls the engine in the order of `Demo`.
"""

import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from host_engine import Conflict, Files
from host_engine.resources import Owner, Units
from host_engine.resources.testing import Host

OWNER = Owner(
    state="/var/lib/demo-owner",
    name="Demo",
    forget="demo forget",
    marker="demo-mark",
    session_units=frozenset({"session.service"}),
)


def entry(name, text, unit=None, **options):
    return {
        "name": name,
        "path": f"/etc/{name}",
        "text": text,
        "source": None,
        "target": None,
        "mode": "0644",
        "group": "root",
        "adopt": True,
        "replaces": [],
        "unit": unit,
        "dropin": False,
        "restartIfChanged": True,
    } | options


def unit(name, **options):
    return {
        "name": name,
        "package": None,
        "start": True,
        "triggers": None,
        "reloads": None,
        "restartFiles": [],
        "reloadFiles": [],
        "restartIfChanged": True,
    } | options


def authored(name, text: str | None = "[Service]\n", **options: Any):
    """The entry of a whole unit file."""
    return entry(f"systemd/system/{name}", text, unit=name, **options)


class Demo(Units):
    """The phases of a consumer that is not a group."""

    owner = OWNER
    receipt_name = "core"

    def preflight(self):
        self.check_etc(converging=False)

        return True

    def converge(self):
        self.recover_intent()
        self.check_etc(converging=True)
        self.start_before_withdrawal()
        for record in self.withdrawn():
            self.withdraw(record)

        for item in self.desired["etc"]:
            self.write_entry(item)

        self.reload_systemd()
        self.withdraw_units()
        self.reload_withdrawn({item["name"] for item in self.desired["units"]})
        for item in self.desired["units"]:
            if item["start"]:
                self.start_unit(item)

        self.restart_units()

    def plan(self):
        self.preflight()
        changes = self.plan_etc()
        for item in self.desired["units"]:
            changes += self.plan_restart(item)

        return changes + self.plan_withdrawn_units()

    def purge(self):
        self.recover_intent()
        self.check_etc(converging=False, purge=True)
        self.purge_units(network=False)
        for record in self.withdrawn(purge=True):
            self.withdraw(record)

        self.reload_systemd()
        self.reload_withdrawn(set())
        self.restart_withdrawn(set())
        self.purge_units(network=True)
        shutil.rmtree(self.files.path(self.owner.state))


class Harness(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root / "etc").mkdir()
        (self.root / "etc/group").write_text(f"root:x:{os.getgid()}:\n")
        self.host = Host(self.root, {})
        self.files = Files(self.root, (os.getuid(), os.getgid()))
        self.declare()

    def declare(self, etc=(), units=()):
        self.manifest = {"etc": list(etc), "units": list(units)}

    def adapter(self):
        return Demo(copy.deepcopy(self.manifest), self.files, self.host)

    def deploy(self):
        """Run `preflight` and `converge`. Return the counts of changes."""
        self.adapter().preflight()
        adapter = self.adapter()
        adapter.converge()

        return adapter.updates, adapter.actions

    def plan(self):
        return [f"{change.kind} {change.text}" for change in self.adapter().plan()]

    def changes(self):
        """The plan without the lines of what stays."""
        return [line for line in self.plan() if not line.startswith("=")]

    def path(self, name):
        return self.root / "etc" / name

    def existing(self, name, text):
        self.path(name).parent.mkdir(parents=True, exist_ok=True)
        self.path(name).write_text(text)

    @property
    def state(self):
        return self.root / OWNER.state.lstrip("/")

    def receipt(self):
        return json.loads((self.state / "receipts/core.json").read_text())

    def original(self, name):
        digest = hashlib.sha256(f"/etc/{name}".encode()).hexdigest()

        return self.state / f"adopted/{digest}.json"

    def marker(self, action):
        return self.state / f"{action}.pending"

    def markers(self):
        return sorted(path.name for path in self.state.glob("*.pending"))

    def unit(self, name):
        """Whether a unit is enabled, and whether it runs."""
        return name in self.host.enabled, name in self.host.running

    def run_unit(self, name):
        """A unit that is enabled and runs, as before the owner."""
        self.host.systemctl("enable", name)
        self.host.systemctl("start", name)

    def count(self, *command):
        return self.host.calls.count(("systemctl", *command))

    @contextlib.contextmanager
    def failing(self, *command, error: type[BaseException] = Conflict, after=False):
        """Raise `error` at one command, before or after its effect."""
        run = self.host.run

        def fail(*args, **kwargs):
            if args == command and not after:
                raise error("injected failure")

            result = run(*args, **kwargs)
            if args == command:
                raise error("injected failure")

            return result

        with (
            patch.object(self.host, "run", side_effect=fail),
            self.assertRaises(error),
        ):
            yield
