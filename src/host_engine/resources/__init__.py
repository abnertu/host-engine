"""Typed native resources: files, units, routes and prepared assets, with their receipts.

An adapter gets the resources that Nix declares. It converges them, records
what it changed, and withdraws what the declaration no longer holds.
"""

from .etc import named_units
from .group import GroupAdapter, run_group
from .receipts import Owner, Receipt, file_key
from .schema import (
    Assets,
    Check,
    EtcEntry,
    GroupRequest,
    Resources,
    Route,
    UnitEntry,
)
from .store import FileState, upgrade_action
from .units import Units

__all__ = [
    "Assets",
    "Check",
    "EtcEntry",
    "FileState",
    "GroupAdapter",
    "GroupRequest",
    "Owner",
    "Receipt",
    "Resources",
    "Route",
    "UnitEntry",
    "Units",
    "file_key",
    "named_units",
    "run_group",
    "upgrade_action",
]
