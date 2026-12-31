<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.etc`

Converge and withdraw the files below `/etc`.

Import from `host_engine.resources`. [All public names](api.md).

## `named_units`

```python
def named_units(text: str | None, key: str) -> set[str]
```

Return the units that the lines `<key>=` of the unit file `text` name.

`key` is a setting such as `OnFailure`. An empty line does not reset the set, as it does in systemd.
