# Architecture and contract

MotUI 3 is built from one-way layers and five kinds of object: immutable
values, observable state, retained scene geometry, renderers, and policy. This
document is the current architecture reference and normative contract.
[COMPONENTS](COMPONENTS.md) is the component catalogue and
[MIGRATION](MIGRATION.md) records the incompatible 2.x cut.

## 1. Goals and non-goals

MotUI 3 aims to be usable, composable, predictable, decoupled, fast, testable,
consistent, and extensible. It adopts explicit measurement and arrangement
because correct hit testing and retained geometry require a layout tree.

It deliberately does not provide:

- a 2.x compatibility layer, aliases, deprecated spellings, or forwarding
  modules;
- a message bus, dependency-injection framework, router, persistence, or data
  fetching layer;
- implicit attribute invalidation or a generic one-shot result slot;
- terminal image or graphics protocols;
- a monolithic widget base class.

## 2. Locked decisions

1. The package remains `motui`; the current major is 3.0.0.
2. There are no backward-compatibility aliases or shims.
3. Values, state, scene, rendering, components, interaction, runtime, and
   testing are separate layers.
4. Components implement explicit `measure`, `arrange`, `paint`, and `hit_test`.
5. State uses explicit observable values, not `__setattr__` hooks.
6. Component behavior is composed through capabilities and shared models.
7. Typed callbacks replace `take()` results.
8. The demo is the separate `motui-demo` distribution.
9. Public naming is normalized once, with no legacy synonyms.
10. Performance budgets are part of the benchmark gate.

## 3. Layers and dependency rules

```text
motui
├── core          immutable values and pure functions
├── state         observable state, stores, computed values
├── scene         nodes, layout trees, hit trees
├── render        surfaces, canvas, painter, row diff
├── components    core components and thin presets
├── content       optional parsers and drawing surfaces
├── interaction   commands, key contexts, focus, overlays, routing
├── runtime       application, session, terminal, scheduler, event pump
├── testing       headless harness, emulator, snapshots
└── py.typed
```

```text
core  <-  state  <-  scene  <-  render  <-  components
core  <-  interaction       interaction <-  components
scene <-  interaction
core  <-  runtime
render <-  runtime
components <-  runtime
interaction <-  runtime
testing -> runtime, scene, render, interaction
content -> core, state, scene, render, components
```

`import-linter` enforces nine contracts:

| Rule | Meaning |
|---|---|
| `core has no I/O` | core may not import I/O, terminal, or async modules |
| `core is a leaf` | core knows no higher layer |
| `state depends only on core` | observable state has no scene or terminal knowledge |
| `scene depends only on core and state` | layout and hit testing know no renderer or runtime |
| `render depends only on core and scene` | rendering knows no components or application policy |
| `interaction depends only on core, state and scene` | routing uses narrow services |
| `components stay above the runtime boundary` | components never import runtime or testing |
| `content stays below the runtime boundary` | optional content never imports interaction, runtime, or testing |
| `production never imports testing` | test helpers are compose-only utilities |

The root package is a curated facade. Complete APIs live one level deeper, and
no namespace forwards a name owned by another namespace.

## 4. Modules

### core

| Module | Responsibility |
|---|---|
| `events.py` | events and `EventSource` |
| `geom.py` | `Axis`, `Pos`, `Size`, `Rect`, `Insets` |
| `text.py` | width, grapheme clusters, wrapping, fitting, tab normalization |
| `style.py` | `Color`, `ColorMode`, `Style`, palette quantization |
| `theme.py` | `Theme`, role groups, `Styles`, shipped constructors |
| `glyphs.py` | `Glyphs`, `Border`, structural marks |
| `layout.py` | `Constraints`, `Measurement`, layout policies, alignment |
| `metrics.py` | shared spacing, density, and default row counts |

### state

`State[T]` is a mutable observable value. `Computed[T]` caches a derivation over
explicit dependencies. `Store` groups named states and computed values.
`batch()` coalesces notifications. Subscriptions are disposable and idempotent.

### scene

`Node` provides identity, children, version, and dirty flags. `LayoutBox` is an
immutable arrangement result. `LayoutTree` retains the root box and generation.
`Scene` owns the current tree and performs hit testing against it.

`PaintTarget` is the narrow clipped-writing protocol used by components.
`motui.render.Canvas` implements it, so scene code does not import renderer
code.

### render

`Canvas` is a clipped mutable buffer. It keeps parallel primitive arrays for
characters, styles, links, and actions, then materializes one `Segment` per
styled run. `Renderer` paints a retained tree and optional overlays into a
`Surface`. `Painter` is a pure row differ.

### components and content

`components` contains text, input, layout, containers, actions, data, forms,
feedback, overlays, shared models, and thin presets. `content` contains optional
`Code`, `Diff`, `Markdown`, `DrawingCanvas`, `PixelCanvas`, and `Sparkline`
renderers outside the core facade.

### interaction

`CommandRegistry`, `KeyContext`, `KeyContextStack`, `FocusManager`,
`FocusScope`, `OverlayStack`, `Pointer`, `DragController`, and `EventRouter`
are narrow services. The router is first-claim-wins and receives services, not
an application object.

### runtime

`Application` composes a scene, renderer, router, and session. `Session` owns
virtual time, timers, dirty state, and lifecycle. `TerminalOptions` and
`Screen` define the terminal edge. `KeyDecoder` and `RawTerminalKeys` translate
bytes into events. `TerminalPainter` writes changed rows with one write and one
flush per frame.

### testing

`headless_app` creates a real application over a `HeadlessScreen` and VT
emulator. `ScriptedEvents` replays input. `snapshot` returns deterministic
plain text. Production modules never import `motui.testing`.

## 5. Ownership and construction

| Object | Owns | Constructed by |
|---|---|---|
| `Style`, `Theme`, `Rect`, `Constraints`, events | immutable values | host or component |
| `State`, `Computed`, `Store` | observable values and subscriptions | host or component |
| `Node` | identity, children, dirty flags | component |
| `LayoutBox`, `LayoutTree` | arrangement geometry | `Scene.layout` |
| `Canvas`, `Surface` | one frame's cells and immutable result | renderer or host |
| `ScrollModel`, `TableModel`, `TreeModel`, `FormModel` | shared component state | component or host |
| `Session` | clock, timers, dirty flag, stopped state | `Application` |
| `Terminal` | one screen and event source | `Application` or host |
| `Application` | scene, renderer, router, session, terminal | host |

Core values are frozen, keyword-only where practical, and defaulted for
additive growth. `tools/growth.py` proves defaulted fields on `Constraints`,
`Measurement`, `Rect`, `LayoutBox`, and `Surface` remain additive.

## 6. Normative value rules

- `Pos`, `Size`, `Rect`, `Insets`, `Axis`, `Constraints`, `Measurement`,
  `Style`, `Theme`, `Styles`, `Glyphs`, `Border`, `Cell`, `Segment`, `Line`,
  `Surface`, and every event are immutable values.
- Coordinates are 0-based. `Rect.right` and `Rect.bottom` are exclusive.
- `Axis.X` divides width; `Axis.Y` divides height. Direction strings are not
  accepted.
- `Constraints` has non-negative `min_width`, `max_width`, `min_height`, and
  optional `max_height`. Inverted ranges raise `ValueError`.
- `Measurement` returns non-negative width and height and must fit its
  constraints. `Measurement.constrain()` clamps a preferred size to both
  minimum and maximum bounds, including zero-sized budgets.
- `Rect.split(axis, weights, min_size=0)` accepts non-negative shares with a
  positive sum.
- Control characters are removed at the content boundary. Tabs normalize to
  one space.
- Display width always comes from the shared grapheme and width engine, never
  from `len()` alone.

## 7. Observable state contract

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

## 8. Scene and component contract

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

## 9. Row model and surface invariants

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
- `Surface.of(rows, width)` clips and pads; `Surface.clipped(rows, width)`
  clips and preserves short rows.
- `Surface` rows are never wider than `Surface.width`. `OVERFLOW` is a component
  policy; containers clip at their edge.
- `Surface.overlay(base)` returns the larger width and height and normalizes the
  result.
- `Line` and `Surface` are read-only sequences of their value types.

## 10. Canvas and painter contract

- `Canvas(width, height)` is a clipped mutable buffer for one frame.
- `Canvas.clip(rect)` returns a view over the same buffer with a narrower clip.
- `Canvas.write()` drops glyphs that cross the clip, writes whole grapheme
  clusters, repairs intersected wide cells, and preserves link/action metadata.
- `Canvas.fill()` fills the clipped intersection of a rectangle.
- `Canvas.surface()` materializes an immutable `Surface`.
- `Renderer.paint_tree()` owns child recursion. Containers paint only their own
  chrome, labels, and scrollbars, so every retained box is painted exactly once.
- `Painter.paint(surface)` returns only changed `(row_index, line)` pairs.
- `TerminalPainter` writes one payload and flushes once per changed frame. An
  unchanged frame writes zero bytes.

## 11. Component conventions

- The primary content is the single positional argument; configuration is
  keyword-only.
- The common tail is `id`, `state`, `theme`, `styles`, `glyphs`, `keymap`,
  then callbacks.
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

## 12. Shared component models

### ScrollModel

`ScrollModel` owns independent x/y axes. Each axis has an offset, content
extent, and viewport extent; `max_offset` is `max(0, extent - viewport)`.
`scroll_to`/`scroll_by` move the vertical axis and `scroll_to_x`/`scroll_by_x`
move the horizontal axis. `reveal` brings a content rectangle into view with
minimal movement. `ScrollView` uses this model for clipped child windows and
routes keyboard, wheel, and scrollbar drag input through the same state.

### TextEditModel

`TextEditModel` owns text, a grapheme-aligned caret, an optional selection,
and undo/redo history. `Input` and `TextArea` are thin views over this model;
the model never imports terminal or render code.

### TableModel

`TableModel` owns rows, stable row ids, selected id, marked ids, and sorting.
The default id is `row.id` when present, otherwise `str(row)`. Duplicate ids
raise `ValueError`. Sorting preserves selection by id. `ColumnSpec.sort_key` is
a typed callback; rendered text is never the sorting key.
`ColumnSpec.accessor` extracts the displayed value from a row; without it the
row itself is stringified.

`TableView` virtualizes visible rows and paints a complete four-sided outer
border by default. `Table` is a convenience component over the model and view.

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

## 13. Interaction contract

- `Command` is a frozen value with `id`, `title`, `handler`, optional group,
  keybindings, and enabled predicate.
- `CommandRegistry` rejects duplicate ids and binds command ids to a
  `KeyContext`.
- `KeyContextStack` and `OverlayStack` are topmost-first.
- `FocusManager` owns a stack of `FocusScope` values and the active focus ring.
  It is the only writer of component focus state, skips disabled or
  unreachable targets, and supports automatic discovery from a component tree.
- `EventRouter` is first-claim-wins: overlays, key contexts, default Tab
  traversal, focused key/paste handlers, drag capture, wheel routing, then
  pointer reports.
- `PasteEvent` is routed to the focused editable component. Wheel events walk
  the retained hit ancestry to the nearest scrollable component.
- A component hook returns `True` only when it consumes the event.
- Mouse hit testing is a host operation over `Scene.hit_test()`; the router
  does not own render-time geometry.

## 14. Runtime and terminal contract

- `Application(root, *, terminal=None, throttle=0.03)` composes a scene,
  renderer, router, session, and optional terminal.
- `Session` owns the clock, timers, dirty flag, and stopped state. Component
  state invalidation is bridged from `Node` through `Scene` to
  `Session.request_render()`.
- `Application.every()` and `Application.animation()` request a frame after
  each callback. The event loop polls screen size while idle so a resize does
  not depend on a synthetic input event.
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

## 15. Component tiers and default style

| Tier | Examples |
|---|---|
| Core | text, rich text, input, text area, actions, layout, containers, data, forms, feedback, overlays |
| Thin presets | choice controls, navigation, menus, command palette, find, toasts, tooltips, shortcut hints, links |
| Optional content | `Code`, `Diff`, `Markdown`, `DrawingCanvas`, `PixelCanvas`, `Sparkline` |

- `Theme()` and `DEFAULT_THEME` restore the Ink & Signal dark defaults used by
  MotUI 2.x. `Theme.terminal()` is the explicit transparent, quiet variant.
  `Theme.signal()` and `Theme.dark()` share the Ink & Signal palette.
- `Theme.light()` is an explicit light theme.
- `Theme.flat()` removes surface fills and relies on attributes.
- `Theme.auto(env)` selects light or dark from an explicit environment mapping.
- Components never hard-code colors, border characters, or glyph seats.
- `Table` is the exception to quiet borders: its complete four-sided outer
  border is always present by default.

## 16. Lifecycle

```text
Application.run()
  asyncio.run(Application.run_async())
    Terminal.enter()
    on_start()
    loop:
      render when session.dirty
      wait for input or the next timer deadline
      dispatch event or tick timers
    on_stop()
    Terminal.leave()
```

- `run_async()` and `run()` own the same terminal bracket.
- EOF and `quit()` end the loop; teardown always restores the terminal.
- `Session.advance(dt)` moves virtual time without sleeping.
- `every()` and `animation()` schedule absolute deadlines through cancellable
  `Timer` values.
- Callback exceptions propagate after clean terminal teardown.

## 17. Rendering pipeline

```text
Component.measure(Constraints) -> Measurement
Component.arrange(Rect, Constraints) -> LayoutBox
Scene.layout(...) -> LayoutTree
Renderer.render(tree, overlays) -> Surface
TerminalPainter.paint(Surface) -> changed rows -> Screen
```

`Canvas.write()` sanitizes content once per write, clips geometrically, and
stores primitive arrays. `Canvas.surface()` creates one segment per styled run.
`TerminalPainter` trims trailing unstyled filler because each row is cleared
before writing. This avoids autowrap at the right edge and reduces bytes without
changing visible output.

## 18. Performance model

| Workload | Target |
|---|---|
| Idle frame | O(1), no layout or paint |
| Scene 100×30 | p95 < 4 ms |
| Dashboard 200×60 | p95 < 8 ms |
| 10k-row table scroll | < 1 ms/notch |
| Overlay 100×30 | p95 < 2 ms |
| Unchanged frame | zero terminal bytes |

The hot path avoids per-cell dataclasses, repeated width scans, and per-cell
segments. Width measurement is cached, blank rows share defaults, and table
and tree views materialize only visible rows.

`tools/framebench.py --check-budgets` records p50/p95, enforces these budgets,
and prints a deterministic render hash. Semantic goldens and API snapshots are
exact gates.

## 19. Testing strategy

- Core values, state, scene, render, interaction, runtime, components, and
  content have focused unit tests.
- `headless_app` exercises the real application pipeline without a TTY.
- `ScriptedEvents` replays input without sleeping.
- `Emulator` rebuilds the cell grid from painter bytes.
- Nine Signal Lab semantic goldens pin visible output.
- `tools/api.py` pins exported names and selected method signatures.
- `tools/growth.py` proves defaulted value fields remain additive.
- Core and demo wheels are built and installed into a temporary environment for
  smoke testing.

## 20. Errors

| Situation | Answer |
|---|---|
| Invalid argument value or enum | `ValueError` |
| Missing node, command, or state id | `KeyError` |
| Wrong container or lifecycle operation | `RuntimeError` |
| Duplicate node or row id | `ValueError` |
| Invalid terminal configuration | `ValueError` |
| Disabled or unreachable interaction | no-op / `False` |
| Component callback exception | propagate; runtime tears down cleanly |

## 21. Public surface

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

The root facade is intentionally small. There are no alias modules, deprecated
spellings, forwarding packages, or compatibility shims.

## 22. Extension points

| Add | Do this |
|---|---|
| a component | implement `measure`, `arrange`, `paint`, and `hit_test` |
| a container | compose child components and return child `LayoutBox` values |
| a stateful control | accept or create `State` and bind it to a `Node` |
| a command | add a `Command` to a `CommandRegistry` |
| an overlay | implement the `Overlay` protocol and add it to `OverlayStack` |
| a terminal screen | implement or subclass `Screen` and pass it through `TerminalOptions` |
| a theme | use `dataclasses.replace` or `Theme.from_palette` |
| optional content | add it to `motui.content` without changing the component protocol |

## 23. Architecture decisions

The current 3.0 decisions are recorded in [ADR-031](adr/ADR-031.md) through
[ADR-036](adr/ADR-036.md). The [ADR index](adr/README.md) is the complete list.
