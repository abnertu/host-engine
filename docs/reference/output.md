<!-- Generated from the docstrings by `just reference`. Do not edit. -->

# `host_engine.output`

Format the output of an adapter: the color decision, the palette and each line.

The functions return text, and the caller prints it. The module needs only the standard library, but `color_depth` loads `rich` for a terminal. `STYLES` holds the style of each change kind.

Import from `host_engine.output`. [All public names](api.md).

## `STYLES`

```python
STYLES: dict[str, Style] = {
    "=": Style.QUIET,
    "~": Style.WAITS,
    "+": Style.GOOD,
    "!": Style.ERROR,
    "-": Style.ATTENTION,
}
```

## `RESET`

```python
RESET: str = "\u001b[0m"
```

## `ColorDepth`

```python
class ColorDepth(IntEnum):
    NONE = 0
    BASIC = 16
    EXTENDED = 256
    TRUECOLOR = 16777216
```

The number of colors that a stream shows. The values compare as numbers.

## `Style`

```python
class Style(StrEnum):
    GOOD = "32"
    WAITS = "33"
    ATTENTION = "1;33"
    ERROR = "1;31"
    REMOVED = "31"
    HEADING = "1;36"
    COMMAND = "36"
    QUIET = "2"
    STRONG = "1"
```

The meaning of a style, with its SGR parameters.

It uses only base colors, bold and dim, so the theme of the terminal decides the shade. A style never replaces a word or a marker.

## `color_depth`

```python
def color_depth(stream: IO[str], *, verbose: bool = False) -> ColorDepth
```

Return how many colors `stream` shows.

The answer is `NONE` where `decorated` returns False. For a terminal, `rich` reads `COLORTERM` and `TERM`, and `Progress` draws with the same answer.

## `converged_line`

```python
def converged_line(label: str, updates: int, actions: int, *, color: bool) -> str
```

Return the line with the counts of the phase `label`.

`updates` counts files and `actions` counts runtime actions. A count above 0 is bold. A line with two zeros is dim.

## `decorated`

```python
def decorated(stream: IO[str], *, verbose: bool = False) -> bool
```

Return whether `stream` takes colors and a progress display.

It must be a terminal. These settings turn colors off:

- `verbose`
- `TERM` that is `dumb`, empty or not set
- `NO_COLOR`, with any value
- `CI` that is not empty

## `plan_line`

```python
def plan_line(kind: str, text: str, *, color: bool) -> str
```

Return the line of a planned change: the marker `kind` and `text` in one style.

`kind` is a key of `STYLES`. Another value raises `KeyError`.

## `result_line`

```python
def result_line(kind: str, words: str, rest: str = "", *, color: bool) -> str
```

Return a result line: `words` in the plan style of `kind`, then `rest` without a style.

Use `+` for an applied change and `-` for what the operator must know or do. The marker itself is not in the line. `kind` is a key of `STYLES`. Another value raises `KeyError`.

## `styled`

```python
def styled(text: str, style: str, *, color: bool) -> str
```

Return `text` in the SGR style `style` if `color` is set, or else unchanged.

The style ends before each newline, and an empty line gets none.
