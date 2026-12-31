"""A fake host for the tests of a group: systemd, Tailscale Serve, curl and
pacman.
"""

import collections
import copy
import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from host_engine import AdapterContext, Conflict, FakeNative, FakeProcess, Files
from host_engine.resources.assets import fingerprint
from host_engine.resources.group import GroupAdapter

__all__ = ["Host", "Machine"]


class Host(FakeNative):
    """A `FakeNative` that acts as the host below `root`.

    A unit loads files as in systemd: its unit file at `daemon-reload`, and the
    files that `reads` lists when it starts or reloads. Another command needs a
    method with its name in a subclass, with `_` for `-`.

    A test can read and set these attributes:

    - `enabled`: the enabled units.
    - `running`: the texts that each running unit loaded, its unit file first.
    - `loaded`: the unit files that systemd knows.
    - `starts`: how many times each unit started.
    - `absent`: the units that systemd does not find.
    - `broken`: the units that do not become active.
    - `accepting`: the sockets with `Accept=yes`.
    - `triggers`: the services that each socket starts.
    - `serve`: the target of each Tailscale Serve port.
    - `other_serve`: other parts of the Serve status, such as a route of a
      service.
    - `tailscale_down`: whether Tailscale fails.
    - `silent`: the addresses that do not answer curl.
    - `owners`: the pacman package that owns each path.
    - `versions`: the version of each package. The default is 1.0.
    - `missing`: the packages that are not installed.
    - `virtual`: the packages that another package provides.
    """

    def __init__(self, root: Path, reads: dict[str, list[str]]):
        super().__init__()
        self.root = root
        self.reads = reads
        self.enabled: set[str] = set()
        # What each running unit loaded: its unit file, then its other files.
        self.running: dict[str, list[str | None]] = {}
        self.loaded: dict[str, str | None] = {}
        # How often each unit started. systemd gives each start a new invocation.
        self.starts: collections.Counter[str] = collections.Counter()
        self.absent: set[str] = set()
        self.broken: set[str] = set()
        self.accepting: set[str] = set()
        self.triggers: dict[str, list[str]] = {}
        self.serve: dict[int, str] = {}
        # Parts of the Serve status beside the routes of this node.
        self.other_serve: dict[str, object] = {}
        self.tailscale_down = False
        self.silent: set[str] = set()
        self.owners: dict[str, str] = {}
        self.versions: dict[str, str] = {}
        self.missing: set[str] = set()
        self.virtual: set[str] = set()

    def text(self, name: str) -> str | None:
        """Return the text of the host path `name`, or None if it does not
        exist.
        """
        path = self.root / name.lstrip("/")

        return path.read_text() if path.exists() else None

    def files(self, unit: str) -> list[str | None]:
        """Return the texts of the files that `unit` reads."""
        return [self.text(name) for name in self.reads.get(unit, [])]

    def run(self, *args: str, check: bool = True, **kwargs: object) -> FakeProcess:
        """Record the command and run the method with its name.

        Raise `Conflict` if the command fails and `check` is set. Other keyword
        arguments are ignored.
        """
        self.calls.append(args)
        handler = getattr(self, args[0].replace("-", "_"))
        code, out = handler(*args[1:])
        if code and check:
            raise Conflict(f"fake native failed: {args}")

        return FakeProcess(stdout=out, returncode=code)

    def systemctl(self, *args: str) -> tuple[int, str]:
        """Act as `systemctl`. Return the exit status and the output."""
        verb, *units = [a for a in args if not a.startswith("--")]
        if verb == "daemon-reload":
            directory = self.root / "etc/systemd/system"
            self.loaded = {
                p.name: p.read_text() for p in directory.glob("*.*") if p.is_file()
            }

            return 0, ""

        name = units[0]
        if verb in ("show", "is-enabled", "is-active"):
            return self.query(verb, name)

        if verb == "enable":
            self.enabled.add(name)
        elif verb == "disable":
            self.enabled.discard(name)
            if "--now" in args:
                self.running.pop(name, None)
        elif verb == "stop":
            self.running.pop(name, None)
        elif verb == "restart" and self.refuses_restart(name):
            return 1, ""
        elif verb == "restart" or (verb == "start" and name not in self.running):
            self.start(name)
        elif verb == "reload":
            self.running[name][1:] = self.files(name)

        return 0, ""

    def refuses_restart(self, name: str) -> bool:
        """Return whether systemd refuses to restart `name`: a socket with
        `Accept=no` whose service runs.
        """
        return name not in self.accepting and any(
            unit in self.running for unit in self.triggers.get(name, [])
        )

    def start(self, name: str) -> None:
        """Start a unit. If it is in `broken`, start the units that its
        `OnFailure=` names.
        """
        self.starts[name] += 1
        text = self.loaded.get(name)
        if name not in self.broken:
            self.running[name] = [text, *self.files(name)]
            return

        self.running.pop(name, None)
        for line in (text or "").splitlines():
            if line.startswith("OnFailure="):
                for unit in line.removeprefix("OnFailure=").split():
                    self.systemctl("start", unit)

    def query(self, verb: str, name: str) -> tuple[int, str]:
        """Answer the `systemctl` verbs `show`, `is-enabled` and `is-active`
        for a unit.
        """
        enabled, active = name in self.enabled, name in self.running
        if verb == "is-enabled":
            return int(not enabled), ""

        if verb == "is-active":
            return 0 if active else 3, ""

        return 0, (
            f"LoadState={'not-found' if name in self.absent else 'loaded'}\n"
            f"ActiveState={'active' if active else 'inactive'}\n"
            f"UnitFileState={'enabled' if enabled else 'disabled'}\n"
            f"InvocationID={self.starts[name]}\n"
            f"Accept={'yes' if name in self.accepting else 'no'}\n"
            f"Triggers={' '.join(self.triggers.get(name, []))}\n"
        )

    def tailscale(self, _serve: str, *args: str) -> tuple[int, str]:
        """Act as `tailscale serve`. Return the exit status and the output."""
        if self.tailscale_down:
            return 1, ""

        if args == ("status", "--json"):
            web = {
                f"host.example.ts.net:{port}": {"Handlers": {"/": {"Proxy": target}}}
                for port, target in self.serve.items()
            }
            tcp = {str(port): {"HTTPS": True} for port in self.serve}

            return 0, json.dumps(
                {**({"TCP": tcp, "Web": web} if tcp else {}), **self.other_serve}
            )

        port = int(next(a for a in args if a.startswith("--https=")).split("=")[1])
        if args[-1] == "off":
            del self.serve[port]
        else:
            self.serve[port] = args[-1]

        return 0, ""

    def curl(self, *args: str) -> tuple[int, str]:
        """Act as curl. Return 22 for an address in `silent`, or else 0."""
        return (22 if args[-1] in self.silent else 0), ""

    def pacman(self, query: str, *args: str) -> tuple[int, str]:
        """Act as `pacman` for one query: `-Qqo`, `-T` or `-Q`."""
        name = args[-1]
        if query == "-Qqo":
            owner = self.owners.get(name)

            return (0, owner) if owner else (1, "")

        if query == "-T":
            return (127, name) if name in self.missing else (0, "")

        if name in self.missing | self.virtual:
            return 1, ""

        return 0, f"{name} {self.versions.get(name, '1.0')}"


class Machine:
    """A temporary host with the prepared assets of `manifest`, and the phases
    of its group.

    - `kind`: the adapter class of the consumer, which sets `owner`.
    - `root`: an empty directory.
    - `manifest`: the manifest of the group, with `assets`.
    - `reads`: the files that each unit reads, as in `Host`.

    The attribute `host` is the `Host`. `context` is the context of each
    adapter.
    """

    def __init__(
        self,
        kind: type[GroupAdapter],
        root: Path,
        manifest: Mapping[str, Any],
        reads: dict[str, list[str]],
    ):
        self.kind = kind
        self.root = root
        (root / "etc").mkdir()
        (root / "etc/group").write_text(f"root:x:{os.getgid()}:\n")
        assets = manifest["assets"]
        for file in assets["files"]:
            self.prepare(file["path"], file["text"] or "binary")

        for file in assets["stamped"]:
            stamp = fingerprint(self.prepare(file["path"], "model"))
            text = "".join(f"{line}\n" for line in [*file["lines"], stamp])
            self.prepare(file["receipt"], text).chmod(0o644)

        selector = root / assets["selector"]["path"].lstrip("/")
        selector.symlink_to(assets["selector"]["target"])
        self.host = Host(root, reads)
        self.context = AdapterContext()

    def prepare(self, name: str, text: str) -> Path:
        """Write the host path `name` with `text`, as an operator does. Return
        its real path.
        """
        path = self.root / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

        return path

    def adapter(self, manifest: Mapping[str, Any]) -> GroupAdapter:
        """Return a new adapter for `manifest` on this host."""
        files = Files(self.root, (os.getuid(), os.getgid()))

        return self.kind(copy.deepcopy(manifest), files, self.host, self.context)

    def deploy(self, manifest: Mapping[str, Any]) -> bool:
        """Run the phases of one deployment. Return False if the group is not
        ready.

        They are `preflight`, `withdraw` and, if the manifest has units,
        `converge`. Each phase gets a new adapter, as on a real host.
        """
        if not self.adapter(manifest).preflight():
            return False

        self.adapter(manifest).withdraw_undeclared()
        if manifest["units"]:
            self.adapter(manifest).converge()

        return True

    def uninstall(self, manifest: Mapping[str, Any]) -> None:
        """Run `purgecheck` and `purge`."""
        self.adapter(manifest).purge_check()
        self.adapter(manifest).purge()

    def native_state(self) -> dict[str, Any]:
        """Return what the host holds and runs, without the records of the
        owner.

        Compare two results to prove that a second run or a withdrawal changes
        nothing else.
        """
        etc = self.root / "etc"
        state = self.root / self.kind.owner.state.lstrip("/")

        return {
            "files": {
                str(p.relative_to(etc)): p.read_text()
                for p in etc.rglob("*")
                if p.is_file()
            },
            "running": copy.deepcopy(self.host.running),
            "loaded": dict(self.host.loaded),
            "enabled": set(self.host.enabled),
            "serve": dict(self.host.serve),
            "pending": sorted(p.name for p in state.glob("*.pending")),
        }
