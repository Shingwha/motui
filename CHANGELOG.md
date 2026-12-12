# Changelog

All notable changes to MotUI are documented here. Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Earlier release
history remains available in Git; this file describes the 3.0 line.

## [Unreleased]

### Fixed

- Grapheme clusters, combining marks, ZWJ emoji, and wide-cell overwrites now
  preserve display-width invariants in `Canvas` and text wrapping.
- Layout measurement and arrangement share track allocation, reserve gaps and
  insets first, and honor zero-sized constraints.
- Focus state is synchronized by `FocusManager`, with default Tab traversal,
  automatic focus discovery, paste routing, wheel routing, hover transitions,
  and drag capture.
- `State`/`Node` invalidation requests an application frame; timers and
  animations repaint after callbacks, and idle terminal resizes are detected.
- Input and text areas now have grapheme-aware caret, selection, undo/redo,
  placeholder, click docking, and viewport following.
- Modal dialogs now share stationary press/release and drag semantics with the
  main router, consume their own pointer/wheel/paste events, and route arrows
  to editable bodies.
- Table sorting restores the original row order when cleared; table widths and
  code rows are cached to keep scrolling and large documents within budget.
- Component measurement honors minimum and zero-sized constraints.
- Control styles now separate prompt/marker/label colors, keep Button/Input
  backgrounds to content width, preserve toast/tooltip bands under text, and
  reserve the Demo status row before painting scene content.
- Markdown caches multiple measured widths, and pixel/drawing canvases skip
  unstyled blank writes to keep restored visuals within frame budgets.
- Rendering now coalesces styled runs in linear time, caches derived widths and
  sparkline surfaces, preserves grapheme clusters in fast paths, and avoids
  repainting for unconsumed input or unchanged terminal rows.
- Markdown accepts unhashable custom highlighters, and Code/Markdown reuse the
  default syntax engine per theme.

### Added

- Two-axis `ScrollModel`/`ScrollView`, optional scrollbars, natural content
  extents, reveal policies, and keyboard/wheel/drag scrolling.
- `TrackSpec`, `Sized`, `Divider`, `ListModel`, button kinds, and complete
  pointer semantics for data views, presets, sliders, and overlays.
- Layered pixel drawing, value-space plotting, syntax highlighting, richer
  Markdown, contextual diffs, and stateful sparklines in `motui.content`.

### Changed

- `Theme()` and `DEFAULT_THEME` are now terminal-native neutral themes with
  transparent surfaces, attribute-based states, and ANSI accent names. The
  overlapping `dark`, `light`, `flat`, `terminal`, `signal`, and `auto`
  constructors are removed; custom palettes use `Theme.from_palette()`.
- `TableView` restores the complete padded grid, natural column widths, row
  rules, consistent border styling, and natural grid height.
- `Panel` titles use the classic `─ title ─` border form; `Row` children keep
  natural heights and align at the top. `Divider` remains centered.
- Component state binding, surface blitting, and measurement clamping now share
  single implementations.
- The external `motui-demo` distribution is now LIFE ENGINE: a 48×24
  square-cell cellular-automata laboratory with Conway/HighLife/Seeds/Day &
  Night rules, classic patterns, trails, live statistics, JSON projects, and a
  deterministic living starter scene.
- `framebench.py` measures LIFE ENGINE editor rendering and 32 gen/s simulation
  in addition to the generic table and overlay workloads.

## [3.0.0] — 2026-12-11

**A new model, not a compatibility release.** MotUI 3 separates immutable
values, observable state, retained scene geometry, rendering, components,
interaction, runtime, and testing. The 2.x API is removed without aliases or
forwarding modules. The full map is in [MIGRATION](docs/MIGRATION.md).

### Breaking

- `App`, `Runtime`, `Workspace`, `Document`, `Section`, `Pane`, `Frame`, and
  `Widget` are replaced by `Application`, `Session`, `Scene`, `Node`, and the
  `Component` protocol.
- `motui.kernel`, `motui.widgets`, `motui.terminal`, and `motui.pixel` are
  replaced by `motui.core`, `motui.state`, `motui.scene`, `motui.render`,
  `motui.components`, `motui.content`, and `motui.runtime`.
- `render(Constraints) -> Surface` is replaced by explicit `measure`,
  `arrange`, `paint`, and `hit_test` phases with retained `LayoutTree`
  geometry.
- `Widget.__setattr__` invalidation, `touch()`, and `generation` are replaced
  by explicit `State` subscriptions and `Node.mark_dirty()`.
- `take()` and one-shot result slots are removed. Components use typed
  callbacks and readable state.
- `ScrollPanel` is replaced by `ScrollView` and `ScrollModel`.
- `Table` and `Tree` are split into shared models and virtualized views;
  convenience `Table` and `Tree` components remain.
- `Option(label)` no longer implies label-as-value. Values are explicit, and
  `Option.label(text)` is the shortcut.
- `Theme()` and `DEFAULT_THEME` restore the Ink & Signal dark defaults.
  `Theme.terminal()` remains an explicit quiet, transparent alternative.
- `headless_tui` and `Harness` are replaced by `headless_app` and `HeadlessApp`.
- The demo is no longer shipped in the core wheel or exposed as
  `python -m motui`; it is the separate `motui-demo` distribution.

### Added

- `motui.state`: `State`, `Computed`, `Store`, `Subscription`, and `batch`.
- `motui.scene`: retained `LayoutBox`/`LayoutTree`, hit testing, dirty flags,
  and the narrow `PaintTarget` protocol.
- A complete core component matrix: text, rich text, input, text area,
  actions, layout, containers, data views, forms, feedback, and overlays.
- Thin presets for choice controls, navigation, menus, command palette, find,
  toasts, tooltips, shortcut hints, and links.
- Optional `motui.content`: `Code`, `Diff`, `Markdown`, `DrawingCanvas`,
  `PixelCanvas`, and `Sparkline`.
- Shared `Metrics`, `ScrollModel`, `TableModel`, `TreeModel`, and `FormModel`.
- Stable row and tree ids for selection, marks, expansion, and sorting.
- `Application.run_async()`/`run()`, explicit timers, raw input, key decoding,
  ANSI rendering, clipboard helpers, and terminal restoration.
- Public testing helpers: `headless_app`, `HeadlessApp`, `ScriptedEvents`,
  `snapshot`, and `Emulator`.
- Six-scene external Signal Lab demo and wheel-install smoke test.

### Changed

- The root facade is curated to 31 everyday names; complete APIs live in their
  owning namespaces.
- `Theme()` and `DEFAULT_THEME` use Ink & Signal. `Theme.terminal()` is
  transparent and quiet; `Theme.dark()`, `Theme.light()`, `Theme.flat()`,
  `Theme.signal()`, and `Theme.auto(env)` remain explicit choices.
- `Table` keeps a complete four-sided outer border by default.
- Rendering uses parallel primitive arrays, cached width measurement, styled
  run materialization, row diffing, and visible-row virtualization.
- API, semantic, growth, benchmark, and packaging gates now target only the
  3.0 tree.

### Performance

The 3.0 benchmark budgets are met locally:

| Workload | Result |
|---|---|
| Scene 100×30 | ~1.7 ms p50, ~1.9 ms p95 |
| Dashboard 200×60 | ~2.2 ms p50, ~2.3 ms p95 |
| 10k-row table scroll | ~0.45 ms/notch |
| Overlay 100×30 | ~0.42 ms p50, ~0.47 ms p95 |
| Unchanged frame | zero terminal bytes |

`tools/framebench.py` remains the timing and render-hash source of truth.

### Documentation

- Rewrote `README`, `ARCHITECTURE`, `COMPONENTS`, `MIGRATION`,
  `CONTRIBUTING`, and the ADR index for the 3.0 model.
- Added ADR-031 through ADR-036 for retained layout, explicit state,
  capability protocols, typed callbacks, component tiers, and the external
  demo.
