"""Generate docs/reference/api.md from the package, or check that it is current."""

import inspect
import pkgutil
import sys
from importlib import import_module
from pathlib import Path
from typing import TypeAliasType

import host_engine
from host_engine import output, resources
from host_engine.resources import testing

OUTPUT = Path(__file__).parent.parent / "docs/reference"
HEADER = "<!-- Generated from the docstrings by `just reference`. Do not edit. -->"


def summary(value: object) -> str:
    """Return the first paragraph of a docstring as one table cell or line."""
    if isinstance(value, TypeAliasType):
        return f"The type `{value.__value__}`."

    if not (
        inspect.isroutine(value) or inspect.isclass(value) or inspect.ismodule(value)
    ):
        return f"A constant of type `{type(value).__name__}`."

    if not value.__doc__:
        raise SystemExit(f"{value!r} has no docstring")

    paragraph = inspect.cleandoc(value.__doc__).split("\n\n")[0]

    return " ".join(paragraph.split()).replace("|", "\\|")


def owner(name: str) -> str:
    """Return the module that defines a public name."""
    for module, value in inspect.getmembers(host_engine, inspect.ismodule):
        if (
            name in vars(value)
            and getattr(getattr(host_engine, name), "__module__", value.__name__)
            == value.__name__
        ):
            return module

    raise SystemExit(f"no module defines {name}")


def table(package: object, names: list[str]) -> list[str]:
    """Render the names of a package as one Markdown table."""
    rows = [f"| `{name}` | {summary(getattr(package, name))} |" for name in names]

    return ["| Name | Description |", "| --- | --- |", *rows]


def reference() -> str:
    """Render one table of public names for each module."""
    # The package loads some modules on first use, and `getmembers` in
    # `owner` sees only what is loaded.
    for submodule in pkgutil.iter_modules(host_engine.__path__):
        import_module(f"{host_engine.__name__}.{submodule.name}")

    modules: dict[str, list[str]] = {}
    for name in host_engine.__all__:
        modules.setdefault(owner(name), []).append(name)

    # These have an interface of their own, which includes any name above.
    own = {"output": output, "resources": resources, "resources.testing": testing}

    lines = [
        HEADER,
        "",
        "# API reference",
        "",
        "Import each name from the package `host_engine`, unless its section names another.",
    ]
    for module in sorted(modules.keys() | own.keys()):
        if package := own.get(module):
            text = f"{summary(package)} Import these names from `{package.__name__}`."
            rows = table(package, package.__all__)
        else:
            text = summary(getattr(host_engine, module))
            rows = table(host_engine, modules[module])

        lines += ["", f"## `{module}`", "", text, "", *rows]

    return "\n".join(lines) + "\n"


def main() -> None:
    """Write the reference, or compare it with --check."""
    pages = {OUTPUT / "api.md": reference()}
    if sys.argv[1:] == ["--check"]:
        current = {path: path.read_text() for path in OUTPUT.glob("*")}
        if current != pages:
            raise SystemExit(
                "docs/reference/ is stale; run: nix develop -c just reference"
            )
    elif sys.argv[1:]:
        raise SystemExit("usage: generate_reference.py [--check]")
    else:
        OUTPUT.mkdir(exist_ok=True)
        for path, text in pages.items():
            path.write_text(text)


if __name__ == "__main__":
    main()
