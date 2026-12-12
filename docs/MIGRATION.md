# Migration: MotUI 2.x to 3.0

MotUI 3.0 is intentionally incompatible. There are no aliases, deprecated
spellings, forwarding modules, or legacy arguments. This page maps the old
model to the new one; the current API is defined by
[ARCHITECTURE](ARCHITECTURE.md) and [COMPONENTS](COMPONENTS.md).

## 1. One-page model map

| 2.x | 3.0 | Notes |
|---|---|---|
| `App` | `Application` | high-level entry; owns scene, renderer, router, session, terminal |
| `Runtime` / driver / pump | `Application` + `Session` | session owns time, timers, dirty state, lifecycle |
| `Workspace` / `Document` / `Section` / `Pane` / `Frame` | `Scene` + `Node` + `LayoutTree` | retained geometry replaces render-side composition state |
| `motui.kernel` | `motui.core`, `motui.state`, `motui.scene`, `motui.render` | values, observability, layout, and rendering are separate |
| `motui.widgets` | `motui.components` | core components and thin presets |
| `motui.terminal` | `motui.runtime` | screens, decoder, raw input, ANSI rendering, application loop |
| `motui.pixel` / `PixelCanvas` | `motui.content.PixelCanvas` | optional content surface, outside the core facade |
| `Widget` base hierarchy | `Component` protocol + `Node` | capabilities and shared models replace deep inheritance |
| `render(Constraints) -> Surface` | `measure` + `arrange` + `paint` | explicit phases produce retained `LayoutBox` geometry |
| `Widget.touch()` / `generation` | `State` subscriptions + `Node.mark_dirty()` | no `__setattr__` invalidation |
| `take()` / one-shot result slot | typed callbacks + readable state | no generic result mechanism |
| `refresh` / `invalidate` | `request_render()` | schedule a frame |
| `paint_now()` | `render_now()` | render immediately |
| `ScrollPanel` | `ScrollView` + two-axis `ScrollModel` | x/y windows, wheel, scrollbars, reveal |
| `Table` monolithic widget | `TableModel` + `ColumnSpec` + `TableView` | `Table` remains a convenience component |
| `Tree` monolithic widget | `TreeModel` + `TreeNode` + `TreeView` | `Tree` remains a convenience component |
| `DEFAULT_THEME` / `Theme()` dark | `Theme()` / `DEFAULT_THEME` terminal-native | transparent, inherited foreground, ANSI accents |
| Ink & Signal default | `Theme.from_palette(ColorPalette(...))` | custom/product palette, including the external demo |
| `headless_tui` / `Harness` | `headless_app` / `HeadlessApp` | real application over a headless screen and emulator |
| `snapshot(tui)` document stanzas | `snapshot(app)` plain frame text | deterministic visible output |
| `python -m motui` demo | `python -m motui_demo` | demo is a separate distribution |

## 2. Application and session

```python
# 2.x
from motui import App
from motui.terminal import HeadlessScreen, TerminalOptions

app = App(terminal=TerminalOptions(screen=HeadlessScreen(80, 24)), auto=False)
app.add(Text("hello"))
app.paint_now()

# 3.0
from motui import Application, Text
from motui.runtime import HeadlessScreen, TerminalOptions

app = Application(Text("hello"), terminal=TerminalOptions(screen=HeadlessScreen(80, 24)))
app.render_now()
```

`Application` has no workspace/document facade. Compose content with `Column`,
`Row`, `Flow`, `Split`, `Panel`, and `ScrollView`. Use `Session.every()` or
`Application.every()` for timers and `Session.advance(dt)` in tests.

## 3. Custom components

```python
# 2.x
class Counter(Widget):
    def render(self, c: Constraints) -> Surface:
        return Surface.clipped([Line.from_text(str(self.count))], c.width)

# 3.0
from motui.core import Constraints, Measurement, Pos, Rect
from motui.scene import Component, LayoutBox


class Counter:
    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(8, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect)

    def paint(self, box: LayoutBox, canvas) -> None:
        canvas.write(box.rect.origin, str(self.count))

    def hit_test(self, box: LayoutBox, pos: Pos):
        return None
```

A component does not need a base class. Add `Node` when it needs identity,
children, or dirty flags.

## 4. State and callbacks

```python
# 2.x
value = select.take()

# 3.0
selected = State(0)
picker = Select(["low", "high"], selected, on_change=handle_value)
```

State stays readable after callbacks. `None` is a valid `Option` value:

```python
Option("Any", None)
Option.label("Any")  # label and value are both "Any"
```

Constructing `Option("Any")` without a value is an error.

## 5. Tables and trees

```python
# 2.x
table = Table(rows, headers=["name", "status"])
row = table.take()

# 3.0
from motui.components import ColumnSpec, TableModel, TableView

model = TableModel(rows, id_key=lambda row: row[0])
table = TableView(
    model,
    [
        ColumnSpec("name", width=12, sort_key=lambda row: row[0]),
        ColumnSpec("status", width=10),
    ],
    on_activate=handle_row,
)
```

Selection and marks reference stable ids. Sorting preserves the selected id.
`Table` is available as a convenience component when explicit columns are not
needed.

Trees follow the same split:

```python
from motui.components import TreeModel, TreeNode, TreeView

model = TreeModel([TreeNode("root", "Root", (TreeNode("child", "Child"),))])
view = TreeView(model)
```

## 6. Scrolling and forms

```python
# 2.x
panel = ScrollPanel(child, axis="y", height=8)
panel.scroll_down(1)

# 3.0
from motui.components import ScrollModel, ScrollView

model = ScrollModel()
view = ScrollView(child, height=8, model=model)
view.scroll_by_rows(1)
```

Forms use explicit accessors:

```python
from motui import Field, Form, Input
from motui.state import State

name = State("")
form = Form(
    [Field("name", Input(name), label="Name", value=name.get)],
    on_submit=handle_values,
)
```

`Form.focus_targets` exposes fields for a host-owned `FocusScope`; the form no
longer mirrors its cursor onto child `focused` attributes.

## 7. Testing

```python
# 2.x
tui = headless_tui(80, 24)
tui.add(Text("hello"))
tui.paint()

# 3.0
from motui import Text
from motui.testing import headless_app

harness = headless_app(Text("hello"), width=80, height=24)
assert "hello" in harness.text()
```

`HeadlessApp.app` is the real `Application`, `screen` records bytes, and
`emulator` rebuilds the visible cell grid. `ScriptedEvents` replays input
without sleeping.

## 8. Demo

```bash
# 2.x
python -m motui --pages

# 3.0
uv run --project demo python -m motui_demo --headless
```

The demo is not part of the `motui` wheel and is not public library API.

## 9. Removed names

The following 2.x names and mechanisms are gone:

`App`, `Runtime`, `Workspace`, `Document`, `Section`, `Pane`, `Frame`,
`Widget`, `Container`, `HasResult`, `take`, `take_result`, `touch`,
`generation`, `refresh`, `invalidate`, `paint_now`, `ScrollPanel`,
`DEFAULT_THEME`, `Styles` as a root export, `headless_tui`, `Harness`, and the
`motui.kernel`, `motui.widgets`, `motui.terminal`, and `motui.pixel` packages.

No compatibility entries are provided.
