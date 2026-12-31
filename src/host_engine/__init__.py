"""Build adapters that make a Linux host match a JSON manifest.

An adapter subclasses `BaseAdapter`, and `run_adapter_cli` runs one phase of
it.
"""

from importlib import import_module
from typing import TYPE_CHECKING

# These imports are for a type checker. `__getattr__` loads a name on first use,
# so that `host_engine.output` does not load the other modules.
if TYPE_CHECKING:
    from .base import BaseAdapter
    from .cli import (
        OPTIONAL_NOT_READY,
        Adapter,
        ExtraPhases,
        Purgeable,
        run_adapter_cli,
    )
    from .context import AdapterContext
    from .exceptions import Conflict, NotReady
    from .files import SYSTEMD_BASES, Files, assignments, ini, locale_gen, replace_keys
    from .io import (
        atomic_write,
        directory_fd,
        ensure_directory,
        read_managed,
        regular_file,
        remove_managed_file,
    )
    from .lock import operation_lock
    from .manifest import validate
    from .native import Native
    from .output import STYLES
    from .plan import Change, Kind, render
    from .progress import Look, Progress, Task
    from .service import BaseServiceAdapter
    from .system import (
        check_discard_support,
        ensure_subordinate_range,
        get_hostname,
        inspect_subordinate_range,
        ranges_overlap,
        remove_subordinate_range,
        set_hostname,
        subordinate_allocation,
    )
    from .systemd import Systemd
    from .testing import FakeNative, FakeProcess, write_executable
    from .toml import dump_toml, parse_toml

    __version__: str

__all__ = [
    "OPTIONAL_NOT_READY",
    "STYLES",
    "SYSTEMD_BASES",
    "Adapter",
    "AdapterContext",
    "BaseAdapter",
    "BaseServiceAdapter",
    "Change",
    "Conflict",
    "ExtraPhases",
    "FakeNative",
    "FakeProcess",
    "Files",
    "Kind",
    "Look",
    "Native",
    "NotReady",
    "Progress",
    "Purgeable",
    "Systemd",
    "Task",
    "assignments",
    "atomic_write",
    "check_discard_support",
    "directory_fd",
    "dump_toml",
    "ensure_directory",
    "ensure_subordinate_range",
    "get_hostname",
    "ini",
    "inspect_subordinate_range",
    "locale_gen",
    "operation_lock",
    "parse_toml",
    "ranges_overlap",
    "read_managed",
    "regular_file",
    "remove_managed_file",
    "remove_subordinate_range",
    "render",
    "replace_keys",
    "run_adapter_cli",
    "set_hostname",
    "subordinate_allocation",
    "validate",
    "write_executable",
]

# The modules that define the public names. `progress` is last, because it loads
# rich, and most programs show no progress display.
_MODULES = (
    "exceptions",
    "output",
    "plan",
    "context",
    "io",
    "lock",
    "manifest",
    "native",
    "files",
    "toml",
    "system",
    "systemd",
    "base",
    "service",
    "cli",
    "testing",
    "progress",
)

# A type checker that sees `__getattr__` accepts each name, also a wrong one.
if not TYPE_CHECKING:

    def __getattr__(name: str) -> object:
        if name == "__version__":
            from importlib.metadata import version

            value = version("host_engine")
        elif name in __all__:
            modules = (import_module(f".{module}", __name__) for module in _MODULES)
            value = next(
                vars(module)[name] for module in modules if name in vars(module)
            )
        else:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

        globals()[name] = value

        return value
