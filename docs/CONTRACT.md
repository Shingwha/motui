# Contract

This page is the normative layer for MotUI 3.0. It states the rules the
implementation and tests are written against. [ARCHITECTURE](ARCHITECTURE.md)
explains the mechanisms, [WIDGETS](WIDGETS.md) maps the rules to constructors,
and [MIGRATION](MIGRATION.md) records the incompatible 2.x cut.

## 1. Values and immutability

- `Pos`, `Size`, `Rect`, `Insets`, `Axis`, `Constraints`, `Measurement`,
  `Style`, `Theme`, `Styles`, `Glyphs`, `Border`, `Cell`, `Segment`, `Line`,
  `Surface`, and every event are immutable values.
- Core values are keyword-only where practical and defaulted for additive
  growth.
- `Surface.of(rows, width)` clips and pads; `Surface.clipped(rows, width)`
  clips and preserves short rows.
- `Line` and `Surface` are read-only sequences of their value types.
- Control characters are removed at the content boundary. Tabs normalize to
  one space.
- Display width always comes from the shared grapheme and width engine, never
  from `len()` alone.

## 2. Geometry and constraints

- Coordinates are 0-based. `Rect.right` and `Rect.bottom` are exclusive.
- `Axis.X` divides width; `Axis.Y` divides height. Direction strings are not
  accepted.
- `Constraints` has `min_width`, `max_width`, `min_height`, and optional
  `max_height`. Negative dimensions and inverted ranges raise `ValueError`.
- `Measurement` returns non-negative width and height and must fit its
  constraints.
- `Rect.split(axis, weights, min_size=0)` divides a rectangle into one child
  per weight. Weights are non-negative shares with a positive sum.

## 3. Observable state

```python
class State(Generic[T]):
    def get(self) -> T: ...
    def set(self, value: T) -> bool: ...
    def update(self, fn: Callable[[T], T]) -> bool: ...
    def subscribe(self, fn: Callable[[T], None]) -> Subscription: ...
```

- `set()` and `update()` compare by equality first; unchanged values do not
  notify.
- Every effective change increments `version` once.
- `Computed[T]` derives from explicit dependencies and caches until a dependency
  changes.
- `Store` groups named states and computed values.
- `batch()` coalesces multiple changes into one notification pass.
- Subscriptions are disposable and idempotent.
- Components bind state to node dirty flags. There is no `__setattr__`
  invalidation hook.

## 4. Scene and component protocol

```python
class Component(Protocol):
    def measure(self, constraints: Constraints) -> Measurement: ...
    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox: ...
    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None: ...
    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None: ...
```

- `measure` is pure with respect to time, I/O, focus, and scene state.
- `arrange` places the node and its children and returns an immutable
  `LayoutBox`.
- `paint` writes into a clipped target and does not mutate the node.
- `hit_test` reads the retained `LayoutBox`; it never depends on the last paint
  call.
- `PaintTarget` exposes `write`, `fill`, and `clip`. `write` accepts optional
  `link` and `action` metadata.
- `Scene.layout()` validates the root measurement, retains the resulting tree,
  and advances the layout generation.
- Hit testing walks the retained tree top-down and returns the deepest owning
  node. A miss is `None`, never a clamped position.

`Node` provides identity, children, version, and independent `measure`,
`arrange`, and `paint` dirty flags. `mark_dirty()` propagates invalidation to
ancestors. Components call it explicitly for in-place mutations.

## 5. Row model and surface invariants

```python
@dataclass(frozen=True, slots=True)
class Segment:
    text: str
    style: Style = Style()
    link: str | None = None
    action: str | None = None

@dataclass(frozen=True, slots=True)
class Cell:
    char: str = " "
    style: Style = Style()
    link: str | None = None
    action: str | None = None
```

- `Segment` and `Cell` construction is the content door. Control characters are
  deleted; a tab becomes one space; empty link/action values become `None`.
- `link` participates in equality; `action` does not because it never reaches a
  byte. Both survive style changes, cuts, wraps, and coalescing.
- `Segment.width` is the display width through the shared text engine.
- `Line.from_text(text, style=None)` builds one segment; `""` is an empty row.
- `Line.reflow(mode, width)` is the one width response. `WrapMode` is `WORD`,
  `CHAR`, `ELLIPSIS`, `CLIP`, or `OVERFLOW`.
- `Line.pad(width)` appends spaces and never truncates.
- `Line.fill(width, style)` grows with a style underneath the content.
- `Line.overlay(base)` paints this row over `base`; a plain unstyled space is
  transparent.
- `Surface` rows are never wider than `Surface.width`. `OVERFLOW` is a component
  policy; containers clip at their edge.
- `Surface.overlay(base)` returns the larger width and height and normalizes the
  result.

## 6. Canvas and painter

- `Canvas(width, height)` is a clipped mutable buffer for one frame.
- `Canvas.clip(rect)` returns a view over the same buffer with a narrower clip.
- `Canvas.write()` drops glyphs that cross the clip and preserves link/action
  metadata.
- `Canvas.fill()` fills the clipped intersection of a rectangle.
- `Canvas.surface()` materializes an immutable `Surface`.
- `Painter.paint(surface)` returns only changed `(row_index, line)` pairs.
- `TerminalPainter` writes one payload and flushes once per changed frame. An
  unchanged frame writes zero bytes.

## 7. Component conventions

- The primary content is the single positional argument; configuration is
  keyword-only.
- The common tail is `id`, `state`, `theme`, `styles`, `keymap`, then callbacks.
- Explicit data pairs such as `Field(name, component)`,
  `Option(label, value)`, and `ColumnSpec(title, width)` keep their data
  arguments positional.
- `Option(label, value)` requires an explicit value. `None` is valid.
  `Option.label(text)` uses the label as the value.
- No constructor accepts `focused=True`; focus is runtime state owned by
  `FocusManager`.
- Components never infer form values by probing attribute names.
- Callbacks are typed and component-specific. There is no generic result slot.
- Disabled or unreachable interaction is a no-op or `False`, never an
  exception.

## 8. Shared component models

### ScrollModel

`ScrollModel` owns `offset`, `extent`, and `viewport`. `max_offset` is
`max(0, extent - viewport)`. `scroll_to(row)` clamps and `scroll_by(delta)`
moves relative to the current offset. `ScrollView` uses this model for its
clipped child window.

### TableModel

`TableModel` owns rows, stable row ids, selected id, marked ids, and sorting.
The default id is `row.id` when present, otherwise `str(row)`. Duplicate ids
raise `ValueError`. Sorting preserves selection by id. `ColumnSpec.sort_key` is
a typed callback; rendered text is never the sorting key.

`ColumnSpec.accessor` extracts the displayed value from a row; without it the
row itself is stringified. `TableView` virtualizes visible rows and paints a
complete four-sided outer border by default. `Table` is a convenience component
over the model and view.

### TreeModel

`TreeModel` owns nodes, expanded ids, and selected node id. `visible()` yields
`(node, depth)` pairs in display order. Expansion and selection reference
stable node ids. `Tree` is a convenience component over `TreeModel` and
`TreeView`.

### FormModel

`FormModel` owns fields, validation errors, and submission. Each `Field` has an
explicit `value` accessor and optional validator. Missing accessors raise
`ValueError`. Submission calls `on_submit(values)` only when validation passes.
`Form` exposes `focus_targets` and does not mutate child focus flags.

## 9. Interaction

- `Command` is a frozen value with `id`, `title`, `handler`, optional group,
  keybindings, and enabled predicate.
- `CommandRegistry` rejects duplicate ids and binds command ids to a
  `KeyContext`.
- `KeyContextStack` and `OverlayStack` are topmost-first.
- `FocusManager` owns a stack of `FocusScope` values and the active focus ring.
- `EventRouter` is first-claim-wins: overlays, key contexts, focused component,
  drag, then pointer reports.
- A component hook returns `True` only when it consumes the event.
- Mouse hit testing is a host operation over `Scene.hit_test()`; the router
  does not own render-time geometry.

## 10. Runtime and terminal edge

- `Application(root, *, terminal=None, throttle=0.03)` composes a scene,
  renderer, router, session, and optional terminal.
- `Session` owns the clock, timers, dirty flag, and stopped state.
- `TerminalOptions` is frozen and keyword-only: `stream`, `input`, `mouse`,
  `paste`, `focus_events`, `color_mode`, `sync`, and `screen`.
- `MouseMode` is `OFF`, `BUTTON`, `DRAG`, or `MOVE`.
- `Screen` is an ABC with size, liveness, encoding, lifecycle, write, flush,
  refresh, close, and an optional clipboard hook.
- `HeadlessScreen` records bytes and never interprets them.
- `KeyDecoder` converts bytes into typed events; `RawTerminalKeys` owns raw
  terminal input and restoration.
- `Application.run()` suppresses `KeyboardInterrupt` after clean teardown.
- `render_surface()` lays out and renders without writing terminal bytes;
  `render_now()` renders immediately.

## 11. Themes and default style

- `Theme()` and `Theme.terminal()` are the terminal-native default: transparent
  surfaces and quiet roles.
- `Theme.signal()` and `Theme.dark()` share the Ink & Signal dark palette.
- `Theme.light()` is an explicit light theme.
- `Theme.flat()` removes surface fills and relies on attributes.
- `Theme.auto(env)` selects light or dark from an explicit environment mapping.
- Components never hard-code colors, border characters, or glyph seats.
- `Table` is the exception to quiet borders: its complete four-sided outer
  border is always present by default.

## 12. Errors

| Situation | Answer |
|---|---|
| Invalid argument value or enum | `ValueError` |
| Missing node, command, or state id | `KeyError` |
| Wrong container or lifecycle operation | `RuntimeError` |
| Duplicate node or row id | `ValueError` |
| Invalid terminal configuration | `ValueError` |
| Disabled or unreachable interaction | no-op / `False` |
| Component callback exception | propagate; runtime tears down cleanly |

## 13. Public surface

The root facade is intentionally small. Complete APIs live in their owning
namespaces:

| Namespace | Responsibility |
|---|---|
| `motui.core` | immutable values and pure functions |
| `motui.state` | observable state |
| `motui.scene` | retained layout and hit trees |
| `motui.render` | surfaces, canvas, painter |
| `motui.components` | core components and thin presets |
| `motui.content` | optional content and drawing components |
| `motui.interaction` | commands, focus, overlays, routing |
| `motui.runtime` | application/session and terminal edge |
| `motui.testing` | headless harness, emulator, snapshots |

`tools/api.py --check` pins exported names and selected method signatures.
There are no alias modules, deprecated spellings, forwarding packages, or
compatibility shims.
