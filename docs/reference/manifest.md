<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.manifest`

Check a manifest from Nix against the `TypedDict` that the adapter expects.

Import from `host_engine`. [All public names](api.md).

## `validate`

```python
def validate[T](schema: type[T], data: Any, name: str = "manifest") -> T
```

Return `data` as the type `schema` if its keys match exactly.

`schema` is a `TypedDict`. The check covers the top-level keys only, not the types of the values. `name` names the manifest in the message.

Raise `Conflict` if `data` is not an object, or if a key is missing or unknown. The message names each such key. The adapter then stops before it reads a value that Nix and the adapter understand differently.
