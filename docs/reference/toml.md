<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.toml`

Read and write TOML with the standard library only.

Import from `host_engine`. [All public names](api.md).

## `dump_toml`

```python
def dump_toml(data: dict[str, Any]) -> str
```

Return `data` as TOML text.

In each table, plain keys come first, then tables, then arrays of tables. Comments and the layout of an earlier file are not kept.

It supports strings, integers, floats, Booleans, lists and dictionaries. Raise `TypeError` for another type. Raise `ValueError` for a string or a key with a surrogate character, which TOML cannot hold.

## `parse_toml`

```python
def parse_toml(content: str | bytes) -> dict[str, Any]
```

Return the tables of TOML text. Bytes must be UTF-8.

Raise `ValueError` for text that is not valid TOML or not UTF-8.
