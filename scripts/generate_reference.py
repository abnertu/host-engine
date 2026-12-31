"""Generate docs/reference/ from the package, or check that it is current.

The script imports the package and inspects its objects. It writes one page for
each module that defines a public name, and an index of all public names.
"""

import dataclasses
import inspect
import json
import pkgutil
import re
import sys
import types
import typing
from collections.abc import Iterable, Iterator, Mapping
from enum import Enum
from importlib import import_module
from pathlib import Path, PurePath
from typing import Any, Literal, TypeAliasType, TypeVar

import host_engine
from host_engine import output, resources
from host_engine.resources import testing

OUTPUT = Path(__file__).parent.parent / "docs/reference"
INDEX = "api.md"
HEADER = "<!-- Generated from the docstrings by `just reference`. Do not edit. -->"
WIDTH = 88
# The packages and modules with an `__all__`: the places to import from.
INTERFACES = (host_engine, output, resources, testing)

type Function = types.FunctionType
type Member = Function | property | staticmethod[..., object]


def modules() -> list[types.ModuleType]:
    """Import each module of the package. Some load only on first use."""
    prefix = f"{host_engine.__name__}."
    names = [info.name for info in pkgutil.walk_packages(host_engine.__path__, prefix)]

    return [host_engine, *(import_module(name) for name in sorted(names))]


def exports() -> dict[str, object]:
    """Return each public name with its value, in the order of the interfaces."""
    found: dict[str, object] = {}
    for interface in INTERFACES:
        for name in interface.__all__:
            value = getattr(interface, name)
            if found.setdefault(name, value) is not value:
                raise SystemExit(f"two public objects have the name {name}")

    return found


def is_data_type(value: object) -> bool:
    """Whether a value is a TypedDict or a type alias, which has only a shape."""
    return (
        isinstance(value, TypeAliasType)
        or typing.is_typeddict(value)
        or typing.get_origin(value) is Literal
    )


def defining_module(name: str, value: object) -> str:
    """Return the module that defines a public name."""
    if inspect.isclass(value) or inspect.isroutine(value):
        return value.__module__

    if isinstance(value, TypeAliasType) and value.__module__:
        return value.__module__

    # A constant does not know its module, but its annotation is only there.
    for module in modules():
        if name in inspect.get_annotations(module):
            return module.__name__

    raise SystemExit(f"no module annotates {name}")


def docstring(value: object, name: str) -> str:
    """Return the docstring with each paragraph and list item on one line."""
    text = vars(value).get("__doc__") if inspect.isclass(value) else value.__doc__
    if not text:
        raise SystemExit(f"{name} has no docstring")

    lines: list[str] = []
    joins = fenced = False
    for line in inspect.cleandoc(text).splitlines():
        fence = line.startswith("```")
        starts = fence or fenced or not line or re.match(r"(- |\d+\. )", line)
        if starts or not joins:
            lines.append(line)
        else:
            lines[-1] += f" {line.strip()}"

        fenced ^= fence
        joins = bool(line) and not fence and not fenced

    return "\n".join(lines)


def summary(name: str, value: object) -> str:
    """Return the first paragraph of the docstring as one table cell."""
    if isinstance(value, TypeAliasType):
        return "A type alias."

    if not (inspect.isroutine(value) or inspect.isclass(value)):
        return "A constant."

    return docstring(value, name).split("\n\n")[0].replace("|", "\\|")


def anchor(heading: str) -> str:
    """Return the anchor that GitHub gives a heading."""
    return re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")


def literal(value: object, name: str = "") -> str:
    """Render a value as source code, the same on each machine."""
    match value:
        case Enum():
            text = f"{type(value).__name__}.{value.name}"
        case PurePath():
            text = f"Path({literal(str(value))})"
        case str():
            text = json.dumps(value, ensure_ascii=False)
        case int() if name.startswith("mode"):
            text = f"0o{value:o}"
        case dict():
            text = f"{{{', '.join(dict_items(typing.cast(object, value)))}}}"
        case tuple() if value:
            items = typing.cast("tuple[object, ...]", value)
            text = f"({', '.join(map(literal, items))}{',' * (len(items) == 1)})"
        case None | bool() | int() | float() | tuple():
            text = repr(typing.cast(object, value))
        case frozenset() if not value:
            text = "frozenset()"
        case _:
            # The text of an object can hold an address, and a set has no order.
            raise SystemExit(f"cannot render the value {value!r} of {name}")

    return text


def dict_items(value: object) -> list[str]:
    """Render each entry of a dictionary."""
    items = typing.cast("dict[object, object]", value).items()

    return [f"{literal(key)}: {literal(item)}" for key, item in items]


def annotation(value: Any) -> str:
    """Render an annotation without module names, which differ between versions."""
    match value:
        case str():
            return value
        case typing.ForwardRef():
            return value.__forward_arg__
        case None | types.NoneType:
            return "None"
        case types.EllipsisType():
            return "..."
        case list():
            items = typing.cast("list[object]", value)
            return f"[{', '.join(map(annotation, items))}]"
        case _:
            return type_expression(value)


def type_expression(value: Any) -> str:
    """Render a class, a type parameter, an alias or a parameterized type."""
    origin = typing.get_origin(value)
    if origin is None:
        # `Any` and a type alias have only a `__name__`.
        return getattr(value, "__qualname__", None) or value.__name__

    arguments = typing.get_args(value)
    if origin in (types.UnionType, typing.Union):
        return " | ".join(map(annotation, arguments))

    show = literal if origin is Literal else annotation
    # `Literal` and `Callable` keep their public name only on the alias.
    name = getattr(value, "__name__", None) or annotation(origin)

    return f"{name}[{', '.join(map(show, arguments))}]"


def type_parameters(value: Any) -> str:
    """Render the type parameters of a generic class or function."""
    rendered: list[str] = []
    for parameter in value.__type_params__:
        if not isinstance(parameter, TypeVar):
            raise SystemExit(f"cannot render the type parameter {parameter}")

        text = parameter.__name__
        if parameter.__bound__ is not None:
            text += f": {annotation(parameter.__bound__)}"

        if parameter.has_default():
            text += f" = {annotation(parameter.__default__)}"

        rendered.append(text)

    return f"[{', '.join(rendered)}]" if rendered else ""


def parameters(signature: inspect.Signature) -> list[str]:
    """Render the parameters, with the markers of the argument kinds."""
    rendered: list[str] = []
    keyword_only = False
    for parameter in signature.parameters.values():
        if parameter.kind is parameter.POSITIONAL_ONLY:
            raise SystemExit(f"cannot render the positional-only {parameter}")

        if parameter.kind is parameter.KEYWORD_ONLY and not keyword_only:
            rendered.append("*")

        keyword_only |= parameter.kind in (
            parameter.KEYWORD_ONLY,
            parameter.VAR_POSITIONAL,
        )
        stars = {parameter.VAR_POSITIONAL: "*", parameter.VAR_KEYWORD: "**"}
        text = stars.get(parameter.kind, "") + parameter.name
        typed = parameter.annotation is not parameter.empty
        if typed:
            text += f": {annotation(parameter.annotation)}"

        if parameter.default is not parameter.empty:
            equals = " = " if typed else "="
            text += equals + literal(parameter.default, parameter.name)

        rendered.append(text)

    return rendered


def function_code(name: str, function: Function) -> list[str]:
    """Render the signature of a function, with one parameter a line if it is long."""
    signature = inspect.signature(function)
    wrapped = getattr(function, "__wrapped__", None)
    managed = inspect.isgeneratorfunction(wrapped)
    returns = signature.return_annotation
    start = f"def {name}{type_parameters(function)}("
    end = ")" if returns is signature.empty else f") -> {annotation(returns)}"
    arguments = parameters(signature)
    lines = [start + ", ".join(arguments) + end]
    if len(lines[0]) > WIDTH:
        lines = [start, *(f"    {argument}," for argument in arguments), end]

    return ["@contextmanager", *lines] if managed else lines


def member_code(name: str, member: Member) -> list[str]:
    """Render a method or a property with its decorator."""
    if isinstance(member, staticmethod):
        function = typing.cast(Function, member.__func__)
        return ["@staticmethod", *function_code(name, function)]

    if isinstance(member, property):
        lines = ["@property", *function_code(name, typing.cast(Function, member.fget))]
        if member.fset is not None:
            setter = typing.cast(Function, member.fset)
            lines += ["", f"@{name}.setter", *function_code(name, setter)]

        return lines

    return function_code(name, member)


def own_classes(cls: type, public: Iterable[object]) -> tuple[list[type], list[type]]:
    """Split the bases of a class into those it documents and the public ones.

    A base that is not public has no section, so its members belong to `cls`.
    """
    classes = [value for value in public if inspect.isclass(value)]
    own: list[type] = []
    inherited: list[type] = []
    for base in cls.__mro__:
        if any(issubclass(parent, base) for parent in inherited):
            continue

        if base is not cls and base in classes:
            inherited.append(base)
        elif base.__module__.partition(".")[0] == host_engine.__name__:
            own.append(base)

    return own, inherited


def members(own: list[type]) -> dict[str, Member]:
    """Return the public methods and properties, each from its first class."""
    found: dict[str, Member] = {}
    for cls in own:
        for name, value in vars(cls).items():
            if not name.startswith("_") and isinstance(
                value, (types.FunctionType, property, staticmethod)
            ):
                found.setdefault(name, typing.cast(Member, value))

    return found


def field(name: str, kind: object, default: str = "") -> str:
    """Render one attribute line of a class body."""
    return f"{name}: {annotation(kind)}" + (f" = {default}" if default else "")


def dataclass_fields(cls: Any) -> Iterator[str]:
    """Render the public fields. `...` stands for a default that a call computes."""
    for item in dataclasses.fields(cls):
        if item.name.startswith("_"):
            continue

        default = ""
        if item.default is not dataclasses.MISSING:
            default = literal(item.default, item.name)
        elif item.default_factory is not dataclasses.MISSING:
            default = "..."

        yield field(item.name, item.type, default)


def class_attributes(own: list[type]) -> Iterator[str]:
    """Render the class attributes that a subclass or a caller reads."""
    seen: set[str] = set()
    for cls in own:
        annotations = inspect.get_annotations(cls)
        plain = (
            name
            for name, value in vars(cls).items()
            if isinstance(value, (str, int, tuple))
        )
        for name in dict.fromkeys([*annotations, *plain]):
            if name.startswith("_") or name in seen:
                continue

            seen.add(name)
            value = vars(cls).get(name, dataclasses.MISSING)
            default = "" if value is dataclasses.MISSING else literal(value, name)
            if name in annotations:
                yield field(name, annotations[name], default)
            else:
                yield f"{name} = {default}"


def class_fields(cls: Any, own: list[type]) -> list[str]:
    """Render the body of a class: its members of an enum, keys, or attributes."""
    if issubclass(cls, Enum):
        return [f"{item.name} = {literal(item.value)}" for item in cls]

    if typing.is_typeddict(cls):
        optional = cls.__optional_keys__
        return [
            f"{name}: NotRequired[{annotation(kind)}]"
            if name in optional
            else field(name, kind)
            for name, kind in inspect.get_annotations(cls).items()
        ]

    if dataclasses.is_dataclass(cls):
        return list(dataclass_fields(cls))

    return list(class_attributes(own))


def class_code(cls: Any, own: list[type]) -> tuple[str, list[str]]:
    """Render the header of a class, and its fields and constructor."""
    bases = [
        annotation(base)
        for base in types.get_original_bases(cls)
        if base is not object and typing.get_origin(base) is not typing.Generic
    ]
    header = f"class {cls.__name__}{type_parameters(cls)}"
    header += f"({', '.join(bases)})" if bases else ""
    body = class_fields(cls, own)
    is_dataclass = dataclasses.is_dataclass(cls)
    if is_dataclass:
        settings: Any = typing.cast(Any, cls).__dataclass_params__
        frozen: Any = settings.frozen
        header = f"@dataclass{'(frozen=True)' if frozen else ''}\n{header}"

    constructor = next(
        (vars(c)["__init__"] for c in own if "__init__" in vars(c)), None
    )
    if constructor and not is_dataclass and not getattr(cls, "_is_protocol", False):
        body += ([""] if body else []) + function_code("__init__", constructor)

    return header, body


def code_block(lines: Iterable[str]) -> list[str]:
    """Fence lines of Python."""
    return ["", "```python", *lines, "```", ""]


class Pages:
    """The Markdown pages of the reference."""

    def __init__(self) -> None:
        """Collect the public names and the types that they mention."""
        self.public = exports()
        self.places = {
            name: defining_module(name, value).removeprefix(f"{host_engine.__name__}.")
            for name, value in self.public.items()
        }
        self.data_types = {
            name: value
            for module in modules()
            for name, value in vars(module).items()
            if name not in self.public and is_data_type(value)
        }

    def link(self, name: str) -> str:
        """Link a public name to its section."""
        return f"[`{name}`]({self.places[name]}.md#{anchor(name)})"

    def render(self) -> dict[str, str]:
        """Return the text of each page by its file name."""
        pages = {f"{place}.md": self.page(place) for place in set(self.places.values())}
        pages[INDEX] = self.index()

        return {
            name: "\n".join(lines).rstrip("\n") + "\n" for name, lines in pages.items()
        }

    def index(self) -> list[str]:
        """List each public name below the module to import it from."""
        lines = [
            HEADER,
            "",
            "# API reference",
            "",
            "Each section names the module to import from. A name links to its signature and its full description.",
        ]
        for interface in INTERFACES:
            lines += ["", f"## `{interface.__name__}`", ""]
            lines += [docstring(interface, interface.__name__), ""]
            lines += ["| Name | Description |", "| --- | --- |"]
            lines += [
                f"| {self.link(name)} | {summary(name, self.public[name])} |"
                for name in interface.__all__
            ]

        return lines

    def page(self, place: str) -> list[str]:
        """Describe each public name that one module defines."""
        names = [name for name, other in self.places.items() if other == place]
        source = next(
            interface.__name__
            for interface in reversed(INTERFACES)
            if set(names) <= set(interface.__all__)
        )
        module = f"{host_engine.__name__}.{place}"
        lines = [HEADER, "", f"# `{module}`", ""]
        lines += [docstring(import_module(module), module), ""]
        lines += [f"Import from `{source}`. [All public names]({INDEX})."]
        for name in names:
            lines += ["", *self.entry(name, self.public[name])]

        return lines + self.mentioned(lines)

    def mentioned(self, lines: list[str]) -> list[str]:
        """Describe the types that signatures name but no interface exports."""
        added: list[str] = []
        done: set[str] = set()
        while True:
            code = signatures([*lines, *added])
            names = [
                name
                for name in self.data_types
                if name not in done and re.search(rf"\b{name}\b", code)
            ]
            if not names:
                break

            for name in names:
                done.add(name)
                added += ["", *self.entry(name, self.data_types[name])]
                added += [
                    "",
                    "No module exports this type. A signature above names it.",
                ]

        return added

    def entry(self, name: str, value: object) -> list[str]:
        """Describe one public name below its own heading."""
        heading = [f"## `{name}`"]
        if isinstance(value, TypeAliasType):
            code = [f"type {name} = {annotation(value.__value__)}"]
        elif typing.get_origin(value) is Literal:
            code = [f"{name} = {annotation(value)}"]
        elif inspect.isclass(value):
            return heading + self.class_entry(name, value)
        elif isinstance(value, types.FunctionType):
            block = code_block(function_code(name, value))
            return [*heading, *block, docstring(value, name)]
        else:
            module = import_module(f"{host_engine.__name__}.{self.places[name]}")
            kind = inspect.get_annotations(module)[name]
            code = [field(name, kind, literal(value))]
            if len(code[0]) > WIDTH and isinstance(value, dict):
                items = (
                    f"    {item}," for item in dict_items(typing.cast(object, value))
                )
                code = [field(name, kind, "{"), *items, "}"]

        return (heading + code_block(code))[:-1]

    def class_entry(self, name: str, cls: type) -> list[str]:
        """Describe a class, then each of its public methods and properties."""
        own, inherited = own_classes(cls, self.public.values())
        header, body = class_code(cls, own)
        indented = [f"    {line}" if line else "" for line in body]
        lines = code_block([f"{header}:", *indented] if body else [header])
        lines.append(docstring(cls, name))
        if inherited:
            links = ", ".join(self.link(base.__name__) for base in inherited)
            lines += ["", f"It inherits the members of {links}."]

        for member, value in members(own).items():
            title = f"{name}.{member}"
            lines += ["", f"### `{title}`", *code_block(member_code(member, value))]
            lines.append(docstring(value, title))

        return lines


def signatures(lines: list[str]) -> str:
    """Return the rendered code, without the class headers, which name bases."""
    text = "\n".join(lines)
    blocks = re.findall(r"^```python\n(.*?)^```", text, re.DOTALL | re.MULTILINE)

    return re.sub(r"^class .*$", "", "\n".join(blocks), flags=re.MULTILINE)


def differences(current: Mapping[str, str], wanted: Mapping[str, str]) -> list[str]:
    """Name each page that is missing, left over or different."""
    return sorted(
        name
        for name in current.keys() | wanted.keys()
        if current.get(name) != wanted.get(name)
    )


def main() -> None:
    """Write the reference, or compare it with --check."""
    if sys.argv[1:] not in ([], ["--check"]):
        raise SystemExit("usage: generate_reference.py [--check]")

    pages = Pages().render()
    current = {path.name: path.read_text() for path in OUTPUT.glob("*")}
    stale = differences(current, pages)
    if sys.argv[1:]:
        if stale:
            raise SystemExit(
                f"docs/reference/ is stale ({', '.join(stale)}); "
                "run: nix develop -c just reference"
            )

        return

    OUTPUT.mkdir(exist_ok=True)
    for name in stale:
        if name in pages:
            (OUTPUT / name).write_text(pages[name])
        else:
            (OUTPUT / name).unlink()


if __name__ == "__main__":
    main()
