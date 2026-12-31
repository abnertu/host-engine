"""The files of an owner: records, adoption, withdrawal and recovery."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from owner import OWNER, Demo, Harness, entry

from host_engine import Conflict

BLOB = b"\x00binary\xff\xfe\n"


class FileHarness(Harness):
    def refuses(self, message):
        """The preflight stops with `message` and leaves `/etc` alone."""
        before = self.snapshot()
        with self.assertRaisesRegex(Conflict, message):
            self.adapter().preflight()

        self.assertEqual(self.snapshot(), before)

    def snapshot(self):
        return {
            str(path): (path.lstat().st_ino, path.lstat().st_mtime_ns)
            for path in (self.root / "etc").rglob("*")
        }


class FileTests(FileHarness):
    def test_entry_gets_its_mode_group_and_record(self):
        gid = os.getgid()
        self.path("group").write_text(f"root:x:{gid + 1}:\ndemo:x:{gid}:\n")
        self.declare([entry("foo/bar.conf", "x\n", mode="0640", group="demo")])
        self.deploy()
        info = self.path("foo/bar.conf").stat()
        self.assertEqual(self.path("foo/bar.conf").read_text(), "x\n")
        self.assertEqual((info.st_mode & 0o777, info.st_gid), (0o640, gid))
        record = self.receipt()["records"]["file:foo/bar.conf"]
        self.assertEqual(record["sha256"], hashlib.sha256(b"x\n").hexdigest())
        self.assertEqual(
            (record["mode"], record["uid"], record["gid"]), ("0640", os.getuid(), gid)
        )
        self.assertEqual(self.deploy(), (0, 0))

    def test_changed_mode_is_repaired(self):
        self.declare([entry("new.conf", "x\n")])
        self.deploy()
        self.path("new.conf").chmod(0o600)
        self.deploy()
        self.assertEqual(self.path("new.conf").stat().st_mode & 0o777, 0o644)

    def test_differing_unmanaged_file_needs_adopt(self):
        self.existing("hosts", "operator\n")
        self.declare([entry("hosts", "owner\n", adopt=False)])
        self.refuses("/etc/hosts .*adopt")

    def test_adoption_saves_the_original_and_withdrawal_restores_it(self):
        self.existing("hosts", "operator\n")
        self.path("hosts").chmod(0o600)
        self.declare([entry("hosts", "owner\n")])
        self.deploy()
        self.assertEqual(self.path("hosts").read_text(), "owner\n")
        self.assertIn("operator", self.original("hosts").read_text())
        self.assertEqual(self.original("hosts").stat().st_mode & 0o777, 0o600)
        self.declare()
        self.deploy()
        self.assertEqual(self.path("hosts").read_text(), "operator\n")
        self.assertEqual(self.path("hosts").stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.original("hosts").exists())
        self.assertNotIn("file:hosts", self.receipt()["records"])

    def test_identical_file_needs_no_adopt_and_stays_on_withdrawal(self):
        self.existing("hosts", "same\n")
        self.declare([entry("hosts", "same\n", adopt=False)])
        self.deploy()
        self.declare()
        self.deploy()
        self.assertEqual(self.path("hosts").read_text(), "same\n")

    def test_created_file_goes_on_withdrawal_and_a_missing_one_drops_its_record(self):
        self.declare([entry("new.conf", "x\n"), entry("gone.conf", "x\n")])
        self.deploy()
        self.path("gone.conf").unlink()
        self.declare()
        self.deploy()
        self.assertFalse(self.path("new.conf").exists())
        self.assertEqual(self.receipt()["records"], {})

    def test_package_file_created_after_preflight_is_adopted(self):
        self.declare([entry("demo.conf", "owner\n", adopt=False)])
        self.adapter().preflight()
        self.existing("demo.conf", "package default\n")
        self.host.owners["/etc/demo.conf"] = "demo"
        self.adapter().converge()
        self.assertEqual(self.path("demo.conf").read_text(), "owner\n")
        self.assertIn("package default", self.original("demo.conf").read_text())

    def test_other_file_created_after_preflight_is_runtime_drift(self):
        self.declare([entry("hosts", "owner\n", adopt=False)])
        self.adapter().preflight()
        self.existing("hosts", "operator\n")
        with self.assertRaisesRegex(Conflict, "/etc/hosts changed after preflight"):
            self.adapter().converge()

        self.assertEqual(self.path("hosts").read_text(), "operator\n")

    def test_drifted_withdrawn_file_stops_and_names_forget(self):
        self.declare([entry("new.conf", "x\n")])
        self.deploy()
        self.path("new.conf").write_text("edited\n")
        self.declare()
        self.refuses(f"{OWNER.forget} file:new.conf")

    def test_restore_warns_when_the_package_changed_since_adoption(self):
        self.existing("demo.conf", "package default\n")
        self.host.owners["/etc/demo.conf"] = "demo"
        self.host.versions["demo"] = "1.4"
        self.declare([entry("demo.conf", "owner\n")])
        self.deploy()
        self.host.versions["demo"] = "1.5"
        self.declare()
        self.deploy()
        self.assertEqual(self.path("demo.conf").read_text(), "package default\n")
        self.assertIn("predates demo 1.5", self.output.getvalue())

    def test_edited_declared_file_is_planned_as_drift_and_overwritten(self):
        self.declare([entry("new.conf", "x\n")])
        self.deploy()
        self.path("new.conf").write_text("edited\n")
        self.assertIn("~ /etc/new.conf (drifted, overwrite)", self.plan())
        self.deploy()
        self.assertEqual(self.path("new.conf").read_text(), "x\n")

    def test_plan_names_adoptions_restores_and_removals_without_content(self):
        self.existing("hosts", "operator\n")
        self.declare([entry("hosts", "declared-text\n"), entry("new.conf", "x\n")])
        lines = self.plan()
        self.assertIn("~ /etc/hosts (adopt, save original)", lines)
        self.assertIn("+ /etc/new.conf", lines)
        self.deploy()
        self.assertEqual(self.plan(), ["= /etc/hosts", "= /etc/new.conf"])
        self.declare()
        withdrawal = self.plan()
        self.assertRegex(
            "\n".join(withdrawal), r"~ /etc/hosts \(restore original from "
        )
        self.assertIn("~ /etc/new.conf (withdrawn, remove)", withdrawal)
        for line in lines + withdrawal:
            self.assertNotRegex(line, "operator|declared-text")

    def test_interrupted_write_keeps_the_original(self):
        self.deploy()
        self.existing("hosts", "operator\n")
        self.declare([entry("hosts", "owner\n")])
        with (
            patch.object(Demo, "save_receipt", side_effect=OSError("injected")),
            self.assertRaises(OSError),
        ):
            self.deploy()

        self.assertEqual(self.path("hosts").read_text(), "owner\n")
        self.deploy()
        self.assertIn("operator", self.original("hosts").read_text())
        self.declare()
        self.deploy()
        self.assertEqual(self.path("hosts").read_text(), "operator\n")

    def test_saved_original_without_content_stops_withdrawal(self):
        self.existing("hosts", "operator\n")
        self.declare([entry("hosts", "owner\n")])
        self.deploy()
        saved = json.loads(self.original("hosts").read_text())
        del saved["text"]
        self.original("hosts").write_text(json.dumps(saved))
        self.declare()
        with self.assertRaisesRegex(
            Conflict, "saved original of /etc/hosts is invalid"
        ):
            self.deploy()

        self.assertEqual(self.path("hosts").read_text(), "owner\n")

    def test_drop_in_only_writes_reloads_systemd_and_withdraws_its_file(self):
        name = "systemd/system/getty@tty1.service.d/overrides.conf"
        dropin = entry(name, "[Service]\n", unit="getty@tty1.service", dropin=True)
        self.declare([dropin])
        self.deploy()
        dropin["text"] += "# changed\n"
        self.deploy()
        self.declare()
        self.deploy()
        self.assertFalse(self.path(name).exists())
        # systemd reads the files three times, and no command names the unit.
        commands = [call for call in self.host.calls if call[0] == "systemctl"]
        self.assertEqual(commands, [("systemctl", "daemon-reload")] * 3)
        self.assertEqual(self.markers(), [])


class BinaryAndLinkTests(FileHarness):
    """A `source` entry copies bytes. A `target` entry is a symlink that the
    engine never follows."""

    def setUp(self):
        super().setUp()
        self.store = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.store / "blob").write_bytes(BLOB)

    def blob(self, **options):
        return entry("blob.bin", None, source=str(self.store / "blob"), **options)

    def link(self, name, target, **options):
        return entry(name, None, target=target, **options)

    def test_binary_source_is_copied_byte_identical_and_repeat_is_quiet(self):
        self.declare([self.blob(mode="0600")])
        self.deploy()
        self.assertEqual(self.path("blob.bin").read_bytes(), BLOB)
        self.assertEqual(self.path("blob.bin").stat().st_mode & 0o777, 0o600)
        before = self.snapshot()
        self.assertEqual(self.plan(), ["= /etc/blob.bin"])
        self.deploy()
        self.assertEqual(self.snapshot(), before)

    def test_adopted_binary_original_is_restored_byte_identical(self):
        self.path("blob.bin").write_bytes(b"\x00old\xff")
        self.path("blob.bin").chmod(0o600)
        self.declare([self.blob()])
        self.deploy()
        self.assertEqual(self.path("blob.bin").read_bytes(), BLOB)
        self.declare()
        self.deploy()
        self.assertEqual(self.path("blob.bin").read_bytes(), b"\x00old\xff")
        self.assertEqual(self.path("blob.bin").stat().st_mode & 0o777, 0o600)

    def test_target_entry_links_without_following_and_withdraws(self):
        (self.root / "srv").mkdir()
        links = {"dangling": "/missing/file", "directory": "/srv"}
        self.declare([self.link(*item) for item in links.items()])
        self.deploy()
        for name, target in links.items():
            self.assertEqual(os.readlink(self.path(name)), target)

        self.assertEqual(self.plan(), ["= /etc/dangling", "= /etc/directory"])
        self.assertEqual(self.deploy(), (0, 0))
        self.declare()
        self.deploy()
        for name in links:
            self.assertFalse(os.path.lexists(self.path(name)))

        self.assertTrue((self.root / "srv").is_dir())

    def test_changed_link_is_restored_and_a_changed_withdrawn_link_stops(self):
        target = "/usr/share/zoneinfo/UTC"
        zone = self.path("zone")

        def relink():
            zone.symlink_to("/elsewhere")

        def same_bytes():
            """A file with the mode and the bytes of the link is not that link."""
            zone.write_text(target)
            zone.chmod(0o777)

        self.declare([self.link("zone", target)])
        self.deploy()
        for damage in (relink, same_bytes):
            with self.subTest(damage=damage.__name__):
                zone.unlink()
                damage()
                self.assertEqual(self.plan(), ["~ /etc/zone (drifted, overwrite)"])
                self.deploy()
                self.assertEqual(os.readlink(zone), target)

        zone.unlink()
        relink()
        self.declare()
        self.refuses(f"{OWNER.forget} file:zone")

    def test_existing_links_need_adopt_and_come_back(self):
        stub = "../run/systemd/resolve/stub-resolv.conf"
        self.path("resolv.conf").symlink_to(stub)
        for refused in (
            entry("resolv.conf", "nameserver 1.1.1.1\n", adopt=False),
            self.link("resolv.conf", "/run/other", adopt=False),
        ):
            self.declare([refused])
            self.refuses("set adopt = true")

        self.existing("hosts", "operator\n")
        self.declare(
            [
                entry("resolv.conf", "nameserver 1.1.1.1\n"),
                self.link("hosts", "/srv/hosts"),
            ]
        )
        self.deploy()
        self.assertEqual(self.path("resolv.conf").read_text(), "nameserver 1.1.1.1\n")
        self.assertEqual(os.readlink(self.path("hosts")), "/srv/hosts")
        self.declare()
        self.deploy()
        self.assertEqual(os.readlink(self.path("resolv.conf")), stub)
        self.assertFalse(self.path("hosts").is_symlink())
        self.assertEqual(self.path("hosts").read_text(), "operator\n")

    def test_interrupted_link_write_is_recorded_on_the_next_run(self):
        self.declare([self.link("zone", "/usr/share/zoneinfo/UTC")])
        self.deploy()
        receipt = self.receipt()
        record = receipt["records"].pop("file:zone")
        (self.state / "receipts/core.json").write_text(json.dumps(receipt))
        (self.state / "receipts/core.intent").write_text(
            json.dumps({"op": "write", "key": "file:zone", "record": record})
        )
        self.deploy()
        self.assertEqual(self.receipt()["records"]["file:zone"], record)

    def test_paths_that_are_neither_file_nor_link_stop(self):
        self.path("dir.conf").mkdir()
        self.declare([entry("dir.conf", "x\n")])
        self.refuses("/etc/dir.conf is not a regular file or symlink")
        self.declare([entry("fifo.conf", "x\n")])
        self.deploy()
        self.path("fifo.conf").unlink()
        os.mkfifo(self.path("fifo.conf"))
        self.declare()
        self.refuses("/etc/fifo.conf is not a regular file or symlink")

    def test_target_that_resolves_into_the_store_stops(self):
        (self.root / "nix/store/abc-x").mkdir(parents=True)
        (self.root / "usr/share").mkdir(parents=True)
        (self.root / "usr/share/profile").symlink_to(self.root / "nix/store/abc-x")
        stored = self.link("profile", "/usr/share/profile")
        self.declare([stored])
        self.refuses("/etc/profile.*resolves into the Nix store")
        # A recorded entry is checked too.
        self.declare([self.link("profile", "/srv")])
        self.deploy()
        self.declare([stored])
        self.refuses("/etc/profile.*resolves into the Nix store")


if __name__ == "__main__":
    unittest.main()
