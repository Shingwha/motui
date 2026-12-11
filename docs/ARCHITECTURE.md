# Architecture

MotUI 3 is built from one-way layers and five kinds of object: immutable
values, observable state, retained scene geometry, renderers, and policy. This
page describes the mechanisms; [CONTRACT](CONTRACT.md) is normative and
[WIDGETS](WIDGETS.md) is the component catalogue.

## 1. Layers and dependency rules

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

`import-linter` enforces nine contracts in `pyproject.toml`:

| Rule | Meaning |
|---|---|
| `core has no I/O` | `motui.core` may not import I/O, terminal, or async modules |
| `core is a leaf` | core knows no state, scene, render, component, interaction, runtime, or testing layer |
| `state depends only on core` | observable state has no scene or terminal knowledge |
| `scene depends only on core and state` | layout and hit testing know no renderer or runtime |
| `render depends only on core and scene` | rendering knows no components or application policy |
| `interaction depends only on core, state and scene` | routing uses narrow services, not concrete widgets |
| `components stay above the runtime boundary` | components never import runtime or testing |
| `content stays below the runtime boundary` | optional content never imports interaction, runtime, or testing |
| `production never imports testing` | test helpers are compose-only utilities |

The root package is a curated facade. Complete APIs live one level deeper, and
no namespace forwards a name owned by another namespace.

## 2. Modules

### core

| Module | Responsibility |
|---|---|
| `events.py` | `Event`, `KeyEvent`, `MouseEvent`, `PasteEvent`, `ResizeEvent`, `FocusEvent`, `EventSource` |
| `geom.py` | `Axis`, `Pos`, `Size`, `Rect`, `Insets`; rectangle algebra |
| `text.py` | width, grapheme clusters, wrapping, fitting, tab normalization |
| `style.py` | `Color`, `ColorMode`, `Style`, palette quantization |
| `theme.py` | `Theme`, role groups, `Styles`, shipped theme constructors |
| `glyphs.py` | `Glyphs`, `Border`, width-audited structural marks |
| `layout.py` | `Constraints`, `Measurement`, layout policies and alignment enums |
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

### components

`basic.py`, `text.py`, and `input.py` contain text and input primitives.
`layout.py`, `containers.py`, and `scroll.py` contain composition and the shared
`ScrollModel`. `actions.py`, `data.py`, `form.py`, `table.py`, and `tree.py`
contain controls and shared models. `overlays.py`, `feedback.py`, and
`presets.py` contain thin compositions and feedback surfaces.

### content

`Code`, `Diff`, and `Markdown` are optional content renderers. `DrawingCanvas`
and `PixelCanvas` are explicit-size drawing surfaces. `Sparkline` is a compact
data plot. They live outside the core component facade and may evolve without
changing the component protocol.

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

## 3. Ownership and construction

| Object | Owns | Constructed by |
|---|---|---|
| `Style`, `Theme`, `Rect`, `Constraints`, events | immutable values | host or component |
| `State`, `Computed`, `Store` | observable values and subscriptions | host or component |
| `Node` | identity, children, dirty flags | component |
| `LayoutBox`, `LayoutTree` | arrangement geometry | `Scene.layout` |
| `Canvas`, `Surface` | one frame's cells and immutable result | renderer or host |
| `TableModel`, `TreeModel`, `FormModel`, `ScrollModel` | shared component state | component or host |
| `Session` | clock, timers, dirty flag, stopped state | `Application` |
| `Terminal` | one screen and event source | `Application` or host |
| `Application` | scene, renderer, router, session, terminal | host |

Core values are frozen, keyword-only where practical, and defaulted for
additive growth. `tools/growth.py` proves defaulted fields on `Constraints`,
`Measurement`, `Rect`, `LayoutBox`, and `Surface` remain additive.

## 4. Lifecycle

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
- One paint is one `TerminalPainter.paint` call: one write and one flush,
  optionally wrapped in synchronized-update escapes.
- An unchanged frame writes zero bytes.

## 5. State and dirty tracking

Components bind explicit state to their node:

```python
self.text.subscribe(lambda _value: self.node.mark_dirty())
```

`Node.mark_dirty()` updates independent `measure`, `arrange`, and `paint`
flags and propagates invalidation to ancestors. There is no attribute setter
hook. In-place mutations call `mark_dirty()` explicitly.

`Scene.layout()` validates the root measurement, arranges the tree, retains it,
and advances the generation. Hit testing reads only the retained tree, so it
works before paint and cannot drift from render-time side effects.

## 6. Rendering pipeline

```text
Component.measure(Constraints) -> Measurement
Component.arrange(Rect, Constraints) -> LayoutBox
Scene.layout(...) -> LayoutTree
Renderer.render(tree, overlays) -> Surface
TerminalPainter.paint(Surface) -> changed rows -> Screen
```

`Canvas.write()` sanitizes content once per write, clips geometrically, and
stores primitive arrays. `Canvas.surface()` creates one segment per styled run.
`Surface.of()` and `Surface.clipped()` remain the public immutable builders.

`TerminalPainter` trims trailing unstyled filler because each row is cleared
before writing. This avoids autowrap at the right edge and reduces bytes without
changing visible output.

## 7. Interaction model

`EventRouter.dispatch()` is first-claim-wins:

1. open overlays, newest first;
2. key contexts, newest first;
3. the focused component's typed hook or activation fallback;
4. drag reports while a drag is active;
5. pointer reports for the host to resolve against the retained hit tree.

Components declare capabilities such as `focusable` and `activatable` and
implement typed hooks such as `on_key`, `on_paste`, and `on_click`. A hook
returns `True` only when it consumes the event.

`FocusManager` owns scopes and the active focus ring. `OverlayStack` owns modal
ordering. `Pointer` and `DragController` hold interaction state. None of these
services reaches into `Application` private fields.

## 8. Component model

Complex components share models:

| Model | Owns |
|---|---|
| `ScrollModel` | offset, content extent, viewport |
| `TableModel` | rows, stable ids, selection, marks, sorting |
| `TreeModel` | nodes, expanded ids, selected id, visible flattening |
| `FormModel` | fields, validation errors, submission |
| `SelectionMode` | single, multiple, and toggle selection vocabulary |

`Select` and `MultiSelect` share one option view. `RadioGroup` and
`CheckboxGroup` are marker presets. `ComboBox` and `Autocomplete` share the
editable filter model. `Table` and `Tree` are convenience components over their
models and virtualized views.

All components start unfocused. Constructors do not accept `focused=True`.
Forms expose `focus_targets` rather than mutating child focus flags. Dialogs
and overlays are ordinary components composed by the runtime.

## 9. Public API conventions

- Primary content is the single positional argument; configuration is
  keyword-only.
- The common tail is `id`, `state`, `theme`, `styles`, `keymap`, then callbacks.
- `Option(label, value)` requires an explicit value; `Option.label(text)` is
  the label-as-value shortcut.
- Callbacks are typed and component-specific. There is no generic result slot.
- `request_render()` schedules a frame; `render_now()` renders immediately.
- Invalid values raise `ValueError`; missing ids raise `KeyError`; lifecycle
  misuse raises `RuntimeError`; disabled or unreachable interaction is a no-op.

## 10. Performance model

The renderer is designed around these budgets:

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

`tools/framebench.py` records p50/p95 and a deterministic render hash. Timing
numbers are diagnostics; semantic goldens and API snapshots are exact gates.

## 11. Extension points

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

## 12. Deliberate non-goals

MotUI 3 does not provide a compatibility layer, a message bus, implicit
attribute invalidation, a generic `take()` result slot, terminal media
protocols, or a monolithic widget base class. The external demo is an example
consumer, not part of the library contract.
