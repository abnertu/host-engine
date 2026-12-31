<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.store`

Read the state of files, and name the pending markers of units.

`FileState` is the state of a path: its content, mode, UID and GID. A symlink has a fixed mode that no regular file has. `Content` is the kind and the value: the bytes of a file, or the target of a link.

Import from `host_engine.resources`. [All public names](api.md).

## `FileState`

```python
type FileState = tuple[Content, int, int, int]
```

## `upgrade_action`

```python
def upgrade_action(unit: str) -> str
```

Return the pending action that restarts `unit` after an upgrade of its package.

Before the upgrade, write the installed package and its version to the marker of this action. `Units.package_version` returns that text.

## `Content`

```python
type Content = tuple[Literal["file"], bytes] | tuple[Literal["link"], str]
```

No module exports this type. A signature above names it.
