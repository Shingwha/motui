# Components

MotUI 3 separates core components, thin presets, and optional content. Every
component implements the same four-method scene protocol; interaction is added
through capability attributes and typed hooks. There is no generic result slot
and no deep widget inheritance tree.

The normative rules are in [ARCHITECTURE](ARCHITECTURE.md).

## Conventions

- The primary content is the single positional argument; configuration is
  keyword-only.
- Components start unfocused. Focus is owned by `FocusManager` and
  `FocusScope`.
- Stateful components accept or create `State`; callbacks notify the host and
  never secretly mutate host state.
- `Option(label, value)` requires an explicit value. `Option.label(text)` uses
  the label as the value. `None` is a valid value.
- Complex views share models: `ScrollModel`, `TableModel`, `TreeModel`, and
  `FormModel`.
- `Theme()` and `DEFAULT_THEME` are terminal-native neutral themes; custom
  colors use `Theme.from_palette()`.
- `Table` always renders the complete padded grid by default.

## Text and input

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Text` | `Text(text, *, style=None, theme=None, wrap=WrapMode.WORD)` | display-width-aware wrapped text; accepts `str` or `State[str]` |
| `RichText` | `RichText(spans, *, theme=None)` | one line of styled `Segment` values with links/actions |
| `Input` | `Input(state=None, *, on_change=None, prompt=GLYPHS.prompt, placeholder="", secret=False, read_only=False, theme=None)` | grapheme-aware single-line editor with caret, selection, undo/redo, and click docking |
| `TextArea` | `TextArea(state=None, *, on_change=None, prompt="", placeholder="", secret=False, read_only=False, max_rows=None, theme=None)` | multi-line editor with paste, selection, undo/redo, and viewport following |
| `Code` | `Code(text, *, language="", line_numbers=True, theme=None)` | optional content; plain code block |
| `Markdown` | `Markdown(text="", *, theme=None)` | optional content; headings, paragraphs, lists, quotes, fenced code |
| `Diff` | `Diff(before, after, *, context=3, theme=None)` | optional content; line diff with semantic colors |

`Input` and `TextArea` expose their `State[str]` as `.text`. `secret=True`
masks paint output without changing the stored value.

## Actions and values

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Button` | `Button(label, *, on_activate, disabled=False, kind=ButtonKind.NEUTRAL, theme=None)` | focusable action with neutral/primary/ghost/danger roles and pointer states |
| `Toggle` | `Toggle(label, state=None, *, on_change=None, disabled=False, theme=None)` | shared boolean model |
| `Checkbox` | `Checkbox(label, state=None, *, on_change=None, disabled=False, theme=None)` | checkbox marker over the boolean model |
| `Radio` | `Radio(label, state=None, *, on_change=None, disabled=False, theme=None)` | select-only radio marker |
| `Slider` | `Slider(state=None, *, minimum=0.0, maximum=10.0, step=1.0, width=20, on_change=None, theme=None)` | stepped scalar value |
| `Link` | `Link(text, *, on_activate=None, target=None, disabled=False, theme=None)` | action-bearing text with optional OSC 8 target |

Activation is a callback, not a one-shot result. State remains readable after
the callback.

## Layout and containers

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Flow` | `Flow(children, *, gap=0)` | vertical document flow with natural heights |
| `Row` | `Row(children, *, gap=1, tracks=None)` | horizontal composition; default flex tracks share remaining width; children keep natural heights and align at the top |
| `Column` | `Column(children, *, gap=0, tracks=None)` | vertical composition; default intrinsic tracks use natural heights |
| `Grid` | `Grid(children, *, columns=2, gap=1)` | fixed-column grid |
| `Stack` | `Stack(children)` | overlapping children, bottom to top |
| `Align` | `Align(child, *, horizontal=CENTER, vertical=MIDDLE)` | anchor one child inside its granted rect |
| `Padding` | `Padding(child, *, insets=None)` | inset one child |
| `Split` | `Split(first, second, *, axis=Axis.X, weights=(1, 1), gap=0)` | two-child weighted split |
| `Spacer` | `Spacer(*, width=0, height=1)` | explicit empty space |
| `Sized` | `Sized(child, *, width=None, height=None)` | constrain one child to explicit preferred dimensions |
| `Panel` | `Panel(child, *, title="", frame=True, padding=1, border=None, theme=None, glyphs=None)` | padded bordered container; `frame=False` removes only the border |
| `Divider` | `Divider(*, label="", char=None, max_width=None, theme=None)` | adaptive horizontal rule with an optional label |
| `Collapsible` | `Collapsible(body, *, title="", state=None, on_change=None, theme=None)` | titled foldable section |
| `ScrollView` | `ScrollView(child, *, height=None, width=None, axes=(Axis.Y,), model=None, scrollbars=False, content_width=None, content_height=None)` | clipped one- or two-axis window with keyboard, wheel, and scrollbar drag input |

`TrackSpec("fixed", n)`, `TrackSpec("intrinsic")`, and `TrackSpec("flex", weight)`
describe Row/Column main-axis allocation. Gaps and insets are reserved before
flex space is distributed. `ScrollView` uses two-axis `ScrollModel` state;
`scroll_to_row()`/`scroll_by_rows()` and their x-axis counterparts clamp to the
content extent, while `reveal()` brings a content rectangle into view.
Containers never restyle their children.

## Data views

| Component | Constructor essentials | Behavior |
|---|---|---|
| `List` | `List(items, state=None, *, max_rows=8, on_activate=None, on_change=None, theme=None)` | virtualized single-selection list |
| `ListModel` | `ListModel(items, *, id_key=None, selected=None)` | stable item ids and selection across reorders |
| `Table` | `Table(rows, columns=None, *, headers=None, max_rows=20, on_activate=None, theme=None)` | convenience table with a four-sided border |
| `TableView` | `TableView(model, columns, *, max_rows=20, on_activate=None, theme=None)` | virtualized table over `TableModel` |
| `TableModel` | `TableModel(rows, *, id_key=None, selected=None, marked=None)` | rows, stable ids, selection, marks, sorting |
| `ColumnSpec` | `ColumnSpec(title, width=None, align="left", sort_key=None, accessor=None, min_width=1, max_width=None, intrinsic=False, wrap=False, overflow="ellipsis")` | typed column definition, sizing, wrapping, and value accessor |
| `Tree` | `Tree(nodes, *, expanded=None, selected=None, max_rows=20, on_activate=None, theme=None)` | convenience tree view with filtering and type-ahead |
| `TreeView` | `TreeView(model, *, max_rows=20, on_activate=None, theme=None)` | virtualized tree over `TreeModel` |
| `TreeModel` | `TreeModel(nodes, *, expanded=None, selected=None)` | nodes, expanded ids, selected id, visible flattening |
| `TreeNode` | `TreeNode(id, label, children=(), disabled=False)` | immutable tree node value |
| `ProgressBar` | `ProgressBar(state=None, *, maximum=1.0, width=20, label="", theme=None)` | determinate progress |
| `Spinner` | `Spinner(text="", *, frames=("-", "\\", "|", "/"), theme=None)` | deterministic host-advanced spinner |

`TableModel` selects and marks stable row ids. Sorting preserves the selected
id even when row positions change. `ColumnSpec.sort_key` is the only sorting
input; rendered text is never used as a hidden key.

## Choice and presets

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Option` | `Option(label, value, description="", *, disabled=False)` | explicit label/value pair |
| `Select` | `Select(options, state=None, *, max_rows=8, on_change=None, theme=None)` | compact single-selection view |
| `MultiSelect` | `MultiSelect(options, state=None, *, marked=None, max_rows=8, on_change=None, theme=None)` | marked multi-selection view |
| `RadioGroup` | `RadioGroup(options, state=None, *, max_rows=8, on_change=None, theme=None)` | radio marker preset over `Select` |
| `CheckboxGroup` | `CheckboxGroup(options, state=None, *, marked=None, max_rows=8, on_change=None, theme=None)` | checkbox marker preset over `MultiSelect` |
| `ComboBox` | `ComboBox(options, state=None, *, on_change=None, max_rows=6, theme=None)` | editable filter plus popup list |
| `Autocomplete` | `Autocomplete(options, state=None, *, on_change=None, max_rows=6, theme=None)` | combo-box preset for suggestion providers |
| `Tabs` | `Tabs(items, state=None, *, on_change=None, theme=None)` | horizontal selection strip |
| `NavList` | `NavList(items, state=None, *, on_change=None, theme=None)` | vertical navigation preset |
| `MenuBar` | `MenuBar(items, state=None, *, on_change=None, theme=None)` | horizontal menu preset |
| `ContextMenu` | `ContextMenu(options, state=None, *, max_rows=8, on_change=None, theme=None)` | compact anchored-menu preset |

Plain strings are converted with `Option.label(text)`. Passing an `Option`
keeps its explicit value, including `None`.

## Forms and feedback

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Field` | `Field(name, component, label="", value=None, validate=None)` | named field with explicit value accessor |
| `Form` | `Form(fields, *, on_submit=None, gap=0, theme=None)` | field layout, validation, submission |
| `FormModel` | `FormModel(fields)` | values, errors, submission state |
| `ValidationMessage` | `ValidationMessage(text="", *, theme=None)` | one validation error or hint line |
| `StatusLine` | `StatusLine(*, left=(), right=(), theme=None)` | quiet two-sided status row |
| `Notice` | `Notice(text, *, level="info", theme=None)` | inline message with `info`, `success`, `warning`, or `danger` |
| `ShortcutBar` | `ShortcutBar(items, *, theme=None)` | key/label hint row |

Forms never probe child attributes. A field without a `value` accessor raises
`ValueError` when read. `Form.focus_targets` exposes the field components for a
host-owned `FocusScope`.

## Overlays

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Dialog` | `Dialog(body, *, title="", buttons=(), on_close=None, on_open=None, on_invalidate=None, theme=None)` | centered modal panel with typed close values, focus trap, mouse buttons, and body paste |
| `ButtonSpec` | `ButtonSpec(label, value=None, disabled=False)` | dialog button declaration |
| `CommandPalette` | `CommandPalette(commands, *, on_close=None, theme=None)` | filtered command overlay |
| `FindBar` | `FindBar(on_search, *, on_close=None, theme=None)` | query overlay with typed search callback |
| `ToastStack` | `ToastStack(*, theme=None, max_items=4)` | timed notifications advanced by `tick(dt)` |
| `Tooltip` | `Tooltip(text, *, delay=0.5, theme=None)` | hover tooltip advanced by explicit host time |

`ToastStack` and `Tooltip` never read a clock. The host calls `tick(dt)` from
its session or animation loop.

## Optional content

| Component | Constructor essentials | Behavior |
|---|---|---|
| `Code` | `Code(text, *, language="", line_numbers=True, highlighter=None, wrap=WrapMode.CLIP, theme=None)` | plain or syntax-tinted code block |
| `Diff` | `Diff(before, after, *, context=3, line_numbers=False, wrap=WrapMode.CLIP, theme=None)` | contextual line diff with optional gutters |
| `Markdown` | `Markdown(text="", *, wrap=WrapMode.WORD, actions=True, highlighter=None, theme=None)` | headings, paragraphs, lists, quotes, tables, inline styles, links, and fenced code |
| `DrawingCanvas` | `DrawingCanvas(*, width=0, height=0, plot_marker="cell", glyphs=GLYPHS, theme=None)` | mutable cell canvas with cell/half/braille plotting |
| `PixelCanvas` | `PixelCanvas(*, width=0, height=0, marker=Marker.BRAILLE, palette=None, theme=None)` | layered 2×4 sub-cell canvas with palette, heat, and shape verbs |
| `Sparkline` | `Sparkline(values, *, width=None, height=1, marker="half", domain=None, style=None, theme=None)` | compact data plot; accepts a sequence or `State[Sequence[float]]` |

Optional content imports live under `motui.content`; they are not part of the
core root facade.

## Writing a component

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

Rules of thumb:

1. Return a measurement that fits the offered constraints.
2. Return child `LayoutBox` values from `arrange`; never save render-side hit
   maps.
3. Write only through `PaintTarget`; do not import terminal code.
4. Bind explicit `State` to `Node.mark_dirty()`.
5. Return `True` only for consumed interaction.
6. Use typed callbacks and shared models instead of adding another result
   mechanism.
