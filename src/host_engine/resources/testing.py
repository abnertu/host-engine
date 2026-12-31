# pyright: standard
"""A fake host for group tests: systemd, Tailscale Serve, curl and pacman."""

import collections
import copy
import json
import os
from pathlib import Path

from host_engine import AdapterContext, Conflict, FakeNative, FakeProcess, Files
from host_engine.resources.assets import fingerprint
from host_engine.resources.group import GroupAdapter

__all__ = ["Host", "Machine"]


class Host(FakeNative):
    """Units load files as systemd does: a unit file at `daemon-reload`, and
    the files in `reads` when the unit starts or reloads."""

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
        self.serve: dict[int, str] = {}
        # Parts of the Serve status beside the routes of this node.
        self.other_serve: dict[str, object] = {}
        self.tailscale_down = False
        self.silent: set[str] = set()
        self.owners: dict[str, str] = {}

    def text(self, name: str) -> str | None:
        path = self.root / name.lstrip("/")
        return path.read_text() if path.exists() else None

    def files(self, unit: str) -> list[str | None]:
        return [self.text(name) for name in self.reads.get(unit, [])]

    def run(self, *args, check=True, **kwargs):
        self.calls.append(args)
        handler = getattr(self, args[0].replace("-", "_"))
        code, out = handler(*args[1:])
        if code and check:
            raise Conflict(f"fake native failed: {args}")

        return FakeProcess(stdout=out, returncode=code)

    def systemctl(self, *args):
        verb, *units = [a for a in args if not a.startswith("--")]
        if verb == "daemon-reload":
            directory = self.root / "etc/systemd/system"
            self.loaded = {p.name: p.read_text() for p in directory.glob("*.service")}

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
        elif verb == "restart" or (verb == "start" and name not in self.running):
            self.running[name] = [self.loaded.get(name), *self.files(name)]
            self.starts[name] += 1
        elif verb == "reload":
            self.running[name][1:] = self.files(name)

        return 0, ""

    def query(self, verb, name):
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
        )

    def tailscale(self, _serve, *args):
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

    def curl(self, *args):
        return (22 if args[-1] in self.silent else 0), ""

    def pacman(self, query, name):
        owner = self.owners.get(name)
        if query == "-Qqo":
            return (0, owner) if owner else (1, "")

        return 0, f"{name} 1.0"


class Machine:
    """A temporary host with the prepared assets of `manifest`.

    `kind` is the adapter class of the consumer, with its owner.
    """

    def __init__(
        self,
        kind: type[GroupAdapter],
        root: Path,
        manifest: dict,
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
        path = self.root / name.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

        return path

    def adapter(self, manifest):
        files = Files(self.root, (os.getuid(), os.getgid()))
        return self.kind(copy.deepcopy(manifest), files, self.host, self.context)

    def deploy(self, manifest):
        """The phases of one deployment; False when the group is not ready."""
        if not self.adapter(manifest).preflight():
            return False

        self.adapter(manifest).withdraw_undeclared()
        if manifest["units"]:
            self.adapter(manifest).converge()

        return True

    def uninstall(self, manifest):
        self.adapter(manifest).purge_check()
        self.adapter(manifest).purge()

    def native_state(self):
        """What the host runs and holds, without the records of the owner."""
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
