# motui

[![ci](https://github.com/Shingwha/motui/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Shingwha/motui/actions/workflows/ci.yml)
[![pypi](https://img.shields.io/pypi/v/motui)](https://pypi.org/project/motui/)
[![python](https://img.shields.io/pypi/pyversions/motui)](https://pypi.org/project/motui/)
[![license](https://img.shields.io/pypi/l/motui)](LICENSE)

MotUI 3 is a small, explicit terminal UI toolkit. It keeps immutable values,
observable state, layout, rendering, interaction, and terminal I/O in separate
layers so applications can be tested without a terminal and extended without
inheriting a large widget base class.

- **Values first.** Geometry, text, style, events, constraints, and measurements
  are immutable values in `motui.core`.
- **Explicit state.** `State`, `Computed`, `Store`, and `batch` replace implicit
  attribute invalidation.
- **Retained layout.** Components implement `measure`, `arrange`, `paint`, and
  `hit_test`; `Scene` retains the resulting `LayoutTree`.
- **Capability components.** Focus, activation, editing, and selection are
  narrow capabilities and shared models, not a deep inheritance tree.
- **Terminal-native by default.** `Theme()` inherits the terminal foreground and
  background, using dim/bold/underline/reverse plus a few ANSI accent colors.
- **Small runtime dependency.** Python 3.12+ and `wcwidth` only.

## Install

```bash
pip install motui
# or
uv add motui
```

The demo is a separate distribution:

```bash
uv run --project demo python -m motui_demo --headless
```

## Quickstart

```python
from motui import Application, Button, Column, Input, Text
from motui.state import State

name = State("")


def greet() -> None:
    print(f"Hello, {name.get() or 'stranger'}.")


app = Application(
    Column(
        [
            Text("MotUI 3"),
            Input(state=name, prompt="name"),
            Button("Greet", on_activate=greet),
        ],
        gap=1,
    )
)
app.run()
```

`Application` composes a `Scene`, renderer, interaction router, and terminal
session. `run()` owns the event loop; `render_surface()` and `render_now()`
are available for headless rendering and tests.

## Core model

```python
from motui.core import Constraints, Measurement, Pos, Rect, Style
from motui.scene import Component, LayoutBox
```

A component has four responsibilities:

| Method | Job |
|---|---|
| `measure(constraints) -> Measurement` | choose a size within the offered constraints |
| `arrange(rect, constraints) -> LayoutBox` | place the node and its children |
| `paint(box, canvas)` | write styled content into a clipped target |
| `hit_test(box, pos) -> Hit \| None` | answer ownership from retained geometry |

A custom component needs no base class:

```python
from motui.core import Constraints, Measurement, Pos, Rect, Style
from motui.scene import Component, LayoutBox


class Badge:
    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(8, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect)

    def paint(self, box: LayoutBox, canvas) -> None:
        canvas.write(box.rect.origin, " READY ", Style(fg="black", bg="cyan"))

    def hit_test(self, box: LayoutBox, pos: Pos):
        return None
```

## State and invalidation

```python
from motui.state import Computed, State, batch

first = State("Ada")
last = State("Lovelace")
full = Computed(lambda: f"{first.get()} {last.get()}", first, last)

with batch():
    first.set("Grace")
    last.set("Hopper")
```

`State.set()` and `State.update()` notify only when the value changes.
Subscriptions are disposable. Components bind state to their `Node` dirty
flags; there is no `__setattr__` hook and no manual `touch()` requirement.

## Components

The root facade is deliberately small. Complete APIs live in
`motui.components` and optional content lives in `motui.content`.

```python
from motui import Application, Column, Panel, Table, Text
from motui.components import ColumnSpec, TableModel, TableView

rows = [("probe-1", "locked"), ("probe-2", "idle")]
table = TableView(
    TableModel(rows, id_key=lambda row: row[0]),
    [
        ColumnSpec("name", width=12, sort_key=lambda row: row[0], accessor=lambda row: row[0]),
        ColumnSpec("state", width=10, accessor=lambda row: row[1]),
    ],
)

app = Application(Column([Panel(table, title="Telemetry"), Text("ready")], gap=1))
```

`Table` is a convenience component over `TableModel`, `ColumnSpec`, and
`TableView`. It renders a complete four-sided outer border by default.

### Component tiers

| Tier | Examples |
|---|---|
| Core | `Text`, `RichText`, `Input`, `TextArea`, `Button`, `Toggle`, `Checkbox`, `Radio`, `Slider`, `List`, `Table`, `Tree`, `Form`, `Dialog` |
| Layout | `Flow`, `Row`, `Column`, `Grid`, `Stack`, `Align`, `Padding`, `Split`, `Sized`, `Spacer`, `TrackSpec`, `ScrollView` |
| Containers and feedback | `Panel`, `Divider`, `Collapsible`, `StatusLine`, `Notice`, `ValidationMessage` |
| Thin presets | `Select`, `MultiSelect`, `RadioGroup`, `CheckboxGroup`, `ComboBox`, `Autocomplete`, `Tabs`, `NavList`, `MenuBar`, `ContextMenu`, `CommandPalette`, `FindBar`, `ToastStack`, `Tooltip`, `ShortcutBar`, `Link` |
| Optional content | `Code`, `Diff`, `Markdown`, `DrawingCanvas`, `PixelCanvas`, `Sparkline` |

`Option(label, value)` always has an explicit value, and `None` is valid.
`Option.label(text)` is the shortcut that uses the label as the value.

## Forms and callbacks

Callbacks are typed and component-specific. There is no generic `take()`
result slot.

```python
from motui import Button, Field, Form, Input
from motui.state import State

email = State("")
password = State("")


def submit(values: dict[str, object]) -> None:
    print(values)


form = Form(
    [
        Field("email", Input(email), label="Email", value=email.get),
        Field("password", Input(password, secret=True), label="Password", value=password.get),
        Button("Sign in", on_activate=lambda: form.submit()),
    ],
    on_submit=submit,
)
```

Forms expose `focus_targets` for hosts that want to place fields in a
`FocusScope`; they do not mutate child focus flags.

## Themes and glyphs

```python
from motui import Theme
from motui.core import ColorPalette, Style

default = Theme()  # transparent, terminal-native neutral theme
brand = Theme.from_palette(
    ColorPalette(
        ink=Style(fg="#d8f3f2"),
        accent=Style(fg="#4de8d2"),
        line=Style(fg="#294657"),
    )
)
```

Themes are frozen role groups. Build variants with `dataclasses.replace` or
`Theme.from_palette()`; there are no dark/light/flat/terminal/signal constructors.
Structural marks are separate `Glyphs` values, so a theme change never changes
geometry.

## Runtime and terminal edge

```python
from motui import Application, Text
from motui.runtime import HeadlessScreen, TerminalOptions

screen = HeadlessScreen(100, 30)
app = Application(Text("headless"), terminal=TerminalOptions(screen=screen, sync=False))
app.render_now()
print(screen.output)
```

`motui.runtime` owns screens, terminal options, key decoding, raw input, ANSI
rendering, clipboard helpers, timers, and the application loop. An unchanged
frame writes zero terminal bytes.

## Testing

```python
from motui import Column, Text
from motui.testing import headless_app, snapshot

harness = headless_app(Column([Text("hello")]), width=40, height=10)
assert "hello" in harness.text()
assert snapshot(harness) == "hello"
```

`headless_app` wires a real `Application` to a `HeadlessScreen` and VT
emulator. `ScriptedEvents` replays input without sleeping. `Emulator` rebuilds
the cell grid from painter bytes, and `snapshot()` returns deterministic plain
text.

## Performance

`tools/framebench.py` records LIFE ENGINE rendering and 32 gen/s simulation,
10k-row table scroll, overlay, replay, and render-hash workloads. The design
budgets are:

| Workload | Budget |
|---|---|
| LIFE ENGINE editor 100×30 | p95 < 5 ms |
| LIFE ENGINE simulation 100×30 | p95 < 8 ms |
| 10k-row table scroll | < 1 ms/notch |
| Overlay 100×30 | p95 < 2 ms |
| Unchanged frame | zero terminal bytes |

## Demo

The external demo is **LIFE ENGINE**, a terminal cellular-automata laboratory
with a 48×24 square-cell field, Conway/HighLife/Seeds/Day & Night rules,
classic pattern stamps, playback controls, trails, live statistics and JSON
projects. It opens with a deterministic living starter scene.

```bash
uv run --project demo python -m motui_demo --headless
uv run --project demo python -m motui_demo
uv run --project demo python -m motui_demo --headless --width 120 --height 40
```

## Docs

- [ARCHITECTURE](docs/ARCHITECTURE.md) — architecture, normative contracts, lifecycle, and performance.
- [COMPONENTS](docs/COMPONENTS.md) — component catalogue and composition rules.
- [MIGRATION](docs/MIGRATION.md) — the 2.x to 3.0 name and behavior map.
- [ADRs](docs/adr/README.md) — accepted architecture decisions.
- [CONTRIBUTING](CONTRIBUTING.md) — gates, commit style, and release process.
- [CHANGELOG](CHANGELOG.md) — release notes.

**Source**: [`Shingwha/motui`](https://github.com/Shingwha/motui). Issues and
pull requests go to [the tracker](https://github.com/Shingwha/motui/issues).

## License

MIT — see [LICENSE](LICENSE).
