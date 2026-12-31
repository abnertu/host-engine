"""Build adapters that make a host match a declaration that Nix evaluated.

An adapter subclasses `BaseAdapter`, and `run_adapter_cli` runs one phase of
it.
"""

from importlib.metadata import version
from typing import TYPE_CHECKING

from .base import BaseAdapter
from .cli import Adapter, ExtraPhases, Purgeable, run_adapter_cli
from .context import AdapterContext
from .exceptions import Conflict, NotReady
from .files import Files, assignments, ini, locale_gen, replace_keys
from .io import (
    atomic_write,
    ensure_directory,
    read_managed,
    regular_file,
    remove_managed_file,
)
from .lock import operation_lock
from .manifest import validate
from .native import Native
from .output import STYLES
from .plan import Change, render
from .service import BaseServiceAdapter
from .system import (
    ensure_subordinate_range,
    inspect_subordinate_range,
    ranges_overlap,
    remove_subordinate_range,
    subordinate_allocation,
)
from .systemd import Systemd
from .testing import FakeNative, FakeProcess
from .toml import dump_toml, parse_toml

if TYPE_CHECKING:
    from .progress import Progress, Task

__version__ = version("host_engine")

__all__ = [
    "STYLES",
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
    "Native",
    "NotReady",
    "Progress",
    "Purgeable",
    "Systemd",
    "Task",
    "assignments",
    "atomic_write",
    "dump_toml",
    "ensure_directory",
    "ensure_subordinate_range",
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
    "subordinate_allocation",
    "validate",
]


# A type checker that sees `__getattr__` accepts each name, also a wrong one.
if not TYPE_CHECKING:

    def __getattr__(name: str) -> object:
        # `progress` loads rich, and most programs show no progress display.
        if name in ("Progress", "Task"):
            from . import progress

            return getattr(progress, name)

        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
