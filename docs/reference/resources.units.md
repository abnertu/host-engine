<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.resources.units`

Converge, restart and withdraw systemd units together with their files.

Import from `host_engine.resources`. [All public names](api.md).

## `Units`

```python
class Units[R: Resources](Etc[R]):
    owner: Owner
    receipt_name: str
    marker_prefix = ""
    forget_prefix = ""

    def __init__(
        self,
        desired: Mapping[str, Any],
        files: Files | None = None,
        native: Native | None = None,
        context: AdapterContext | None = None,
    )
```

The files and units of one receipt, for an adapter with phases of its own.

A subclass sets `owner` and `receipt_name`. The class attributes keep two adapters of one owner apart:

- `receipt_name`: the name of the receipt file. `core` is reserved for the one adapter without a marker prefix. A group hands over a unit that core declares.
- `marker_prefix`: the start of each marker name of this adapter.
- `forget_prefix`: the start of each record key in the command that drops a record.

A `converge` calls the methods in this order:

1. `recover_intent`, then `check_etc`.
2. `write_entry` for each file.
3. `reload_systemd`.
4. `start_unit` for each unit to start.
5. `restart_units`.

The constructor raises `Conflict` if the class sets no `owner`. The host needs pacman, which names the package of a file or a unit.

It inherits the members of [`BaseAdapter`](base.md#baseadapter).

### `Units.start_unit`

```python
def start_unit(self, unit: UnitEntry) -> None
```

Enable and start a unit.

For a packaged unit, it first records the enabled and active state, which a withdrawal restores. A unit that starts now needs no restart for its triggers. Raise `Conflict` as `converge_unit` does.

### `Units.unit_text`

```python
def unit_text(self, name: str) -> str
```

Return the declared text of the whole unit file of `name`, or an empty string.

### `Units.before_network`

```python
def before_network(self, name: str) -> bool
```

Return whether an authored unit runs before the network, as a packet filter does.

Such a unit names `network-pre.target` in `Before=`.

### `Units.start_before_withdrawal`

```python
def start_before_withdrawal(self) -> None
```

Start each new unit that runs before the network, with the files that it needs.

Call it before a withdrawal. A renamed packet filter is then active before its old unit stops. It also writes the unit that `OnFailure=` names, because the next boot can need it.

Raise `Conflict` if the new unit does not start. The old filter then stays active.

### `Units.withdrawn_filters`

```python
def withdrawn_filters(self) -> list[str]
```

Return the running units that filter packets and that this deployment withdraws.

### `Units.stop_failed_filter`

```python
def stop_failed_filter(self, name: str, fallbacks: set[str]) -> None
```

Stop a new packet filter that did not start while the old one still runs.

Its fallback drops each new connection, also after a boot while the unit is enabled. So the fallbacks stop too. The files and records stay, and the next deployment tries again.

### `Units.reload_systemd`

```python
def reload_systemd(self) -> None
```

Run `daemon-reload` if a unit file or a drop-in changed.

### `Units.restart_units`

```python
def restart_units(self) -> None
```

Restart or reload each running unit whose files, triggers or package changed.

A restart also applies changed reload triggers. The applied hashes are saved before the restart, because a restart can end the session that runs the deployment. A marker lets the next run see whether systemd took the restart. A restart that fails stays pending.

### `Units.restart_and_settle`

```python
def restart_and_settle(self, unit: UnitEntry) -> None
```

Restart one unit, with its hashes recorded before the restart.

If the restart fails, the reasons to restart are restored, and the `Conflict` passes through.

### `Units.invocation`

```python
def invocation(self, name: str) -> str
```

Return the systemd `InvocationID` of the present or last run of `name`.

### `Units.lost_restart`

```python
def lost_restart(self, name: str) -> bool
```

Return whether an earlier run recorded a restart of `name` that systemd never did.

### `Units.forget_withdrawn_units`

```python
def forget_withdrawn_units(self, declared: dict[str, UnitEntry]) -> None
```

Drop the hashes and the markers of each unit that is not in `declared`.

### `Units.settle`

```python
def settle(self, unit: UnitEntry) -> None
```

Record that the running `unit` has all that the owner applied.

### `Units.record_applied`

```python
def record_applied(self, unit: UnitEntry) -> None
```

Record the hashes of `unit`, and clear its restart, reload and upgrade markers.

### `Units.changed`

```python
def changed(
    self,
    kind: Literal['triggers', 'reloads'],
    name: str,
    wanted: str | None,
) -> bool
```

Return whether the hash `wanted` of `name` is set and differs from the applied one.

### `Units.apply`

```python
def apply(
    self,
    kind: Literal['triggers', 'reloads'],
    name: str,
    wanted: str | None,
) -> None
```

Record `wanted` as the applied hash of `name`, or drop the hash if it is None.

### `Units.stopping_triggers`

```python
def stopping_triggers(self, name: str) -> list[str] | None
```

Return the units that a restart of `name` must stop, or None for a plain restart.

systemd refuses to restart a socket with `Accept=no` while its service runs. A socket with `Accept=yes` restarts and keeps its connections.

### `Units.restart_unit`

```python
def restart_unit(self, name: str) -> None
```

Restart `name`. For a socket, first stop the units that it triggers, then start them again.

Prefer `restart_and_settle`, which also records the applied hashes.

### `Units.saved_triggered`

```python
def saved_triggered(self, name: str) -> list[str] | None
```

Return the units that an interrupted socket restart still has to start, or None.

Raise `Conflict` if the marker is not valid.

### `Units.start_socket`

```python
def start_socket(self, name: str, triggered: list[str]) -> None
```

Start the socket `name`, then the units `triggered`.

### `Units.upgraded`

```python
def upgraded(self, unit: UnitEntry) -> bool
```

Return whether the package of `unit` changed since its upgrade marker.

### `Units.plan_restart`

```python
def plan_restart(self, unit: UnitEntry) -> list[Change]
```

Return the changes of one declared unit: enable, start, restart or reload.

### `Units.plan_takeover`

```python
def plan_takeover(self, unit: UnitEntry) -> list[Change]
```

Return the start of a packaged unit that its earlier owner stops first.

Core and each group converge apart, and only one of them declares a unit at a time. An adapter that still has a record of the unit withdraws it in the same deployment.

### `Units.restart_reason`

```python
def restart_reason(self, unit: UnitEntry, authored: EtcEntry | None) -> str | None
```

Return why convergence restarts a running unit, or None.

`authored` is the entry of its whole unit file, or None.

### `Units.reload_reason`

```python
def reload_reason(self, unit: UnitEntry, authored: EtcEntry | None) -> str | None
```

Return why convergence reloads a running unit that it does not restart, or None.

`authored` is the entry of its whole unit file, or None.

### `Units.restart_label`

```python
def restart_label(self, name: str) -> str
```

Return the words of a plan line for a restart of `name`.

### `Units.purge_units`

```python
def purge_units(self, network: bool) -> None
```

Disable the authored units, and restore the packaged ones.

`network` selects the units in `Owner.session_units`, or else all other units. Purge the session units last, because their stop can end the session.

### `Units.unit_file`

```python
def unit_file(self, name: str) -> EtcEntry | None
```

Return the declared entry of the whole unit file of `name`, or None.

### `Units.packaged`

```python
def packaged(self, name: str) -> bool
```

Return whether the declaration has no whole unit file of `name`, so a package supplies it.

### `Units.unit_changes`

```python
def unit_changes(self, key: str) -> list[str]
```

Return the verbs `disable` and `stop` that restore the recorded state of a packaged unit.

`key` is the record key `unit:<name>`.

### `Units.restore_unit`

```python
def restore_unit(self, key: str) -> None
```

Return a packaged unit to its state before the owner, and drop its record.

### `Units.withdraw_units`

```python
def withdraw_units(self) -> None
```

Restore each packaged unit that the manifest no longer starts.

### `Units.plan_withdrawn_units`

```python
def plan_withdrawn_units(self, handed: frozenset[str] = frozenset()) -> list[Change]
```

Return the changes of the withdrawn units, in the order that they happen.

`handed` holds the units that core restarts or reloads later.

### `Units.ran_before`

```python
def ran_before(self, name: str) -> bool
```

Return whether a withdrawn unit ran before the owner, so it stays active.

### `Units.keeps_running`

```python
def keeps_running(self, name: str) -> bool
```

Return whether a withdrawn unit runs and its withdrawal does not stop it.

### `Units.marked_units`

```python
def marked_units(self, action: str) -> set[str]
```

Return the units with a pending marker that starts with `action`, such as `reload-`.

### `Units.reloads_withdrawn`

```python
def reloads_withdrawn(self, declared: set[str]) -> list[str]
```

Return the withdrawn units to reload: they have reload triggers and keep running.

`declared` holds the names of the declared units. A unit that restarts needs no reload.

### `Units.restarts_withdrawn`

```python
def restarts_withdrawn(self, declared: set[str]) -> list[str]
```

Return the withdrawn units to restart: they have restart triggers and keep running.

`declared` holds the names of the declared units.

### `Units.restart_withdrawn`

```python
def restart_withdrawn(self, declared: set[str]) -> None
```

Restart each withdrawn unit that keeps running, after its files went.

The unit then drops the withdrawn configuration. A session unit is not restarted, because that can end the session. A result line tells the operator.

### `Units.reload_withdrawn`

```python
def reload_withdrawn(self, declared: set[str]) -> None
```

Reload each withdrawn unit with reload triggers that keeps running, after its files went.

The unit then drops the withdrawn configuration.

### `Units.unmanaged_hint`

```python
@property
def unmanaged_hint(self) -> str
```

What a message tells the operator to do about an unmanaged file. A subclass can override it.

### `Units.entry_files`

```python
def entry_files(self, entry: EtcEntry) -> Files
```

Return the `Files` that write `entry`: the user of the adapter and the group of the entry.

Raise `Conflict` if the group is not in `/etc/group`.

### `Units.desired_content`

```python
def desired_content(self, entry: EtcEntry) -> Content
```

Return the content that `entry` declares: a text, the bytes of a source, or a link target.

Raise `Conflict` if the source is not a readable file.

### `Units.entry_mode`

```python
@staticmethod
def entry_mode(entry: EtcEntry) -> int
```

Return the declared mode of `entry`, or the fixed mode of a link.

### `Units.matches`

```python
def matches(self, entry: EtcEntry, files: Files) -> bool
```

Return whether the path of `entry` holds its content, mode, user and group.

### `Units.same_content`

```python
def same_content(self, entry: EtcEntry) -> bool
```

Return whether the path of `entry` holds its content, with any mode and owner.

### `Units.rewritten`

```python
def rewritten(self, entry: EtcEntry) -> bool
```

Return whether convergence changes a file that the owner wrote before.

### `Units.write_content`

```python
def write_content(self, entry: EtcEntry, files: Files) -> bool
```

Write the content of `entry` through `files`. Return whether the file changed.

It writes no record. Use `write_entry` for a managed change.

### `Units.check_target`

```python
def check_target(self, entry: EtcEntry) -> None
```

Raise `Conflict` if `entry` is a link that resolves into the Nix store.

### `Units.recorded`

```python
@staticmethod
def recorded(record: FileRecord, current: FileState) -> bool
```

Return whether `current` is the state that `record` describes.

### `Units.desired_entries`

```python
def desired_entries(self) -> dict[str, EtcEntry]
```

Return the declared entries by their record key.

### `Units.withdrawn`

```python
def withdrawn(self, purge: bool = False) -> list[FileRecord]
```

Return the records that the manifest no longer declares, or all of them on `purge`.

A whole unit comes before the other files, and before the unit that its `OnFailure=` names. If the run stops in between, no enabled unit lacks a file or a fallback at the next boot.

### `Units.package_owner`

```python
def package_owner(self, name: str) -> tuple[str, str] | None
```

Return the pacman package that owns the path `name` and its version, or None.

### `Units.check_withdrawn`

```python
def check_withdrawn(self, record: FileRecord) -> None
```

Raise `Conflict` if a withdrawn file changed since the owner wrote it.

The message names the command that drops the record.

### `Units.interrupted_write`

```python
def interrupted_write(self, key: str, current: FileState) -> bool
```

Return whether an earlier run wrote `current` and stopped before its record.

### `Units.check_declared`

```python
def check_declared(self, entry: EtcEntry, converging: bool) -> None
```

Raise `Conflict` if the path of `entry` holds a file that must not be replaced.

A file without a record can be replaced in these cases:

- It already has the declared content.
- The entry sets `adopt`, or `replaces` holds its digest.
- An interrupted run wrote it.

During convergence, a package can also have brought the file after the preflight.

### `Units.check_host`

```python
def check_host(self) -> None
```

Raise `Conflict` on a host that the owner must not change. A subclass overrides this.

### `Units.before_change`

```python
def before_change(self, path: str) -> None
```

Mark the work that a change of `path` needs, before the change. A subclass overrides this.

### `Units.check_etc`

```python
def check_etc(self, converging: bool, purge: bool = False) -> None
```

Check each withdrawn and each declared file before a change.

`converging` accepts a file that a package brought after the preflight. `purge` checks all records and no declaration. Raise `Conflict` as `check_host`, `check_withdrawn` and `check_declared` do.

### `Units.clear_intent`

```python
def clear_intent(self) -> None
```

Remove the intent after its change and its record are complete.

### `Units.recover_intent`

```python
def recover_intent(self) -> None
```

Complete the record of a change that an earlier run interrupted.

Call it before the first change of a run. Otherwise the next intent replaces the old one.

### `Units.saved_original`

```python
def saved_original(self, record: FileRecord) -> Original | None
```

Return the file that an adoption saved, or None if the owner created the file.

It can hold secrets. Never print it.

### `Units.save_original`

```python
def save_original(self, name: str, current: FileState) -> str
```

Save the state `current` of the path `name`. Return the host path of the saved file.

The saved file has mode 0600, because it can hold secrets.

### `Units.drop`

```python
def drop(self, key: str) -> None
```

Drop the record `key` and its saved original. The managed file stays as it is.

### `Units.owner_created`

```python
def owner_created(self, entry: EtcEntry, current: FileState) -> bool
```

Return whether an unrecorded file belongs to the owner, so that a withdrawal removes it.

It does if its name contains the marker of the owner. A subclass can add cases.

### `Units.write_entry`

```python
def write_entry(self, entry: EtcEntry) -> None
```

Write one declared file, with its intent, its record and its saved original.

It marks the reloads and restarts that the change needs. Call `reload_systemd` and `restart_units` later in the same run. A drifted file is replaced, and a result line says so.

Call `check_etc` before, because this method does not check whether the file can be replaced.

### `Units.mark_unit_work`

```python
def mark_unit_work(self, entry: EtcEntry, *, new: bool) -> None
```

Mark the reload or restart that a changed unit file or drop-in needs.

`new` tells that the file has no record yet. A new unit starts with its file. A changed one restarts, or reloads if it has reload triggers and must not restart.

### `Units.mark_readers`

```python
def mark_readers(self, entry: EtcEntry) -> None
```

Mark each unit whose triggers cover `entry`, if the content of the entry changes.

### `Units.stale`

```python
def stale(self, names: list[str]) -> bool
```

Return whether convergence changes the content of one of the entries `names`.

### `Units.reloadable`

```python
def reloadable(self, name: str) -> bool
```

Return whether the declared unit `name` has reload triggers.

### `Units.withdraw`

```python
def withdraw(self, record: FileRecord) -> None
```

Restore the saved original of a withdrawn file, or remove the file.

A whole unit is stopped and disabled first. Call `check_withdrawn` before, because this method does not check for a changed file.

### `Units.restore`

```python
def restore(self, record: FileRecord) -> None
```

Put the saved original of `record` back, with its mode and owner.

It warns if the package that owns the file is newer than the saved original. Raise `Conflict` if the original is missing or invalid.

### `Units.plan_etc`

```python
def plan_etc(self) -> list[Change]
```

Return the changes of the files. A line never holds the content of a file.

### `Units.plan_entry`

```python
def plan_entry(self, entry: EtcEntry) -> Change
```

Return the change of one declared file.

### `Units.receipt_path`

```python
@property
def receipt_path(self) -> str
```

The host path of the receipt.

### `Units.intent_path`

```python
@property
def intent_path(self) -> str
```

The host path of the intent, which exists only during a change.

### `Units.marker`

```python
def marker(self, action: str) -> str
```

Return the host path of the pending marker of `action`.

### `Units.original_name`

```python
def original_name(self, path: str) -> str
```

Return the host path of the saved original of `path`.

### `Units.mark`

```python
def mark(self, action: str | None) -> None
```

Record that `action` started, unless its marker exists. None does nothing.

### `Units.pending`

```python
def pending(self, action: str) -> bool
```

Return whether the pending marker of `action` exists.

### `Units.clear`

```python
def clear(self, action: str) -> None
```

Remove the pending marker of `action`, if it exists.

### `Units.remove`

```python
def remove(self, name: str) -> bool
```

Remove the file or symlink `name`. Return whether it existed.

Raise `Conflict` if it is anything else, or as `Files.path` does.

### `Units.group_id`

```python
def group_id(self, group: str) -> int | None
```

Return the GID of `group` in `/etc/group` below the root, or None.

### `Units.load_receipt`

```python
def load_receipt(self) -> Receipt | None
```

Read the receipt again, or return None without one.

Raise `Conflict` if the receipt is not valid. The owner never repairs it.

### `Units.receipt`

```python
@property
def receipt(self) -> Receipt
```

The receipt, read once. Without one on the host, it is empty.

Call `save_receipt` after a change of it.

### `Units.records`

```python
@property
def records(self) -> dict[str, FileRecord]
```

The recorded files by record key.

### `Units.save_receipt`

```python
def save_receipt(self) -> None
```

Write the receipt to the host.

### `Units.intent`

```python
def intent(self) -> Intent | None
```

Return the intent of an interrupted run, or None. Raise `Conflict` if it is not valid JSON.

### `Units.state`

```python
def state(self, name: str) -> FileState | None
```

Return the state of the path `name`, or None if nothing is there.

It never follows a symlink at `name`. Raise `Conflict` for anything other than a regular file or a symlink.

### `Units.state_records`

```python
@property
def state_records(self) -> dict[str, dict[str, Any]]
```

The recorded state other than files, by `<kind>:<name>`.

### `Units.record_state`

```python
def record_state(self, key: str, value: dict[str, Any]) -> None
```

Record `value` under `key` and save the receipt.

`value` needs the keys `kind` and `name`. Record the state before the change that it describes.

### `Units.drop_state`

```python
def drop_state(self, key: str) -> None
```

Drop the state record `key` and save the receipt.

### `Units.state_withdrawn`

```python
def state_withdrawn(self, kind: str, declared: set[str], purge: bool) -> list[str]
```

Return the keys of the `kind` records whose name is not in `declared`, or all on `purge`.

### `Units.systemctl_ok`

```python
def systemctl_ok(self, *args: str) -> bool
```

Return whether `systemctl` with these arguments succeeds.

### `Units.package_missing`

```python
def package_missing(self, package: str) -> bool
```

Return whether pacman has neither `package` nor another package that provides it.

### `Units.package_version`

```python
def package_version(self, name: str, unit: str) -> str
```

Return the installed package that supplies `unit` and its version, or an empty string.

`name` can be a virtual package. Then the package that owns the unit file counts. Raise `Conflict` if no package owns it.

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

## `Original`

```python
class Original(TypedDict):
    path: str
    text: NotRequired[str]
    base64: NotRequired[str]
    target: NotRequired[str]
    mode: str
    uid: int
    gid: int
    package: str | None
    version: str | None
    date: str
```

The file that an adoption replaced. It can hold secrets: never print it.

It has exactly one of `text`, `base64` for bytes that are not UTF-8, and `target` for a symlink. `package` and `version` name the pacman package that owned the file. `date` is the day of the adoption.

No module exports this type. A signature above names it.

## `Content`

```python
type Content = tuple[Literal["file"], bytes] | tuple[Literal["link"], str]
```

No module exports this type. A signature above names it.

## `Intent`

```python
class Intent(TypedDict):
    op: Literal['write', 'withdraw']
    key: str
    record: NotRequired[FileRecord]
```

A change that started: a `write` of `record`, or a `withdraw` of the record `key`.

No module exports this type. A signature above names it.
