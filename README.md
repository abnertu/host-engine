<!-- Markdown has no centered block and no image width. -->
<!-- rumdl-disable MD033 MD041 -->
<div align="center">

<img src="docs/assets/mascot.svg" width="120" alt="The mascot of host-engine, an animal in the form of a gear">

# host-engine

Typed Python library that makes a Linux host match a JSON manifest. It lists each change first, and can undo what you remove from the manifest.

[![Validate](https://github.com/abnertu/host-engine/actions/workflows/validate-library.yml/badge.svg?branch=main)](https://github.com/abnertu/host-engine/actions/workflows/validate-library.yml?query=branch%3Amain) [![Python](https://img.shields.io/badge/dynamic/toml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fabnertu%2Fhost-engine%2Fmain%2Fpyproject.toml&query=%24.project%5B%27requires-python%27%5D&label=Python&logo=python&logoColor=white&color=3776AB)](https://www.python.org/)

</div>
<!-- rumdl-enable MD033 MD041 -->

## What it does

- An adapter reads the manifest, checks the host and changes only what differs.
- `plan` lists each change before `converge` makes it.
- A conflict stops the adapter. Its message names the path, the unit, the command or the key.
- A file write replaces the file in one step and refuses a symlink in its path. Diagnostics hide each secret that the adapter names.
- `host_engine.resources` manages files, units, routes and prepared assets. It records each change in a receipt, and it removes what the declaration no longer holds.
- The adapter owns all policy, such as each path that holds its state.

## Install

Requirements:

- Linux with systemd, and its commands in `/usr/bin`. `host_engine.resources` also needs pacman.
- Nix with flakes, or Python 3.13 or later.

Add the flake input, and use its Python environment:

```nix
{
  inputs.host-engine.url = "github:abnertu/host-engine";

  outputs = { host-engine, ... }: {
    # Python 3 with host-engine on its path:
    # host-engine.packages.x86_64-linux.adapterPython
  };
}
```

`flake.lock` then holds one commit of `main`. Without Nix, install it with pip. Append `@` and a commit to the URL to select that commit:

```bash
pip install git+https://github.com/abnertu/host-engine
```

## Usage

Subclass `BaseAdapter`, and start it with `run_adapter_cli`:

```python
from collections.abc import Mapping

from host_engine import AdapterContext, BaseAdapter, Change, run_adapter_cli


class Motd(BaseAdapter[Mapping[str, object]]):
    def plan(self) -> list[Change]:
        return [self.plan_file("/etc/motd", str(self.desired["text"]))]

    def converge(self) -> None:
        self.files.write("/etc/motd", str(self.desired["text"]))


def load(manifest: Mapping[str, object], context: AdapterContext) -> Motd:
    return Motd(manifest, context=context)


raise SystemExit(run_adapter_cli(load, "Motd"))
```

Write the manifest, a file that holds one JSON object:

```json
{"text": "Managed by host-engine.\n"}
```

Run the adapter as root with the manifest file and a phase. `plan` lists the changes and changes nothing:

```bash
python motd.py manifest.json plan
```

```text
+ /etc/motd
Motd plan: 1 change, 0 unchanged.
```

`converge` makes the changes, and the next plan has none:

```bash
python motd.py manifest.json converge
python motd.py manifest.json plan
```

```text
Motd plan: 0 changes, 1 unchanged.
```

A conflict stops the adapter with status 1. Here another program made `/etc/motd` a symlink:

```bash
ln -sf /etc/hostname /etc/motd
python motd.py manifest.json converge
```

```text
Motd: symlink in managed system path: /etc/motd
```

`--verbose` also prints each unchanged resource and each native command, and `--color` colors the output. The phases are `preflight`, `plan` and `converge`. An adapter can add more. [`run_adapter_cli`](docs/reference/cli.md#run_adapter_cli) describes the exit statuses.

## Documentation

| Document | Content |
| --- | --- |
| [API reference](docs/reference/api.md) | Each public name with its signature, members and errors. Generated from the code. |
| [Concepts](docs/concepts.md) | Ownership, host requirements, pending markers, records, and tests of an adapter |
| [Releases](docs/releases.md) | How to tag a version and publish a release |

## License

[MIT](LICENSE)
