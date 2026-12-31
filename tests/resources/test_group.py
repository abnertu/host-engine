# pyright: standard
"""The rules of a resource group on a temporary root with a fake host."""

import contextlib
import dataclasses
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from host_engine import AdapterContext, Conflict
from host_engine.resources import GroupAdapter, Owner, run_group
from host_engine.resources.testing import Machine

OWNER = Owner(
    state="/var/lib/demo-state",
    name="Demo",
    forget="demo forget",
    marker="demo-mark",
    session_units=frozenset({"session.service"}),
)
STATE = OWNER.state.lstrip("/")
UNIT = "systemd/system/demo.service"
TARGET = "http://127.0.0.1:8081"
DEFAULT = "package default\n"


class DemoGroup(GroupAdapter):
    owner = OWNER


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def entry(name, text, unit=None, replaces=()):
    return {
        "name": name,
        "path": f"/etc/{name}",
        "text": text,
        "source": None,
        "target": None,
        "mode": "0644",
        "group": "root",
        "adopt": False,
        "replaces": [sha256(content) for content in replaces],
        "unit": unit,
        "dropin": False,
        "restartIfChanged": True,
    }


def unit(name, triggers=None, reloads=None, restart_files=(), reload_files=()):
    return {
        "name": name,
        "package": None,
        "start": True,
        "triggers": triggers,
        "reloads": reloads,
        "restartFiles": list(restart_files),
        "reloadFiles": list(reload_files),
        "restartIfChanged": True,
    }


def group(version="1"):
    """An authored server and a packaged proxy, whose files hold `version`."""
    config, site = f"config {version}\n", f"site {version}\n"

    return {
        "group": "demo",
        "label": "Demo",
        "assets": {
            "selector": {"path": "/opt/demo/current", "target": "revisions/one"},
            "files": [
                {"path": "/opt/demo/revisions/one/server", "text": None},
                {"path": "/opt/demo/revisions/one/build", "text": "one\n"},
            ],
            "stamped": [
                {
                    "path": "/var/lib/demo/model",
                    "receipt": "/var/lib/demo/model.receipt",
                    "lines": ["repository", "revision"],
                }
            ],
        },
        "etc": [
            entry("demo/config", config),
            entry("proxy/main", "main\n", replaces=[DEFAULT, ""]),
            entry("proxy/site", site),
            entry(UNIT, f"[Service]\n# {version}\n", unit="demo.service"),
        ],
        "units": [
            unit(
                "demo.service",
                triggers=sha256(config),
                restart_files=["demo/config"],
            ),
            unit(
                "proxy.service",
                reloads=sha256(site),
                reload_files=["proxy/site"],
            ),
        ],
        "checks": [{"name": "demo", "url": "http://127.0.0.1:8080/"}],
        "serve": [{"port": 443, "target": TARGET}],
        "coreUnits": [],
    }


def restarting(version="1"):
    """`group`, with a proxy that restarts in place of a reload."""
    manifest = group(version)
    manifest["units"][1].update(
        triggers=manifest["units"][1]["reloads"],
        reloads=None,
        restartFiles=["proxy/site"],
        reloadFiles=[],
    )

    return manifest


def undeclared():
    return {
        **group(),
        "assets": None,
        "etc": [],
        "units": [],
        "checks": [],
        "serve": [],
    }


class OwnerTests(unittest.TestCase):
    def test_value_that_would_misplace_or_misjudge_state_is_refused(self):
        for field, value in (
            ("state", "var/lib/demo-state"),
            ("state", "/demo-state"),
            ("state", "/var/../demo-state"),
            ("name", ""),
            ("forget", ""),
            # An empty marker is in each name, so no original would be saved.
            ("marker", ""),
            # `in` finds a part of a name in a string.
            ("session_units", "session.service"),
        ):
            with (
                self.subTest(field=field, value=value),
                self.assertRaisesRegex(Conflict, field),
            ):
                dataclasses.replace(OWNER, **{field: value})

    def test_class_without_an_owner_stops_at_construction(self):
        with self.assertRaisesRegex(Conflict, "GroupAdapter sets no owner"):
            GroupAdapter(undeclared())


class RunGroupTests(unittest.TestCase):
    def test_exit_status_tells_unprepared_from_done(self):
        class Unprepared(DemoGroup):
            def preflight(self):
                return False

            def plan(self):
                return []

        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "manifest.json"
            manifest.write_text(json.dumps(undeclared()))
            for phase, status in (("preflight", 20), ("plan", 0)):
                output = io.StringIO()
                with (
                    self.subTest(phase=phase),
                    patch("host_engine.cli.os.geteuid", return_value=0),
                    patch.object(sys, "argv", ["group.py", str(manifest), phase]),
                    contextlib.redirect_stdout(output),
                ):
                    self.assertEqual(run_group(Unprepared), status)

        self.assertEqual(output.getvalue(), "Demo plan: 0 changes, 0 unchanged.\n")


class Stop(BaseException):
    """The process ended here."""


class Harness(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.output))
        self.enterContext(patch("host_engine.resources.group.time.sleep"))
        self.machine = self.new_machine()
        self.host = self.machine.host

    def new_machine(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        # A fixed state directory would write there, whatever the owner says.
        self.addCleanup(
            lambda: self.assertFalse((root / "var/lib/nix-config").exists())
        )
        machine = Machine(
            DemoGroup,
            root,
            group(),
            {
                "demo.service": ["/etc/demo/config"],
                "proxy.service": ["/etc/proxy/main", "/etc/proxy/site"],
            },
        )
        (root / "etc/proxy").mkdir()
        (root / "etc/proxy/main").write_text(DEFAULT)

        return machine

    def path(self, name):
        return self.machine.root / name


class GroupTests(Harness):
    def assert_stops(self, manifest, message):
        """A deployment stops with `message` before it changes the host."""
        before = self.machine.native_state()
        with self.assertRaisesRegex(Conflict, message):
            self.machine.deploy(manifest)

        self.assertEqual(self.machine.native_state(), before)

    def test_absent_selector_means_not_ready_only_before_the_first_deployment(self):
        self.path("opt/demo/current").unlink()
        before = self.machine.native_state()
        self.assertFalse(self.machine.deploy(group()))
        self.assertEqual(self.machine.native_state(), before)
        self.path("opt/demo/current").symlink_to("revisions/one")
        self.machine.deploy(group())
        self.path("opt/demo/current").unlink()
        self.assert_stops(group(), "selector /opt/demo/current is missing")

    def test_wrong_assets_stop_the_preflight(self):
        def selector():
            self.path("opt/demo/current").unlink()
            self.path("opt/demo/current").symlink_to("revisions/two")

        cases = {
            "selector": selector,
            "missing file": lambda: self.path("opt/demo/revisions/one/server").unlink(),
            "text": lambda: self.path("opt/demo/revisions/one/build").write_text("two"),
            "stamped file": lambda: self.path("var/lib/demo/model").write_text(
                "other model"
            ),
            "receipt mode": lambda: self.path("var/lib/demo/model.receipt").chmod(
                0o666
            ),
        }
        for case, damage in cases.items():
            with self.subTest(case=case):
                self.machine = self.new_machine()
                self.host = self.machine.host
                damage()
                self.assert_stops(group(), "prepared")

    def test_changed_configuration_restarts_before_the_checks(self):
        self.machine.deploy(group())
        self.host.calls.clear()
        self.machine.deploy(group("2"))
        restart = self.host.calls.index(("systemctl", "restart", "demo.service"))
        curl = next(i for i, c in enumerate(self.host.calls) if c[0] == "curl")
        self.assertLess(restart, curl)
        self.assertEqual(
            self.host.running["proxy.service"], [None, "main\n", "site 2\n"]
        )

    def test_color_marks_the_result_and_keeps_the_text(self):
        def results(color):
            """The output of a deployment, a repeat, a start and a withdrawal."""
            self.machine = self.new_machine()
            self.machine.context = AdapterContext(color=color)
            self.output.truncate(0)
            self.output.seek(0)
            self.machine.deploy(group())
            self.machine.deploy(group())
            self.machine.host.systemctl("stop", "demo.service")
            self.machine.deploy(group())
            self.machine.uninstall(group())

            return self.output.getvalue()

        plain, colored = results(False), results(True)
        self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", colored), plain)
        self.assertNotIn("\x1b", plain)
        for line in (
            # The first word has a style, and the path has none.
            r"\x1b\[[0-9;]+mupdated\x1b\[0m /etc/demo/config",
            r"\x1b\[[0-9;]+mremoved\x1b\[0m /etc/demo/config",
            # Only a count above 0 stands out; a line of zeros steps back whole.
            r"Demo converged: \x1b\[[0-9;]+m[1-9]\d*\x1b\[0m files updated, "
            r"\x1b\[[0-9;]+m[1-9]\d*\x1b\[0m runtime actions\.",
            r"Demo converged: 0 files updated, "
            r"\x1b\[[0-9;]+m[1-9]\d*\x1b\[0m runtime actions\.",
            r"\x1b\[[0-9;]+mDemo converged: 0 files updated, 0 runtime actions\.\x1b\[0m",
        ):
            self.assertRegex(colored, f"(?m)^{line}$")

    def restarts(self):
        return [
            call[1:]
            for call in self.host.calls
            if call[0] == "systemctl" and call[1] in ("restart", "reload")
        ]

    def test_repaired_trigger_file_reaches_its_running_unit_once(self):
        self.machine.deploy(group())
        clean = self.machine.native_state()
        config, site = self.path("etc/demo/config"), self.path("etc/proxy/site")
        # Each unit runs with the wrong content.
        config.write_text("drifted\n")
        site.unlink()
        for name in ("demo.service", "proxy.service"):
            self.host.systemctl("restart", name)

        plan = [change.text for change in self.machine.adapter(group()).plan()]
        for line in ("restart demo.service", "reload proxy.service"):
            self.assertTrue(any(line in change for change in plan), plan)

        changes = [("restart", "demo.service"), ("reload", "proxy.service")]
        for expected in (changes, []):
            self.host.calls.clear()
            self.machine.deploy(group())
            self.assertEqual(self.restarts(), expected)
            self.assertEqual(self.machine.native_state(), clean)

        # The units read the same content before and after a mode change.
        config.chmod(0o600)
        site.chmod(0o600)
        plan = [change.text for change in self.machine.adapter(group()).plan()]
        self.assertFalse(
            any("restart" in line or "reload" in line for line in plan), plan
        )
        self.machine.deploy(group())
        self.assertEqual(self.restarts(), [])
        self.assertEqual(config.stat().st_mode & 0o777, 0o644)

    def test_lost_restart_that_fails_stays_pending(self):
        self.machine.deploy(group())
        run = self.host.run

        def restart(error):
            def wrapped(*args, **kwargs):
                if args[:2] == ("systemctl", "restart"):
                    # systemd tried to start the unit before it reported.
                    self.host.starts[args[2]] += error is Conflict
                    raise error

                return run(*args, **kwargs)

            return patch.object(self.host, "run", wrapped)

        for error in (Stop, Conflict):
            with restart(error), self.assertRaises(error):
                self.machine.deploy(group("2"))

        self.host.calls.clear()
        self.machine.deploy(group("2"))
        self.assertIn(("restart", "demo.service"), self.restarts())

    def test_slow_service_gets_more_tries_before_its_route(self):
        answers = [(22, ""), (22, ""), (0, "")]
        with (
            patch.object(self.host, "curl", side_effect=answers),
            patch("host_engine.resources.group.CHECK_DELAY", 0),
        ):
            self.machine.deploy(group())

        self.assertNotEqual(self.host.serve, {})

    def test_silent_service_stops_the_run_before_its_route(self):
        self.host.silent.add("http://127.0.0.1:8080/")
        with self.assertRaisesRegex(Conflict, "demo does not answer"):
            self.machine.deploy(group())

        self.assertEqual(self.host.serve, {})

    def test_missing_unit_stops_the_run_before_its_first_change(self):
        self.host.absent.add("proxy.service")
        self.assert_stops(group(), "proxy.service")

    def test_unmanaged_file_is_replaced_only_when_the_group_names_its_content(self):
        for text, accepted in (
            (None, True),
            ("", True),
            (DEFAULT, True),
            ("main\n", True),
            ("custom\n", False),
        ):
            with self.subTest(text=text):
                self.machine = self.new_machine()
                self.host = self.machine.host
                main = self.path("etc/proxy/main")
                main.unlink() if text is None else main.write_text(text)
                if not accepted:
                    self.assert_stops(
                        group(),
                        "/etc/proxy/main exists.*Demo does not manage it; move it away",
                    )
                    continue

                self.machine.deploy(group())
                self.assertEqual(main.read_text(), "main\n")
                if text == DEFAULT:
                    self.assert_recorded_original(main.name)

                self.machine.deploy(undeclared())
                self.assertEqual(main.read_text() if main.exists() else None, text)

    def assert_recorded_original(self, name):
        """The records are where a deployed host has them, as literal paths."""
        original = f"/var/lib/demo-state/adopted/{sha256(f'/etc/proxy/{name}')}.json"
        receipt = json.loads(
            self.path("var/lib/demo-state/receipts/group-demo.json").read_text()
        )
        self.assertEqual(receipt["records"][f"file:proxy/{name}"]["original"], original)
        self.assertTrue(self.path(original.lstrip("/")).is_file())
        intent = "var/lib/demo-state/receipts/group-demo.intent"
        self.path(intent).write_text("{")
        self.assert_stops(group(), f"/{intent} is corrupt")
        self.path(intent).unlink()

    def test_names_of_the_owner_decide_what_a_withdrawal_leaves(self):
        """A marked file goes away, and a session unit waits for the operator."""
        marked, session = "demo-mark.conf", "session.service"
        self.path(f"etc/{marked}").write_text("earlier\n")
        for name in (session, "proxy.service", "cache.service"):
            self.host.enabled.add(name)
            self.host.systemctl("start", name)

        declared = {
            **undeclared(),
            "etc": [{**entry(marked, "new\n"), "adopt": True}],
            "units": [
                unit(session, triggers="1"),
                unit("proxy.service", triggers="1"),
                unit("cache.service", reloads="1"),
                unit("new.service"),
            ],
        }

        def plan(manifest):
            changes = self.machine.adapter(manifest).plan()
            return [f"{change.kind} {change.text}" for change in changes]

        self.assertIn(f"~ /etc/{marked} (adopt as Demo's)", plan(declared))
        self.machine.deploy(declared)
        self.host.calls.clear()
        withdrawal = plan(undeclared())
        self.assertIn(
            f"- {session} keeps its withdrawn configuration until its next restart",
            withdrawal,
        )
        for change in (
            "restart proxy.service",
            "reload cache.service",
            "disable new.service",
        ):
            self.assertIn(f"~ {change}, as before Demo", withdrawal)

        self.machine.deploy(undeclared())
        self.assertCountEqual(
            self.restarts(),
            [("restart", "proxy.service"), ("reload", "cache.service")],
        )
        for result in (
            "restarted proxy.service",
            "reloaded cache.service",
            "disabled new.service",
        ):
            self.assertIn(f"{result}, as before Demo", self.output.getvalue())

        self.assertFalse(self.path(f"etc/{marked}").exists())

    def test_package_file_that_changed_after_preflight_stops_the_run(self):
        adapter = self.machine.adapter(group())
        preflight = adapter.preflight

        def change_after():
            ready = preflight()
            self.path("etc/proxy/main").write_text("custom\n")

            return ready

        self.host.owners["/etc/proxy/main"] = "proxy"
        with (
            patch.object(adapter, "preflight", change_after),
            self.assertRaisesRegex(Conflict, "changed after preflight"),
        ):
            adapter.converge()

        self.assertEqual(self.host.running, {})

    def test_foreign_serve_route_stops_the_run_and_stays(self):
        self.host.serve[443] = "http://127.0.0.1:9000"
        self.assert_stops(group(), "requires explicit adoption")
        self.host.serve.clear()
        self.machine.deploy(group())
        # A moved port meets a foreign route before the old route goes away.
        self.host.serve[8443] = "http://127.0.0.1:9000"
        moved = group()
        moved["serve"] = [{"port": 10443, "target": TARGET}]
        self.assert_stops(moved, "requires explicit adoption")

    def test_routes_of_services_and_foreground_sessions_are_foreign(self):
        handler = {"TCP": {"443": {"HTTPS": True}}}
        for part in ("Services", "Foreground"):
            with self.subTest(part=part):
                self.host.other_serve = {part: {"other": handler}}
                self.assert_stops(group(), "requires explicit adoption")

    def test_moved_route_replaces_the_recorded_one(self):
        self.machine.deploy(group())
        moved = group()
        moved["serve"] = [{"port": 443, "target": "http://127.0.0.1:9999"}]
        self.machine.deploy(moved)
        self.assertEqual(self.host.serve, {443: "http://127.0.0.1:9999"})

    def test_edited_file_stops_withdrawal_until_the_named_record_is_forgotten(self):
        self.machine.deploy(group())
        self.path("etc/proxy/site").write_text("edited\n")
        record = "demo:file:proxy/site"
        self.assert_stops(undeclared(), f"since Demo wrote it.*demo forget {record}")
        with self.assertRaisesRegex(Conflict, f"demo forget {record}"):
            self.machine.adapter(group()).purge_check()

        forget = self.machine.adapter({**undeclared(), "forget": record})
        forget.forget()
        with self.assertRaisesRegex(Conflict, f"Demo has no record {record}"):
            forget.forget()

        self.machine.deploy(undeclared())
        self.assertEqual(self.path("etc/proxy/site").read_text(), "edited\n")
        self.assertFalse(self.path("etc/demo/config").exists())

    def test_unreadable_serve_status_keeps_the_route_and_its_record(self):
        self.machine.deploy(group())
        self.host.tailscale_down = True
        self.assert_stops(undeclared(), "demo forget demo:serve:443")
        self.host.tailscale_down = False
        self.machine.deploy(undeclared())
        self.assertEqual(self.host.serve, {})

    def test_unit_that_moves_to_core_restarts_there_with_the_files_of_core(self):
        for name, declared in (("restart", restarting()), ("reload", group())):
            with self.subTest(name):
                self.machine = self.new_machine()
                self.host = self.machine.host
                start_proxy(self.machine)
                self.machine.deploy(declared)
                self.host.calls.clear()
                self.machine.deploy({**undeclared(), "coreUnits": ["proxy.service"]})
                self.assertEqual(self.restarts(), [])
                # Core restarts or reloads a declared unit with this marker.
                self.assertTrue(
                    self.path(f"{STATE}/{name}-proxy.service.pending").exists()
                )


def install(machine):
    machine.deploy(group())


def change(machine):
    machine.deploy(group("2"))


def withdraw(machine):
    machine.deploy(undeclared())


def uninstall(machine):
    machine.uninstall(group())


def start_proxy(machine):
    machine.host.enabled.add("proxy.service")
    machine.host.systemctl("start", "proxy.service")


# What each deployment declares, for its plan.
DECLARED = {install: group, change: lambda: group("2"), withdraw: undeclared}


class InterruptedTests(Harness):
    """A run that stops at any point reaches the same state on the next run."""

    def interrupted(self, action, stop_at):
        """Run `action`, and stop before event `stop_at`; True if it stopped.

        An event is each native change and each replaced or removed file, with
        the moment after it.
        """
        events = 0

        def event():
            nonlocal events
            events += 1
            if events == stop_at:
                raise Stop

        def around(call):
            def wrapped(*args, **kwargs):
                event()
                result = call(*args, **kwargs)
                event()

                return result

            return wrapped

        with (
            patch.object(self.host, "run", around(self.host.run)),
            patch("os.replace", around(os.replace)),
            patch("pathlib.Path.unlink", around(Path.unlink)),
        ):
            try:
                action()
            except Stop:
                return True

        return False

    def assert_recovers(self, before, first, last):
        """Stop `first` at each of its events, then run `last` to its end."""
        expected = self.new_machine()
        for action in (*before, first, last):
            action(expected)

        stop_at = 0
        stopped = True
        while stopped:
            stop_at += 1
            with self.subTest(stop_at=stop_at):
                self.machine = machine = self.new_machine()
                self.host = machine.host
                for action in before:
                    action(machine)

                stopped = self.interrupted(lambda m=machine: first(m), stop_at)
                if last in DECLARED:
                    planned = machine.adapter(DECLARED[last]()).plan()
                    self.host.calls.clear()
                    last(machine)
                    for call in self.host.calls:
                        if call[:2] == ("systemctl", "restart"):
                            line = f"restart {call[2]}"
                            self.assertTrue(any(line in c.text for c in planned))
                else:
                    last(machine)

                self.assertEqual(machine.native_state(), expected.native_state())

        self.assertGreater(stop_at, 10)

    def test_install(self):
        self.assert_recovers([], install, install)

    def test_change(self):
        self.assert_recovers([install], change, change)

    def test_withdrawal(self):
        self.assert_recovers([install], withdraw, withdraw)

    def test_withdrawal_beside_a_proxy_that_ran_before(self):
        self.assert_recovers([start_proxy, install], withdraw, withdraw)

    def test_withdrawal_beside_a_proxy_that_restarts(self):
        def install_restarting(machine):
            machine.deploy(restarting())

        start_proxy(self.machine)
        before = self.machine.native_state()["running"]
        install_restarting(self.machine)
        withdraw(self.machine)
        self.assertEqual(self.machine.native_state()["running"], before)
        self.assert_recovers([start_proxy, install_restarting], withdraw, withdraw)

    def test_return_after_an_interrupted_withdrawal_beside_a_proxy(self):
        self.assert_recovers([start_proxy, install], withdraw, install)

    def test_uninstall(self):
        self.assert_recovers([install], uninstall, uninstall)

    def test_withdrawal_after_an_interrupted_install(self):
        self.assert_recovers([], install, withdraw)

    def test_withdrawal_after_an_interrupted_install_beside_a_proxy(self):
        self.assert_recovers([start_proxy], install, withdraw)

    def test_return_to_the_old_version_after_an_interrupted_change(self):
        self.assert_recovers([install], change, install)

    def test_withdrawal_after_an_interrupted_change(self):
        self.assert_recovers([install], change, withdraw)

    def test_uninstall_after_an_interrupted_change(self):
        self.assert_recovers([install], change, uninstall)


if __name__ == "__main__":
    unittest.main()
