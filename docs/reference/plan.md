<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.plan`

The plan of an adapter: what `converge` would change.

`Kind` is the marker of a plan line. `Change` describes each marker.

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

## `Kind`

```python
type Kind = Literal["=", "~", "+", "!", "-"]
```

## `render`

```python
def render(
    changes: Iterable[Change],
    name: str,
    *,
    color: bool = False,
    verbose: bool = False,
) -> str
```

Return one line for each change, then a summary line.

The `=` lines need `verbose`. The summary counts the `~` and `+` lines as changes and the `=` lines as unchanged. `name` is the name of the adapter in it.
