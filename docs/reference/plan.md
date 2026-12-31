<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.plan`

The plan of an adapter: what `converge` would change.

Import from `host_engine`. [All public names](api.md).

## `Change`

```python
@dataclass(frozen=True)
class Change:
    kind: Kind
    text: str
```

One line of a plan. `text` names the resource.

`kind` is one of these markers:

- `=`: no change
- `~`: a change
- `+`: an addition
- `!`: a conflict
- `-`: a skipped resource or a note

## `render`

```python
def render(changes: Iterable[Change], name: str, *, color: bool = False) -> str
```

Return one line for each change, then a summary line.

The summary counts the `~` and `+` lines. `name` is the name of the adapter in it.

## `Kind`

```python
Kind = Literal["=", "~", "+", "!", "-"]
```

No module exports this type. A signature above names it.
