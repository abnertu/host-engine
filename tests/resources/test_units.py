"""The units of an owner: start, restart, reload, sockets, packet filters and
withdrawal."""

import json
import unittest
from typing import Any
from unittest.mock import patch

from owner import OWNER, Harness, authored, entry, unit

from host_engine import Conflict
from host_engine.resources import GroupAdapter

DEMO = "demo.service"
PACKAGED = "packaged.service"
BEFORE = f"as before {OWNER.name}"
ON, OFF = (True, True), (False, False)


class DemoGroup(GroupAdapter):
    owner = OWNER


def group(etc=(), units=()):
    return {
        "group": "demo",
        "label": "Demo",
        "assets": None,
        "checks": [],
        "coreUnits": [],
        "serve": [],
        "etc": list(etc),
        "units": list(units),
    }


class UnitTests(Harness):
    def change(self, index=0):
        self.manifest["etc"][index]["text"] += "# changed\n"

    def test_authored_unit_is_written_reloaded_enabled_and_started(self):
        self.declare([authored(DEMO)], [unit(DEMO)])
        self.host.absent.add(DEMO)
        self.assertEqual(
            self.changes(),
            [f"+ /etc/systemd/system/{DEMO}", f"+ enable and start {DEMO}"],
        )
        self.host.absent.clear()
        self.deploy()
        self.assertEqual(self.unit(DEMO), ON)
        self.assertEqual(self.host.loaded, {DEMO: "[Service]\n"})
        self.assertEqual(self.count("daemon-reload"), 1)
        self.assertLess(
            self.host.calls.index(("systemctl", "daemon-reload")),
            self.host.calls.index(("systemctl", "enable", DEMO)),
        )
        self.assertEqual(self.count("restart", DEMO), 0)
        self.assertEqual(self.deploy(), (0, 0))

    def test_unit_that_stays_inactive_after_its_start_fails_with_its_name(self):
        self.host.broken.add(PACKAGED)
        self.declare(units=[unit(PACKAGED)])
        with self.assertRaisesRegex(
            Conflict, f"{PACKAGED} did not become enabled and active"
        ):
            self.deploy()

    def test_changed_unit_file_restarts_reloads_or_leaves_its_running_unit(self):
        cases: tuple[tuple[str, dict[str, Any], str | None, bool], ...] = (
            ("restart", {}, None, True),
            ("reload", {"restartIfChanged": False}, "r-1", True),
            ("opted out", {"restartIfChanged": False}, None, True),
            ("stopped", {}, None, False),
        )
        for case, options, reloads, running in cases:
            with self.subTest(case=case):
                self.declare(
                    [authored(DEMO, **options)],
                    [unit(DEMO, start=False, reloads=reloads)],
                )
                self.deploy()
                self.host.systemctl("start" if running else "stop", DEMO)
                self.deploy()
                self.manifest["etc"][0]["text"] += f"# {case}\n"
                self.host.calls.clear()
                planned = [line for line in self.changes() if "/etc/" not in line]
                self.deploy()
                verbs = [
                    verb for verb in ("restart", "reload") if self.count(verb, DEMO)
                ]
                wanted = [case] if case in ("restart", "reload") else []
                self.assertEqual(verbs, wanted)
                self.assertEqual(
                    planned, [f"~ {verb} {DEMO} (unit file changed)" for verb in wanted]
                )
                self.assertEqual(self.count("daemon-reload"), 1)

    def test_changed_timer_and_path_restart_like_services(self):
        names = ("demo.timer", "demo.path")
        self.declare([authored(name, "[Unit]\n") for name in names], map(unit, names))
        self.deploy()
        self.change(0)
        self.change(1)
        self.deploy()
        for name in names:
            self.assertEqual(self.count("restart", name), 1, name)

    def test_changed_trigger_restarts_only_a_running_unit(self):
        units = [
            unit(PACKAGED, triggers="1"),
            unit("stopped.service", start=False, triggers="1"),
        ]
        self.declare(units=units)
        self.deploy()
        # A unit that starts now has its files already.
        self.assertEqual(self.count("restart", PACKAGED), 0)
        for item in units:
            item["triggers"] = "2"

        self.assertEqual(self.changes(), [f"~ restart {PACKAGED} (triggers changed)"])
        self.deploy()
        self.assertEqual(self.count("restart", PACKAGED), 1)
        self.assertEqual(self.count("restart", "stopped.service"), 0)
        self.assertEqual(self.deploy(), (0, 0))

    def test_running_unit_without_a_recorded_trigger_restarts_once(self):
        self.run_unit(PACKAGED)
        self.declare(units=[unit(PACKAGED, triggers="1")])
        self.deploy()
        self.deploy()
        self.assertEqual(self.count("restart", PACKAGED), 1)

    def test_failed_trigger_restart_is_retried(self):
        self.declare(units=[unit(PACKAGED, triggers="1")])
        self.deploy()
        self.manifest["units"][0]["triggers"] = "2"
        with self.failing("systemctl", "restart", PACKAGED):
            self.deploy()

        self.assertEqual(self.changes(), [f"~ restart {PACKAGED} (triggers changed)"])
        self.deploy()
        self.assertEqual(self.count("restart", PACKAGED), 1)
        self.assertEqual(self.deploy(), (0, 0))

    def test_reload_triggers_reload_a_running_unit_and_never_restart_it(self):
        self.declare(
            [authored(DEMO, restartIfChanged=False)], [unit(DEMO, reloads="r-1")]
        )
        self.deploy()
        self.assertEqual(self.count("reload", DEMO), 0)
        self.manifest["units"][0]["reloads"] = "r-2"
        self.assertIn(f"~ reload {DEMO} (reload triggers changed)", self.changes())
        self.deploy()
        self.assertEqual(self.count("reload", DEMO), 1)
        self.assertEqual(self.deploy(), (0, 0))
        self.assertEqual(self.count("restart", DEMO), 0)
        # A restart applies the reload trigger with it.
        self.manifest["units"][0].update(triggers="t-1", reloads="r-3")
        self.deploy()
        self.assertEqual(self.count("restart", DEMO), 1)
        self.assertEqual(self.count("reload", DEMO), 1)

    def test_two_owners_keep_their_records_and_pending_work_apart(self):
        def declaration(name):
            return [authored(name)], [unit(name, triggers="t-1", reloads="r-1")]

        def converge_group():
            adapter = DemoGroup(
                group(*declaration("group.service")), self.files, self.host
            )
            adapter.withdraw_undeclared()
            adapter.converge()

        def state(grouped):
            """The receipt and the markers of one owner."""
            receipt = f"receipts/{'group-demo' if grouped else 'core'}.json"
            markers = [
                name for name in self.markers() if name.startswith("demo-") == grouped
            ]

            return {
                name: (self.state / name).read_text() for name in [receipt, *markers]
            }

        self.declare(*declaration("core.service"))
        self.deploy()
        converge_group()
        for prefix, name in (("", "core.service"), ("demo-", "group.service")):
            self.marker(f"{prefix}units").write_text("")
            for action in ("restart", "reload", "upgrade"):
                self.marker(f"{prefix}{action}-{name}").write_text("")

        core = state(grouped=False)
        converge_group()
        self.assertEqual(state(grouped=False), core)
        self.marker("demo-restart-group.service").write_text("")
        demo = state(grouped=True)
        self.deploy()
        self.assertEqual(state(grouped=True), demo)

    def test_plan_lists_the_start_of_a_unit_that_changes_its_owner(self):
        takeover = f"~ enable and start {PACKAGED} after its earlier owner"
        owned = [unit(PACKAGED, reloads="r-1")]

        def deploy(core, grouped):
            """Plan and deploy both owners. Return the lines about a start or a
            reload."""

            def adapter():
                return DemoGroup(group(units=grouped), self.files, self.host)

            self.declare(units=core)
            lines = self.changes()
            lines += [f"{change.kind} {change.text}" for change in adapter().plan()]
            adapter().withdraw_undeclared()
            self.deploy()
            adapter().converge()

            return [line for line in lines if "start" in line or "reload" in line]

        deploy([], owned)
        self.assertEqual(deploy([unit(PACKAGED)], []), [takeover])
        self.assertEqual(self.unit(PACKAGED), ON)
        self.assertEqual(deploy([], owned), [takeover])
        self.assertEqual(self.unit(PACKAGED), ON)
        # A group without routes needs no Tailscale.
        self.assertFalse([call for call in self.host.calls if call[0] == "tailscale"])
        # A unit that someone stopped has one start in the plan, not two.
        self.host.systemctl("stop", PACKAGED)
        self.assertEqual(deploy([unit(PACKAGED)], []), [takeover])


class UpgradeTests(Harness):
    """A consumer writes the marker of an upgrade before the transaction."""

    PLANNED = f"~ restart {PACKAGED} (after the upgrade of demo)"

    def upgradable(self, **options):
        """A running unit of the package `demo`, which then changes to 2.0."""
        self.declare(units=[unit(PACKAGED, package="demo", **options)])
        self.deploy()
        version = self.adapter().package_version("demo", PACKAGED)
        self.files.write(f"{OWNER.state}/upgrade-{PACKAGED}.pending", version)
        self.host.versions["demo"] = "2.0"

    def test_an_upgrade_restarts_its_running_unit_once(self):
        self.upgradable(triggers="1")
        self.manifest["units"][0]["triggers"] = "2"
        self.deploy()
        self.assertEqual(self.count("restart", PACKAGED), 1)
        self.assertEqual(self.deploy(), (0, 0))

    def test_a_failed_restart_after_an_upgrade_is_retried_unless_opted_out(self):
        for opted_out in (False, True):
            with self.subTest(opted_out=opted_out):
                self.setUp()
                self.upgradable()
                with self.failing("systemctl", "restart", PACKAGED):
                    self.deploy()

                self.manifest["units"][0]["restartIfChanged"] = not opted_out
                self.assertEqual(self.changes().count(self.PLANNED), int(not opted_out))
                self.deploy()
                self.assertEqual(self.count("restart", PACKAGED), int(not opted_out))
                self.assertEqual(self.deploy(), (0, 0))

    def test_a_restart_that_ends_the_session_is_not_repeated(self):
        self.upgradable(triggers="1")
        self.manifest["units"][0]["triggers"] = "2"
        with self.failing(
            "systemctl", "restart", PACKAGED, error=SystemExit, after=True
        ):
            self.deploy()

        self.assertEqual(self.deploy(), (0, 0))
        self.assertEqual(self.count("restart", PACKAGED), 1)

    def test_an_upgrade_restarts_no_unit_that_does_not_run(self):
        self.upgradable(start=False)
        self.deploy()
        self.host.systemctl("start", PACKAGED)
        self.deploy()
        self.assertEqual(self.count("restart", PACKAGED), 0)

    def test_the_package_of_a_unit_can_be_virtual_or_a_template(self):
        for name, file in ((PACKAGED, PACKAGED), ("demo@1.service", "demo@.service")):
            with self.subTest(name=name):
                self.host.virtual.add("demo")
                self.host.owners[f"/usr/lib/systemd/system/{file}"] = "demo-custom"
                self.assertEqual(
                    self.adapter().package_version("demo", name), "demo-custom 1.0"
                )

        with self.assertRaisesRegex(Conflict, "installed provider of demo for other"):
            self.adapter().package_version("demo", "other.service")

        self.host.missing.add("demo")
        self.assertEqual(self.adapter().package_version("demo", PACKAGED), "")

    def test_plan_names_the_package_that_must_supply_a_missing_unit(self):
        self.declare(units=[unit(PACKAGED, package="demo")])
        self.host.absent.add(PACKAGED)
        self.host.missing.add("demo")
        self.assertEqual(
            self.changes(), [f"+ enable and start {PACKAGED} after installing demo"]
        )
        self.host.missing.clear()
        with self.assertRaisesRegex(Conflict, f"required unit {PACKAGED}"):
            self.changes()


class SocketTests(Harness):
    SOCKET = "demo.socket"
    MARKER = "restart-demo.socket"

    def socket(self, service=DEMO):
        """A running authored socket whose service runs."""
        self.declare([authored(self.SOCKET, "[Socket]\n")], [unit(self.SOCKET)])
        self.deploy()
        self.host.triggers[self.SOCKET] = [service]
        self.host.systemctl("start", service)

    def interrupt(self):
        """A restart that stopped after its stops."""
        for name in (self.SOCKET, DEMO):
            self.host.systemctl("stop", name)

        self.marker(self.MARKER).write_text(json.dumps([DEMO]))

    def running(self):
        return [name in self.host.running for name in (self.SOCKET, DEMO)]

    def test_changed_socket_restarts_with_its_running_service(self):
        self.socket()
        self.manifest["etc"][0]["text"] += "# changed\n"
        self.deploy()
        self.assertEqual(self.running(), [True, True])
        self.assertEqual(self.host.starts[self.SOCKET], 2)
        self.assertEqual(self.markers(), [])

    def test_changed_accepting_socket_restarts_and_keeps_its_connections(self):
        self.host.accepting.add(self.SOCKET)
        self.socket("demo@1.service")
        self.manifest["etc"][0]["text"] += "# changed\n"
        self.deploy()
        self.assertEqual(self.count("restart", self.SOCKET), 1)
        self.assertEqual(self.host.starts["demo@1.service"], 1)
        self.assertIn("demo@1.service", self.host.running)

    def test_interrupted_restart_starts_the_saved_service(self):
        self.socket()
        self.interrupt()
        self.deploy()
        self.assertEqual(self.running(), [True, True])
        self.assertEqual(self.count("restart", self.SOCKET), 0)
        self.assertEqual(self.markers(), [])

    def test_withdrawal_after_an_interrupted_restart(self):
        """The saved service starts again only beside a socket from before the
        owner."""
        self.host.triggers[self.SOCKET] = [DEMO]
        for before in (True, False):
            with self.subTest(before=before):
                if before:
                    self.run_unit(self.SOCKET)
                else:
                    self.host.systemctl("disable", "--now", self.SOCKET)
                    self.host.systemctl("stop", DEMO)

                self.declare(units=[unit(self.SOCKET, triggers="t-1")])
                self.deploy()
                self.interrupt()
                self.declare()
                planned = f"~ restart {self.SOCKET}, {BEFORE}" in self.changes()
                self.assertEqual(planned, before)
                self.deploy()
                self.assertEqual(self.unit(self.SOCKET), (before, before))
                self.assertEqual(DEMO in self.host.running, before)
                self.assertEqual(self.markers(), [])

    def test_withdrawn_authored_socket_after_an_interrupted_restart_stays_away(self):
        self.socket()
        self.interrupt()
        self.declare()
        self.deploy()
        self.assertEqual(self.running(), [False, False])
        self.assertEqual(self.markers(), [])

    def test_plan_names_the_service_that_a_restart_stops(self):
        self.socket()
        self.marker(self.MARKER).write_text("")
        self.assertIn(
            f"~ restart {self.SOCKET} and its service (pending)", self.changes()
        )
        self.host.systemctl("stop", DEMO)
        self.assertIn(f"~ restart {self.SOCKET} (pending)", self.changes())


class PacketFilterTests(Harness):
    """A unit that runs before the network, with a fallback that blocks."""

    def filter(self, name, source=None):
        """Declare one filter. With `source`, that file holds its unit."""
        service, fallback = f"{name}.service", f"{name}-fallback.service"
        text = f"[Unit]\nBefore=network-pre.target\nOnFailure={fallback}\n"
        if source is not None:
            source.write_text(text)

        # The fallback first: a withdrawal must not follow the order of the entries.
        self.declare(
            [
                entry(f"{name}-fallback.nft", "table\n"),
                entry(f"{name}.nft", "table\n"),
                authored(fallback, f"[Service]\n# {name}\n"),
                authored(
                    service,
                    text if source is None else None,
                    source=source and str(source),
                ),
            ],
            [
                unit(service, reloads="r-1", reloadFiles=[f"{name}.nft"]),
                unit(
                    fallback,
                    start=False,
                    reloads="r-1",
                    reloadFiles=[f"{name}-fallback.nft"],
                ),
            ],
        )

    def files_of(self, name):
        """How many files of the filter exist."""
        return sum(
            self.path(path).exists()
            for path in (
                f"{name}.nft",
                f"{name}-fallback.nft",
                f"systemd/system/{name}.service",
                f"systemd/system/{name}-fallback.service",
            )
        )

    def test_renamed_filter_starts_before_the_old_one_stops(self):
        ordinary = "ordinary.service"
        for old, new, source in (
            ("one", "two", None),
            ("two", "three", self.root / "three.service"),
        ):
            with self.subTest(source=source is not None):
                self.filter(old)
                self.deploy()
                self.host.systemctl("stop", ordinary)
                self.filter(new, source)
                self.manifest["etc"].append(authored(ordinary))
                self.manifest["units"].append(unit(ordinary))
                # The files of both filters at each step, and what runs then.
                seen = {}
                systemctl = self.host.systemctl

                def watch(*args, old=old, new=new, seen=seen, systemctl=systemctl):
                    for step in (
                        ("start", f"{new}.service"),
                        ("disable", "--now", f"{old}.service"),
                    ):
                        if args == step:
                            seen[step[0]] = (
                                self.files_of(old),
                                self.files_of(new),
                                f"{new}.service" in self.host.running,
                                ordinary in self.host.running,
                            )

                    return systemctl(*args)

                with patch.object(self.host, "systemctl", watch):
                    self.deploy()

                self.assertEqual(
                    seen,
                    {"start": (4, 4, False, False), "disable": (4, 4, True, False)},
                )
                self.assertIn(ordinary, self.host.running)
                # systemd knew the file of the new unit when it started.
                self.assertIsNotNone(self.host.running[f"{new}.service"][0])
                self.assertEqual(self.files_of(old), 0)
                self.assertEqual(self.deploy(), (0, 0))

    def test_filter_that_does_not_start_leaves_the_old_one(self):
        self.filter("old")
        self.deploy()
        self.filter("new")
        self.host.broken.add("new.service")
        with self.assertRaisesRegex(Conflict, "old.service stays"):
            self.deploy()

        self.assertEqual(self.unit("old.service"), ON)
        self.assertEqual(self.files_of("old"), 4)
        # The fallback would block each new connection beside the old filter,
        # and an enabled unit would load it again at each boot.
        self.assertEqual(self.unit("new.service"), OFF)
        self.assertEqual(self.host.starts["new-fallback.service"], 1)
        self.assertEqual(self.unit("new-fallback.service"), OFF)
        self.host.broken.clear()
        self.deploy()
        self.assertEqual(self.unit("new.service"), ON)
        self.assertEqual(self.files_of("old"), 0)
        self.assertEqual(self.deploy(), (0, 0))

    def test_filter_that_does_not_start_fails_closed_without_an_old_one(self):
        self.declare([authored("ordinary.service")], [unit("ordinary.service")])
        self.deploy()
        self.host.broken |= {"first.service", "second.service"}
        # A withdrawn unit that is no filter, then a filter that does not run.
        for name in ("first", "second"):
            with self.subTest(name=name):
                self.filter(name)
                with self.assertRaises(Conflict):
                    self.deploy()

                self.assertEqual(self.unit(f"{name}.service"), (True, False))
                self.assertIn(f"{name}-fallback.service", self.host.running)


class WithdrawnUnitTests(Harness):
    def withdraw(self, purge):
        """Withdraw each unit and file by a deployment or by a purge."""
        if purge:
            self.adapter().purge()

        self.declare()
        if not purge:
            self.deploy()

    def test_authored_unit_stops_before_its_file_goes(self):
        for purge in (False, True):
            with self.subTest(purge=purge):
                self.declare([authored(DEMO)], [unit(DEMO)])
                self.deploy()
                self.host.calls.clear()
                self.withdraw(purge)
                self.assertEqual(self.unit(DEMO), OFF)
                self.assertFalse(self.path(f"systemd/system/{DEMO}").exists())
                self.assertLess(
                    self.host.calls.index(("systemctl", "disable", "--now", DEMO)),
                    self.host.calls.index(("systemctl", "daemon-reload")),
                )

    def test_packaged_unit_returns_to_its_state_before_the_owner(self):
        self.run_unit("before.service")
        self.declare(units=[unit(PACKAGED), unit("before.service")])
        for purge in (False, True):
            with self.subTest(purge=purge):
                self.declare(units=[unit(PACKAGED), unit("before.service")])
                self.deploy()
                self.assertEqual(self.unit(PACKAGED), ON)
                if not purge:
                    self.declare()
                    self.assertEqual(
                        self.changes(),
                        [
                            f"~ disable {PACKAGED}, {BEFORE}",
                            f"~ stop {PACKAGED}, {BEFORE}",
                        ],
                    )

                self.withdraw(purge)
                self.assertEqual(self.unit(PACKAGED), OFF)
                self.assertEqual(self.unit("before.service"), ON)
                if not purge:
                    self.assertEqual(self.receipt()["state"], {})

    def test_running_unit_applies_the_withdrawal_after_its_files_went(self):
        name = "before.conf.d/60-demo-mark.conf"
        self.host.reads[PACKAGED] = [f"/etc/{name}"]
        self.run_unit(PACKAGED)
        self.run_unit("plain.service")
        for options, verb in (
            ({"reloads": "r-1"}, "reload"),
            ({"triggers": "t-1", "reloads": "r-1"}, "restart"),
        ):
            for purge in (False, True):
                with self.subTest(verb=verb, purge=purge):
                    self.declare(
                        [entry(name, "[Demo]\n")],
                        [unit(PACKAGED, **options), unit("plain.service")],
                    )
                    self.deploy()
                    self.host.calls.clear()
                    if not purge:
                        self.declare()
                        self.assertIn(f"~ {verb} {PACKAGED}, {BEFORE}", self.changes())

                    self.withdraw(purge)
                    self.deploy()
                    # Once, without the file, and never stopped.
                    self.assertEqual(self.host.running[PACKAGED][1], None)
                    self.assertEqual(
                        [
                            call
                            for call in self.host.calls
                            if call[1] in ("stop", "disable", "restart", "reload")
                        ],
                        [("systemctl", verb, PACKAGED)],
                    )
                    self.assertEqual(self.unit(PACKAGED), ON)

    def test_restart_repeats_only_when_it_did_not_happen(self):
        """A restart that ends the run took place, and one that fails did not."""
        restart = ("systemctl", "restart", PACKAGED)
        self.run_unit(PACKAGED)
        for error, repeats in ((SystemExit, 0), (Conflict, 1)):
            with self.subTest(error=error.__name__):
                self.declare(units=[unit(PACKAGED, triggers="t-1")])
                self.deploy()
                self.declare()
                with self.failing(*restart, error=error, after=error is SystemExit):
                    self.deploy()

                self.host.calls.clear()
                self.deploy()
                self.assertEqual(self.host.calls.count(restart), repeats)
                self.assertEqual(self.markers(), [])

    def test_unit_that_stops_is_never_reloaded_or_restarted(self):
        """One unit is authored. The other did not run before the owner."""
        names = (DEMO, "started.service")
        self.declare(
            [authored(DEMO)],
            [unit(name, triggers="t-1", reloads="r-1") for name in names],
        )
        self.deploy()
        self.declare()
        self.assertNotRegex("\n".join(self.changes()), "~ (reload|restart)")
        self.deploy()
        for name in names:
            self.assertEqual(self.count("reload", name), 0)
            self.assertEqual(self.count("restart", name), 0)
            self.assertEqual(self.unit(name), OFF)

    def test_session_unit_keeps_running_without_a_restart(self):
        """A restart of the network that carries the session ends the run."""
        name = "session.service"
        keeps = "keeps its withdrawn configuration until its next restart"
        self.run_unit(name)
        for purge in (False, True):
            with self.subTest(purge=purge):
                self.declare(units=[unit(name, triggers="1")])
                self.deploy()
                self.host.calls.clear()
                self.output.truncate(0)
                if not purge:
                    self.declare()
                    self.assertEqual(self.changes(), [f"- {name} {keeps}"])

                self.withdraw(purge)
                self.assertEqual(
                    [
                        call
                        for call in self.host.calls
                        if call[1] in ("restart", "stop", "disable")
                    ],
                    [],
                )
                self.assertIn(f"{name} {keeps}", self.output.getvalue())
                self.assertEqual(self.changes(), [])

    def test_purge_stops_the_session_units_last(self):
        names = ("session.service", PACKAGED, DEMO)
        self.declare([authored(DEMO)], map(unit, names))
        self.deploy()
        self.host.calls.clear()
        self.adapter().purge()
        stops = [call[-1] for call in self.host.calls if call[1] in ("stop", "disable")]
        self.assertEqual(stops[-1], "session.service")
        self.assertEqual(stops.index("session.service"), len(stops) - 2)
        self.assertEqual(set(stops), set(names))


if __name__ == "__main__":
    unittest.main()
