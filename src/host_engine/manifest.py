"""Check a manifest from Nix against the `TypedDict` that the adapter expects."""

from __future__ import annotations

from typing import Any, cast

from .exceptions import Conflict


def validate[T](schema: type[T], data: Any, name: str = "manifest") -> T:
    """Return `data` as the type `schema` if its keys match exactly.

    `schema` is a `TypedDict`. The check covers the top-level keys only, not
    the types of the values. `name` names the manifest in the message.

    Raise `Conflict` if `data` is not an object, or if a key is missing or
    unknown. The message names each such key. The adapter then stops before it
    reads a value that Nix and the adapter understand differently.
    """
    if not isinstance(data, dict):
        raise Conflict(f"{name} is not a JSON object")

    keys = set(cast("dict[str, Any]", data))
    required: frozenset[str] = getattr(schema, "__required_keys__", frozenset())
    optional: frozenset[str] = getattr(schema, "__optional_keys__", frozenset())
    missing = sorted(required - keys)
    unknown = sorted(keys - required - optional)
    if missing or unknown:
        details = [
            *(["missing " + ", ".join(missing)] if missing else []),
            *(["unknown " + ", ".join(unknown)] if unknown else []),
        ]
        raise Conflict(f"{name} does not match the adapter: {'; '.join(details)}")

    return cast(T, data)
