<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.receipts`

Record what an owner changed on a host.

The receipt is the only proof that a resource belongs to the owner. Each change writes an intent, makes the change, writes the record, and then clears the intent. So the next run can complete the record of an interrupted run.

Import from `host_engine.resources`. [All public names](api.md).

## `Owner`

```python
@dataclass(frozen=True)
class Owner:
    state: str
    name: str
    forget: str
    marker: str
    session_units: frozenset[str]
```

The project that owns the records, with the paths and names that it gives them.

Each owner has one state directory, and all its adapters share it.

- `state`: the host directory of the receipts, intents, markers and saved originals.
- `name`: the name in messages, such as `as before NAME`.
- `forget`: the command that drops a record. A message shows it with the record key.
- `marker`: a text in file names. A file with it belongs to the owner, also without a record.
- `session_units`: the units that carry the deploying session, such as a network service. A withdrawal does not restart one, because that can end the session. A purge stops them last.

No field has a default. A default would write state at a place that the project does not know.

Raise `Conflict` if a value would misplace or misjudge state:

- `state` is not an absolute path with at least two parts.
- `name`, `forget` or `marker` is empty.
- `session_units` is not a frozenset.

## `Receipt`

```python
class Receipt(TypedDict):
    version: int
    records: dict[str, FileRecord]
    triggers: dict[str, str]
    reloads: dict[str, str]
    state: dict[str, dict[str, Any]]
```

What an owner changed on the host, for one adapter.

- `version`: the format of the receipt.
- `records`: the written files by record key.
- `triggers`: the applied restart hash of each unit that has restart triggers.
- `reloads`: the applied reload hash of each unit that has reload triggers.
- `state`: other changed state by `<kind>:<name>`, such as a unit or a route. A subclass adds its own kinds.

## `file_key`

```python
def file_key(name: str) -> str
```

Return the record key of the entry `name` below `/etc`.

## `FileRecord`

```python
class FileRecord(TypedDict):
    kind: Literal['file']
    name: str
    path: str
    sha256: str
    mode: str
    uid: int
    gid: int
    unit: str | None
    dropin: bool
    original: str | None
```

A file that the owner wrote, with the state that it left.

- `kind`: always `file`.
- `name`: the name of the entry below `/etc`.
- `path`: the host path.
- `sha256`: the digest of the bytes, or of the target of a link.
- `mode`, `uid` and `gid`: the mode in octal digits, and the owner.
- `unit`: the unit that the file belongs to, or None. A withdrawal stops the unit or reloads systemd.
- `dropin`: whether the file is a drop-in of that unit, not the whole unit.
- `original`: the host path of the saved original, or None if the owner created the file.

No module exports this type. A signature above names it.
