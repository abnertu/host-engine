"""Read and write TOML with the standard library only."""

from __future__ import annotations

import math
import re
import tomllib
from typing import Any, cast


def _format_key(key: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]+", key):
        return key

    return _dump_string(key)


# TOML 1.0 forbids each control character other than tab in a basic string.
STRING_ESCAPES = {
    **{chr(code): f"\\u{code:04X}" for code in (*range(0x20), 0x7F)},
    "\\": "\\\\",
    '"': '\\"',
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def _dump_string(text: str) -> str:
    if any("\ud800" <= char <= "\udfff" for char in text):
        raise ValueError("a TOML string cannot hold a surrogate character")

    return '"' + "".join(STRING_ESCAPES.get(char, char) for char in text) + '"'


def _dump_value(val: Any) -> str:
    match val:
        case bool():
            return "true" if val else "false"
        case int():
            return str(val)
        case float():
            text = str(val)
            is_toml = "." in text or "e" in text or not math.isfinite(val)

            return text if is_toml else f"{text}.0"
        case str():
            return _dump_string(val)
        case list():
            items = [_dump_value(item) for item in cast("list[Any]", val)]
            return f"[{', '.join(items)}]"
        case dict():
            pairs = cast("dict[str, Any]", val).items()
            items = [
                f"{_format_key(key)} = {_dump_value(value)}" for key, value in pairs
            ]

            return f"{{{', '.join(items)}}}"
        case _:
            raise TypeError(f"Unsupported TOML value type: {type(val)}")


def _is_table_array(val: Any) -> bool:
    items = cast("list[Any]", val) if isinstance(val, list) else []
    return bool(items) and all(isinstance(item, dict) for item in items)


def _header(path: list[str], *, array: bool) -> str:
    dotted = ".".join(_format_key(part) for part in path)
    return f"[[{dotted}]]" if array else f"[{dotted}]"


def _open_section(lines: list[str], header: str) -> None:
    if lines and lines[-1] != "":
        lines.append("")

    lines.append(header)


def _dump_table(data: dict[str, Any], path: list[str]) -> list[str]:
    """Plain keys first, then sub-tables, then arrays of tables."""
    lines = [
        f"{_format_key(key)} = {_dump_value(value)}"
        for key, value in data.items()
        if not isinstance(value, dict) and not _is_table_array(value)
    ]
    for key, value in data.items():
        if isinstance(value, dict):
            _open_section(lines, _header([*path, key], array=False))
            lines += _dump_table(cast("dict[str, Any]", value), [*path, key])

    for key, value in data.items():
        if _is_table_array(value):
            for item in cast("list[dict[str, Any]]", value):
                _open_section(lines, _header([*path, key], array=True))
                lines += _dump_table(item, [*path, key])

    return lines


def dump_toml(data: dict[str, Any]) -> str:
    """Return `data` as TOML text.

    In each table, plain keys come first, then tables, then arrays of tables.
    Comments and the layout of an earlier file are not kept.

    It supports strings, integers, floats, Booleans, lists and dictionaries.
    Raise `TypeError` for another type. Raise `ValueError` for a string or a
    key with a surrogate character, which TOML cannot hold.
    """
    lines = _dump_table(data, [])
    res = "\n".join(lines)

    return res + "\n" if res and not res.endswith("\n") else res


def parse_toml(content: str | bytes) -> dict[str, Any]:
    """Return the tables of TOML text. Bytes must be UTF-8.

    Raise `ValueError` for text that is not valid TOML or not UTF-8.
    """
    if isinstance(content, bytes):
        content = content.decode("utf-8")

    return tomllib.loads(content)
