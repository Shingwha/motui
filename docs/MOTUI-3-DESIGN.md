# MotUI 3 Design

- **Status**: Implemented in 3.0.0
- **Target**: `motui` 3.0.0
- **Date**: 2026-12-11
- **Compatibility**: No 2.x compatibility, aliases, deprecation shims, or forwarding modules.
- **Scope**: Core library, public API, component model, rendering/layout pipeline, interaction model, optional content, demo packaging, tests, and documentation.

## 1. Context

MotUI 2.x established a useful foundation: a terminal UI toolkit with a strong test suite, semantic golden frames, a wide widget library, and explicit dependency rules. The 2.x architecture is not discarded because it is untested; it is replaced because several of its core abstractions mix responsibilities that must evolve independently.

The main structural problems are:

1. The `kernel` is described as pure values but also contains mutable documents, panes, frames, viewports, callbacks, layout, and composition behavior.
2. Hit testing depends on geometry saved during the last render through `Container.child_at`, so rendering has hidden side effects and layout/hit state can drift.
3. `App` and the event router are coupled through private fields. Adding a palette, modal, find bar, toast, or drag state requires both sides to change.
4. `Widget.__setattr__` provides implicit invalidation. It is convenient but surprising, allocates during ordinary assignment, and cannot detect in-place mutation.
5. The widget hierarchy uses deep inheritance for cursor, selection, form, and action behavior. Related widgets duplicate state machines instead of sharing narrow models.
6. API vocabulary has drifted: `refresh`/`invalidate`, `paint`/`paint_now`, `Section`/`block`, `Runtime`/`driver`/`tui`, and overloaded `value` and `take` semantics.
7. The demo is shipped inside the core wheel and accounts for a meaningful share of the source tree, increasing the core package's conceptual and maintenance surface.

MotUI 3 treats these as model-level problems rather than naming problems.

## 2. Goals

MotUI 3 aims to be:

1. **Usable**: a small application should be obvious to write without reading the architecture document.
2. **Composable**: complex controls are assembled from small, typed models and layout primitives.
3. **Predictable**: rendering, layout, invalidation, focus, and event routing have explicit rules.
4. **Decoupled**: layers depend on narrow protocols, not concrete application internals.
5. **Fast**: idle frames are O(1), local changes dirty subtrees, and large data views virtualize visible rows.
6. **Testable**: layout, hit testing, rendering, and interaction can be tested without a real terminal.
7. **Consistent**: one vocabulary for state, verbs, callbacks, errors, constructors, and public namespaces.
8. **Extensible**: hosts can add components, layout policies, commands, overlays, and terminal screens without editing the router.

## 3. Non-goals

MotUI 3 deliberately does not attempt to become:

- a web framework or a retained UI system for browsers;
- a complete application framework with routing, dependency injection, persistence, or data fetching;
- an image or graphics-protocol stack; terminal media remains an optional future seam;
- a compatibility layer for MotUI 2.x;
- a message-bus-centered architecture;
- a measure/render-free system; MotUI 3 adopts explicit measurement and arrangement because correct hit testing and incremental layout require a retained layout tree;
- a grid-heavy design by default; `Grid` ships as a layout primitive, but document-oriented vertical flow remains the primary composition model.

## 4. Locked decisions

The following decisions were accepted before detailed design:

1. The package remains `motui`; the next major version is 3.0.0.
2. There are no backward-compatibility aliases or deprecated spellings.
3. The core is split into explicit modules for values, state, scene/layout, rendering, widgets, interaction, runtime, and testing.
4. Rendering uses a retained layout tree with explicit `measure`, `arrange`, and `paint` phases.
5. State uses explicit observable values instead of `__setattr__`-driven invalidation.
6. Component behavior is composed through capability protocols and shared models instead of deep inheritance.
7. One-shot `take()` results are replaced by typed callbacks and component events.
8. The demo moves to a separate `motui-demo` distribution and becomes an external consumer of the public API.
9. Public naming is normalized once, with no legacy synonyms.
10. Performance budgets are part of the contract and are enforced by benchmarks in CI.

## 5. Design principles

### 5.1 Pure core, explicit state

`motui.core` contains immutable values and pure functions only. Mutable state lives in `motui.state`, retained geometry lives in `motui.scene`, and terminal/session state lives in `motui.runtime`.

### 5.2 No hidden render side effects

Rendering and arrangement must not mutate component state, focus, selection, or hit maps. A layout tree is produced as a value and retained by the scene. Hit testing reads that tree.

### 5.3 Dirty subtrees, not whole trees

A state change marks its owning node and ancestors dirty. Measurement, arrangement, and painting revisit only dirty subtrees or dependent nodes.

### 5.4 Composition over inheritance

Capabilities such as `Focusable`, `Scrollable`, `Selectable`, `Editable`, and `Activatable` are protocols. Shared behavior lives in models and controllers, not in a deep widget base-class hierarchy.

### 5.5 Narrow seams

The router depends on interaction interfaces, not `Application` private fields. Controllers receive only the session or scene services they use. Widgets never import runtime or terminal modules.

### 5.6 One vocabulary

Each concept has one public name. Synonyms, overloaded verbs, and context-dependent meanings are removed.

### 5.7 Deterministic time and input

Time enters through the session clock. Input enters as decoded events. Tests can advance virtual time and replay scripted events without sleeping.

### 5.8 Performance is designed, not patched

Allocation-heavy magic, full-tree scans, and per-frame re-measurement are avoided by construction. Benchmarks assert complexity-sensitive workloads, not only wall-clock averages.

## 6. Target module architecture

```text
motui
├── core          immutable values and pure functions
├── state         observable state, stores, computed values
├── scene         nodes, layout trees, hit trees
├── render        surfaces, canvas, painter, row diff
├── components    core components and thin presets
├── content       optional parsers and drawing surfaces
├── interaction   events, key contexts, focus, selection, commands, overlays
├── runtime       application, session, terminal, scheduler, event pump
├── testing       headless harness, emulator, snapshots
└── py.typed
```

### 6.1 Dependency rules

```text
core  <-  state  <-  scene  <-  render  <-  components
core  <-  interaction       interaction <-  components
scene <-  interaction
core  <-  runtime
render <- runtime
components <- runtime
interaction <- runtime
testing -> runtime, scene, render, interaction
content -> core, state, scene, render, components
```

Enforced rules:

1. `core` imports no I/O, terminal, state, scene, render, components, content, interaction, or runtime modules.
2. `state` imports only `core`.
3. `scene` imports `core` and `state`; it knows nothing about terminals or applications.
4. `render` imports `core` and `scene`; it knows nothing about components or applications.
5. `components` imports `core`, `state`, `scene`, `render`, and `interaction`; it never imports `runtime`, `content`, or terminal implementations.
6. `interaction` imports `core`, `state`, and `scene`; concrete components are not required.
7. `runtime` composes the layers above and owns all terminal/session side effects.
8. `testing` may compose all layers but production modules never import `testing`.
9. `content` is optional and may import `core`, `state`, `scene`, `render`, and `components`; it never imports `interaction`, `runtime`, or `testing`.

### 6.2 Public namespaces

The root package is intentionally small:

```python
from motui import Application, Command, Component, Constraints, Theme
```

Complete surfaces live one level deeper:

| Namespace | Responsibility |
|---|---|
| `motui.core` | geometry, text, style, color, events, constraints, measurement |
| `motui.state` | `State`, `Store`, `Computed` |
| `motui.scene` | `Node`, `LayoutBox`, `LayoutTree`, `Scene`, `Hit`, `PaintTarget` |
| `motui.render` | `Surface`, `Canvas`, `Painter` |
| `motui.components` | public core component library and thin presets |
| `motui.content` | optional `Code`, `Diff`, `Markdown`, `DrawingCanvas`, `PixelCanvas`, `Sparkline` |
| `motui.interaction` | commands, key contexts, focus, selection, overlays |
| `motui.runtime` | `Application`, `Session`, `TerminalOptions`, `Screen` |
| `motui.testing` | `headless_app`, `Emulator`, `snapshot` |

No namespace re-exports a name owned by another namespace. The root is a curated facade, not an alias layer.

## 7. Core value model

`motui.core` is immutable, keyword-only where practical, and fully defaulted for additive growth.

### 7.1 Values

| Area | Types |
|---|---|
| Geometry | `Pos`, `Size`, `Rect`, `Insets`, `Axis` |
| Text | `Span`, `WrapMode`, width and grapheme utilities |
| Style | `Color`, `ColorMode`, `Style`, `Theme`, `StyleRole`, `Glyphs` |
| Rows | `Cell`, `Segment`, `Line` |
| Layout | `Constraints`, `Measurement`, `LayoutPolicy` |
| Events | `Event`, `KeyEvent`, `MouseEvent`, `PasteEvent`, `ResizeEvent`, `FocusEvent` |
| Results | `ComponentEvent` and typed event payloads |

### 7.2 Immutability rules

- All core values are frozen dataclasses or immutable sequence wrappers.
- Builders enforce invariants; direct construction is supported but does not weaken reader assumptions.
- `Surface.of` clips and pads; `Surface.clipped` clips and preserves short rows.
- `Line` and `Surface` are hashable when their contents are hashable.
- Control characters are removed at the content boundary. Tabs normalize to one space.
- Display width always comes from the shared grapheme/width engine, never `len()` alone.

### 7.3 Style model

- `Style` is a frozen value for foreground, background, attributes, link, and action metadata.
- `Theme` contains named role groups and is resolved at paint time.
- Components accept `theme=` and an optional `styles=` override; no per-token style parameters.
- `Glyphs` remains a separate structural vocabulary so theme changes never alter geometry.
- `Theme.version` changes only when a role value changes, allowing paint-cache reuse.
- The default theme is terminal-native and visually quiet; the Ink & Signal look is retained as the optional `Theme.signal()` showcase theme.
- Shipped theme variants are `Theme.terminal()`, `Theme.dark()`, `Theme.light()`, `Theme.flat()`, and `Theme.signal()`.
- Shipped glyph packs are `Glyphs.unicode()`, `Glyphs.ascii()`, and `Glyphs.minimal()`. Every pack is width-audited and uses one consistent visual vocabulary.

## 8. State and invalidation

### 8.1 Observable state

```python
class State(Generic[T]):
    def get(self) -> T: ...
    def set(self, value: T) -> bool: ...
    def update(self, fn: Callable[[T], T]) -> bool: ...
    def subscribe(self, fn: Callable[[T], None]) -> Subscription: ...
    @property
    def version(self) -> int: ...
```

Rules:

- `set` and `update` compare by equality first; unchanged values do not notify.
- Every effective change increments `version` once.
- `Computed[T]` derives from other states and caches until a dependency changes.
- `Store` groups related states and computed values for forms, tables, and application state.
- `batch()` coalesces multiple changes into one notification pass.
- Subscriptions are explicit and disposable; scene nodes unsubscribe when unmounted.

### 8.2 Controlled and uncontrolled components

Every stateful component follows one rule:

```python
Input(state: State[str] | None = None, *, on_change: Callable[[str], None] | None = None)
```

- `state=None` creates component-owned local state.
- A supplied state makes the component controlled.
- Callbacks notify the host; they do not secretly mutate host state.
- Reading state is always safe. Writing host state is the host's decision.

This replaces implicit attribute mutation and makes data flow visible.

### 8.3 Dirty tracking

A node has independent dirty flags:

```text
NEEDS_MEASURE   size or content measurement may change
NEEDS_ARRANGE  position, children, or clipping may change
NEEDS_PAINT    pixels or styles may change
```

- Text, items, value, open/closed state, and theme usually dirty measure and paint.
- Focus, hover, selection, and style-only changes dirty paint.
- Structural changes dirty measure and arrange.
- Nodes expose `mark_dirty(...)` for non-state mutations such as canvas drawing.
- A state listener marks the owning node and ancestors dirty, then requests a frame.

There is no `__setattr__` interception and no manual `touch()` requirement for ordinary state changes.

## 9. Scene, measurement, and layout

### 9.1 Component protocol

```python
class Component(Protocol):
    def measure(self, constraints: Constraints) -> Measurement: ...
    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox: ...
    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None: ...
    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None: ...
```

`PaintTarget` is a narrow scene protocol for clipped drawing. `motui.render.Canvas` implements it, so `scene` does not import `render`.

- `measure` is pure with respect to time, I/O, focus, and scene state.
- `arrange` places the node and its children and returns an immutable `LayoutBox`.
- `paint` writes into a clipped canvas and does not mutate the node.
- `hit_test` reads the retained `LayoutBox`; it never depends on the last paint call.

A small concrete `Node` base provides identity, local state, dirty flags, and child bookkeeping, but no interaction behavior.

### 9.2 Constraints and measurement

```python
@dataclass(frozen=True, slots=True)
class Constraints:
    min_width: int = 0
    max_width: int = 0
    min_height: int = 0
    max_height: int | None = None
```

`Measurement` returns the chosen width and height within those constraints. Layout primitives define how children consume or reject extra space:

| Policy | Behavior |
|---|---|
| `Flow` | vertical document flow with natural heights |
| `Row` | horizontal layout with weights and gaps |
| `Column` | vertical layout with weights and gaps |
| `Stack` | overlapping children, bottom to top |
| `Grid` | rows and columns with tracks and gaps |
| `Align` | anchor one child inside the granted rect |
| `Padding` | inset the content rect |
| `ScrollView` | clip and translate a larger child |

### 9.3 Retained layout tree

```python
@dataclass(frozen=True, slots=True)
class LayoutBox:
    node: Node
    rect: Rect
    content_rect: Rect
    clip_rect: Rect
    children: tuple[LayoutBox, ...]
    version: int
```

`Scene` owns the current `LayoutTree`:

- root box;
- node-id to box index;
- layout generation;
- visible ranges for scrollable and virtualized nodes.

Hit testing walks this tree and asks nodes only about their own content. Containers no longer implement `child_at` from saved render state.

### 9.4 Incremental layout

A frame performs only the work required by dirty flags:

1. Measure dirty nodes whose constraints or measurement dependencies changed.
2. Re-arrange a node when its own size, position, children, or clipping changed.
3. Re-arrange siblings only when a layout policy redistributed space.
4. Paint boxes whose content, style, or clipping changed.

Measurement cache key:

```text
(node.version, constraints, theme.version)
```

Arrangement cache key:

```text
(node.version, granted_rect, child_layout_versions)
```

### 9.5 Scrolling and virtualization

- `ScrollView` owns a viewport rect, clip rect, and immutable `Scroll` value.
- The child may be measured larger than the viewport.
- Only visible child boxes are arranged for virtualized lists and tables.
- `VisibleRange` is derived from the retained tree and used by scrollbars, find, selection, and tests.
- Document flow remains vertical; horizontal scrolling is an explicit `ScrollView(axis=...)` choice.

## 10. Rendering pipeline

### 10.1 Surface and Canvas

`Surface` remains the immutable row value exchanged by components and tests. `Canvas` is the mutable paint target used inside one frame:

```python
class Canvas(PaintTarget):
    def write(self, pos: Pos, text: str, style: Style = Style()) -> None: ...
    def fill(self, rect: Rect, style: Style) -> None: ...
    def clip(self, rect: Rect) -> Canvas: ...
    def surface(self) -> Surface: ...
```

- A canvas owns one cell buffer for the frame.
- Clipping is geometric and cannot be bypassed by wide glyphs.
- Components paint through a canvas; they do not emit terminal bytes.
- `Surface` is materialized only at component/cache boundaries needed by tests or composition.

### 10.2 Frame composition

The old `Frame.compose` responsibility is split:

1. `Scene.layout()` produces the retained layout tree.
2. `OverlayStack` produces overlay layout boxes above the scene root.
3. `Renderer` walks visible boxes in paint order into a `Canvas`.
4. `Painter` diffs the resulting rows against the previous frame and writes changed rows.

`RenderedFrame` contains:

- rows;
- cursor anchor;
- frame version;
- layout generation;
- optional hit-tree revision.

### 10.3 Painter rules

- One frame is at most one write and one flush.
- A synchronized-update pair wraps the write when the terminal supports it.
- Unchanged frames write zero bytes.
- Size changes trigger a full repaint.
- Rows are hard-clipped before byte rendering to prevent terminal wrap corruption.
- Non-live screens retain logical rows and stay silent.
- The cursor anchor is emitted only when it moves or when rows are repainted.

### 10.4 Paint caching

A box may cache its local `Surface` when:

- its node version is unchanged;
- its granted rect is unchanged;
- its theme version is unchanged;
- its children have not changed.

Cached surfaces are composited through the canvas clip. This keeps local widgets cheap while preserving whole-frame overlays and selection highlights.

## 11. Interaction model

### 11.1 Events and key contexts

Events remain immutable values:

```text
KeyEvent
MouseEvent
PasteEvent
ResizeEvent
FocusEvent
```

Key bindings use one `KeyChord` parser and one `KeyContext` model:

```python
class KeyContext:
    def bind(self, chord: str, command: str | Callable[[], None]) -> None: ...
    def resolve(self, event: KeyEvent) -> Binding | None: ...
```

Contexts form a stack. The topmost active context wins; unhandled chords fall through to lower contexts and finally to the focused component.

### 11.2 Commands

```python
@dataclass(frozen=True, slots=True)
class Command:
    id: str
    title: str
    handler: Callable[[], None]
    group: str = ""
    keybindings: tuple[str, ...] = ()
    enabled: Callable[[], bool] = lambda: True
```

- A `CommandRegistry` owns commands and binds them to contexts.
- The command palette, menus, shortcut bars, and key handling all read the same registry.
- There is no second key-binding mechanism.

### 11.3 Focus

`FocusManager` manages a stack of `FocusScope` objects:

- a scope owns an ordered focus ring;
- entering a modal or popup pushes a scope;
- closing it restores the previous scope and focus;
- focus is derived from the mounted scene tree plus explicit scope roots;
- `Tab` and `Shift+Tab` cycle the active scope;
- mouse focus uses the retained hit tree.

Components implement `Focusable`; they do not inherit focus behavior.

### 11.4 Overlays

Every modal-layer feature implements one protocol:

```python
class Overlay(Protocol):
    @property
    def is_open(self) -> bool: ...
    def open(self) -> None: ...
    def close(self) -> None: ...
    def handle_event(self, event: Event) -> bool: ...
    def paint(self, canvas: PaintTarget, scene: Scene) -> None: ...
```

`Dialog`, `CommandPalette`, `FindBar`, `ContextMenu`, `Tooltip`, and `ToastStack` are overlays or overlay-backed components. The router knows only `OverlayStack`, not their concrete private fields.

### 11.5 Selection and dragging

- Selection is a value over scene addresses: `(node_id, row, column)`.
- Selection geometry is derived from the retained layout tree.
- Drag state lives in a `DragController`, not on `Application`.
- Scrollbars, sliders, text selection, and custom widgets receive normalized drag events.
- A release always terminates the drag and cannot fall through into a click.

### 11.6 Event routing

Routing is event-type specific and first-claim-wins:

```text
ResizeEvent
  -> broadcast to scene nodes
  -> session resize policy

KeyEvent
  -> overlay stack
  -> active key contexts / commands
  -> focused component
  -> scroll defaults
  -> host hook

MouseEvent
  -> overlay stack
  -> drag controller
  -> hit tree / pointer
  -> focus and activation
  -> host hook

PasteEvent
  -> overlay stack
  -> focused editable component
  -> host hook
```

The router receives narrow services:

```python
EventRouter(
    overlays=OverlayStack,
    keys=KeyContextStack,
    focus=FocusManager,
    pointer=Pointer,
    drag=DragController,
    scene=Scene,
)
```

It never reads `Application._palette`, `_modals`, `_find`, `_toasts`, or drag fields.

## 12. Widget system

### 12.1 Node and capabilities

`Node` is a concrete convenience base with:

- stable `id`;
- optional local `Store`;
- children and parent identity;
- dirty flags and version;
- subscription lifecycle.

It does not implement focus, cursor, selection, activation, or result behavior.

Capabilities are runtime-checkable protocols:

```python
class Focusable(Protocol):
    focusable: bool
    def on_focus(self, gained: bool) -> None: ...

class Scrollable(Protocol):
    def scroll_by_rows(self, delta: int) -> bool: ...
    def scroll_to_row(self, offset: int) -> bool: ...

class Selectable(Protocol):
    def select(self, index: int) -> bool: ...
    def move(self, delta: int) -> bool: ...

class Editable(Protocol):
    text: State[str]
    def insert(self, text: str) -> None: ...
    def delete_backward(self) -> None: ...

class Activatable(Protocol):
    def activate(self) -> None: ...
```

A component may implement any combination. The router discovers capabilities from the hit/focus tree, not from inheritance.

### 12.2 Shared models

Complex widgets share typed models:

| Model | Owns |
|---|---|
| `TextModel` | text, cursor, selection, edit operations |
| `ListModel[T]` | items, filtered view, selected index, activation |
| `SelectionModel[T]` | single/multiple/toggle selection and marked values |
| `TableModel[T]` | rows, columns, sorting, selection, visible range |
| `TreeModel[T]` | nodes, expanded ids, selected node, visible flattening |
| `FormModel` | fields, values, validation, submission |
| `ScrollModel` | offset, extent, viewport, sticky behavior |

Widgets receive or create a model. This makes controlled usage, testing, and alternative rendering straightforward.

### 12.3 Composition rules

- `Select` is a list model plus a popup overlay and option renderer.
- `MultiSelect` is a selection model with `SelectionMode.MULTIPLE`.
- `ComboBox` is an editable filter plus a selectable popup.
- `Autocomplete` is a combo box with an async or sync suggestion provider.
- `Form` is field layout plus validation and submission; it is not a cursor widget.
- `Dialog` is an overlay, focus scope, and layout; buttons are ordinary children.
- `Table` and `Tree` are virtualized data views, not bespoke rendering state machines.

### 12.4 Component tiers and matrix

The library is divided into core components, thin presets, and optional content components. A preset may compose core components and shared models, but it may not introduce a second selection, cursor, focus, scroll, editing, or result mechanism.

#### Core components

| Family | Core components |
|---|---|
| Text | `Text`, `RichText` |
| Layout | `Flow`, `Row`, `Column`, `Grid`, `Stack`, `Align`, `Padding`, `Spacer`, `ScrollView`, `Split` |
| Containers | `Panel`, `Collapsible` |
| Actions | `Button`, `Toggle`, `Checkbox`, `Radio`, `Slider` |
| Input | `Input`, `TextArea`, `Select`, `MultiSelect` |
| Data | `List`, `Table`, `Tree`, `ProgressBar`, `Spinner` |
| Forms | `Form`, `Field`, `ValidationMessage` |
| Feedback | `StatusLine`, `Notice` |
| Overlays | `Dialog` |

#### Preset components

| Preset | Composition |
|---|---|
| `RadioGroup` | `Select` with a radio option renderer |
| `CheckboxGroup` | `MultiSelect` with a checkbox option renderer |
| `ComboBox` | `Input` + `Select` + popup overlay |
| `Autocomplete` | `ComboBox` + suggestion provider |
| `Tabs` | selection model + horizontal strip renderer |
| `NavList` | grouped `List` preset |
| `MenuBar` | `CommandRegistry` + menu renderer |
| `ContextMenu` | `Select` + anchored overlay |
| `CommandPalette` | command registry + filtered list + overlay |
| `FindBar` | query input + find controller + overlay |
| `ToastStack` | overlay stack + timed notifications |
| `Tooltip` | overlay + hover controller |
| `ShortcutBar` | command registry + key/label renderer |
| `Link` | action-bearing text span or ghost button preset |

#### Optional content components

| Component | Responsibility |
|---|---|
| `Code` | plain or syntax-highlighted code block |
| `Diff` | model-backed diff view |
| `Markdown` | Markdown parsing and rendering |
| `DrawingCanvas` | explicit-size cell drawing surface |
| `PixelCanvas` | optional sub-cell raster surface |
| `Sparkline` | compact data plot |

Core components must be excellent on their own. Presets must remain thin. Optional content components live outside the core widget facade and may depend on dedicated parsers or media engines.

### 12.5 Default style policy

The default style is terminal-native, quiet, and predictable. The Signal Lab aesthetic is a showcase theme, not the library's baseline.

| Area | Default policy |
|---|---|
| Theme | `Theme.terminal()` with transparent surfaces and terminal-native foreground/background |
| Accent | One restrained accent; no mandatory truecolor background |
| Focus | One clear cue, normally underline or accent; never bold + underline + reverse together |
| Hover | Subtle underline or optional background; geometry never changes |
| Active | Reverse or equivalent attribute-only feedback |
| Disabled | Dim; no layout shift |
| Borders | Quiet by default, except `Table` |
| Table | **Complete four-sided outer border by default**, with light internal rules that can be disabled |
| Buttons | Neutral buttons have no mandatory filled floor; primary/danger remain explicit roles |
| Inputs | Transparent floor with a visible focus/caret state |
| Overlays | Optional scrim and raised surface; no forced opaque full-screen background |
| Glyphs | Consistent width-audited Unicode pack; ASCII and minimal packs are first-class alternatives |

Additional rules:

- `Theme.signal()` preserves the Ink & Signal look for demos and users who want it.
- `Theme.dark()` and `Theme.light()` are explicit background themes.
- `Theme.flat()` removes all surface fills and relies on attributes.
- `Application(theme=None)` uses the terminal-native default; automatic dark/light selection is explicit through `Theme.auto()`.
- Components never hard-code colors, border characters, or glyph seats.
- Spacing, density, default row counts, and column limits live in a small `Metrics` value rather than magic numbers scattered across widgets.

### 12.6 Component consolidation decisions

- `RadioGroup` and `CheckboxGroup` are presets, not independent cursor implementations.
- `Tabs`, `NavList`, and `MenuBar` use selection or command models; they do not return bare labels through `take()`.
- `Link` carries an action or target; it is not a one-shot boolean result.
- `Form` is field layout plus `FormModel`, validation, and submission. It is not a `CursorWidget` and does not manually mirror focus onto children.
- `Dialog` is an overlay, focus scope, and ordinary layout. `confirm_dialog` and `prompt_dialog` are thin helpers.
- `Table` is split into `TableModel`, `ColumnSpec`, and virtualized `TableView`. Sorting uses typed `sort_key` callbacks or column types, never rendered text.
- `Tree` separates node data from expansion and selection state in `TreeModel`.
- `ScrollPanel` is renamed `ScrollView`; all scrolling goes through one `ScrollModel`.
- `DrawingCanvas` and `PixelCanvas` are optional drawing surfaces, not core layout widgets.
- `Markdown` and `Diff` are optional content components with their own models and parsers.

### 12.7 State, focus, and value semantics

- Every component starts unfocused. Constructors never accept or assign `focused=True`.
- `Option(label, value)` requires an explicit value, and `None` is a valid value.
- `Option.label(label)` is the explicit shortcut for using the label as the value.
- Rows, tree nodes, tabs, and menu items have stable ids; selection and marks reference ids rather than fragile positions.
- Components never infer form values by probing attribute names such as `value`, `text`, `checked`, or `selected`.
- Callbacks are typed and component-specific. There is no generic `take()` result slot.
- Disabled rows and disabled controls are model state, not separate widget subclasses.

## 13. API conventions

### 13.1 Naming

| Concept | Rule |
|---|---|
| Types | `PascalCase` |
| Functions and verbs | `snake_case` |
| Boolean properties | `is_*` or a domain adjective: `focused`, `checked`, `is_open` |
| Callbacks | `on_change`, `on_submit`, `on_activate`, `on_close` |
| Internal dispatch | `handle_event` or `dispatch`, never both for the same concept |
| Render request | `request_render()` |
| Immediate render | `render_now()` |
| Scroll verbs | `scroll_to_row`, `scroll_by_rows`, `scroll_to_column`, `scroll_by_columns` |
| Document unit | `Node`; the word `block` is removed |
| Session | `Session`; the word `driver` is removed |
| High-level entry | `Application`; `App` is removed |

Removed synonyms include `refresh`, `invalidate`, `paint_now`, `take`, `Section`, `Workspace`, and `Runtime` as public names.

### 13.2 Constructors

- The primary content is the single positional argument.
- All options are keyword-only.
- The common tail is `id`, `state`, `theme`, `styles`, `keymap`, then callbacks.
- Explicit exceptions are data pairs such as `Field(name, component)`, `Option(label, value)`, and `ColumnSpec(title, width)`.
- `Option(label, value)` requires an explicit value; `None` is valid. `Option.label(label)` is the explicit label-as-value shortcut.
- No constructor accepts per-token style arguments.
- No constructor accepts legacy direction strings; enums are required.
- No constructor accepts `focused=True`; focus is runtime state owned by `FocusManager`.

### 13.3 State and verbs

| Concept | Property | Verb |
|---|---|---|
| Text | `text` | `insert`, `delete`, `clear` |
| Selection | `selected`, `marked` | `select`, `move`, `toggle_marked` |
| Boolean | `checked` | `toggle` |
| Expansion | `is_open` | `open`, `close`, `toggle` |
| Activation | none | `activate` |
| Submission | none | `submit` |
| Scroll | `scroll` | `scroll_to_*`, `scroll_by_*` |

State remains readable after callbacks. There is no one-shot result slot to drain.

### 13.4 Callbacks and events

- Callbacks are the default integration mechanism.
- Callbacks receive typed payloads, not generic `object` values.
- Components may emit `ComponentEvent` values for hosts that prefer an event stream.
- Callback exceptions propagate; the runtime tears down cleanly and restores the terminal.
- Callbacks are never invoked during measure, arrange, or paint.
- Components and forms never infer values by probing attribute names; value access is explicit through state or a typed accessor.

### 13.5 Errors

| Situation | Error |
|---|---|
| Invalid argument value or enum | `ValueError` |
| Missing node, command, or state id | `KeyError` |
| Wrong container/lifecycle operation | `RuntimeError` |
| Duplicate node id | `ValueError` |
| Invalid terminal configuration | `ValueError` |
| Disabled or unreachable interaction | no-op / `False`, never an exception |

### 13.6 Public surface

- Root facade: approximately 20–30 essential names.
- Complete APIs live in their owning namespaces.
- `__all__` is explicit and snapshot-tested.
- No alias modules, deprecated names, or forwarding packages exist.

## 14. Representative API

### 14.1 Minimal application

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

### 14.2 Controlled form

```python
from motui import Button, Field, Form, Input
from motui.state import State

email = State("")
password = State("")


def submit(values: dict[str, object]) -> None:
    print(values)


form = Form(
    [
        Field("email", Input(state=email)),
        Field("password", Input(state=password, secret=True)),
        Button("Sign in", on_activate=lambda: form.submit()),
    ],
    on_submit=submit,
)
```

### 14.3 List and select

```python
from motui import List, Select
from motui.state import State

items = State(["alpha", "beta", "gamma"])
selected = State("beta")

List(items, on_activate=lambda item: print(item))
Select(["low", "medium", "high"], state=selected)
```

`MultiSelect` uses the same list model with `SelectionMode.MULTIPLE`; it does not implement a second cursor or result system.

### 14.4 Split dashboard

```python
from motui import Application, Column, Panel, Split, StatusLine, Table
from motui.core import Axis

rows = [("probe-1", "locked"), ("probe-2", "idle")]

app = Application(
    Column(
        [
            Split(
                Axis.X,
                [
                    Panel(StatusLine(left="signal"), title="Relay"),
                    Panel(Table(rows), title="Telemetry"),
                ],
                weights=(1, 2),
            ),
            StatusLine(left="ready", right="MotUI 3"),
        ]
    )
)
```

### 14.5 Custom component

```python
from motui.core import Constraints, Measurement, Pos, Rect, Style
from motui.render import Canvas
from motui.scene import Component, LayoutBox


class Badge:
    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(12, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(
            node=self,
            rect=rect,
            content_rect=rect,
            clip_rect=rect,
            children=(),
            version=0,
        )

    def paint(self, box: LayoutBox, canvas: Canvas) -> None:
        canvas.fill(box.rect, Style(fg="black", bg="cyan"))
        canvas.write(box.rect.origin, " READY ")

    def hit_test(self, box: LayoutBox, pos: Pos):
        return None
```

A custom component needs no base class and imports no runtime or terminal module.

## 15. Performance model

### 15.1 Budgets

| Workload | Target |
|---|---|
| Idle frame | O(1), no layout or paint |
| One text keystroke | under 0.5 ms at 100×30 |
| Local widget state change | under 1 ms at 100×30 |
| One scroll notch, 10k rows | under 1 ms, virtualized |
| Splash scene, 100×30 | p95 under 4 ms |
| Dashboard, 200×60 | p95 under 8 ms |
| Full overlay composition | under 2 ms at 100×30 |
| Unchanged frame | zero terminal bytes |

These are design budgets, not promises about every terminal. CI records p50/p95 and fails on regressions beyond a defined tolerance.

### 15.2 Complexity rules

| Operation | Required complexity |
|---|---|
| Idle pump wakeup | O(1) |
| Dirty local component | O(dirty subtree) |
| Stable document layout | O(1) cache hit |
| Scroll visible window | O(visible rows) |
| Virtualized list/table | O(visible rows + log n) |
| Full repaint after resize | O(width × height) |
| Hit test | O(depth), not O(node count) |
| Focus cycle | O(focus targets in active scope) |

### 15.3 Allocation rules

- No `__setattr__` hooks on hot state paths.
- No per-frame full-tree walks to discover dirty nodes.
- No row materialization for off-screen virtualized content.
- Reuse frame canvases and painter buffers.
- Cache `Line`, `Surface`, measurement, and layout values by version.
- Avoid closures and temporary tuples in steady-state paint paths unless benchmarks show them negligible.

### 15.4 Cache invalidation

```text
state.version -> node.version
node.version -> measure cache
node.version + constraints -> layout cache
layout version + theme.version -> paint cache
layout generation -> hit tree
```

A style-only change invalidates paint, not measurement. A structural change invalidates measurement and arrangement. A terminal resize invalidates arrangement and paint but preserves document-space selection and scroll values where possible.

### 15.5 Memory rules

- Retained layout trees store boxes, not duplicate text buffers.
- Virtualized nodes keep visible boxes plus a lightweight visible-range index.
- Unmounted nodes release subscriptions and cached surfaces.
- Theme and style values are shared and interned only when measurement proves it valuable.

## 16. Testing strategy

### 16.1 Baseline before rewrite

Before deleting 2.x code:

- record the current semantic frames;
- record key interaction scenarios;
- keep the current render hash as a comparison point, not as a permanent API contract;
- document intentional visual changes in the 3.0 release notes.

### 16.2 Test layers

| Layer | Coverage |
|---|---|
| Core property tests | geometry, width, wrapping, clipping, immutability |
| State tests | equality, batching, computed invalidation, subscription disposal |
| Layout tests | constraints, arrangement, clipping, scrolling, virtualization |
| Render tests | surface invariants, overlay order, row diff, zero-byte idle frames |
| Interaction tests | key contexts, focus scopes, overlays, selection, drag, commands |
| Widget contract tests | shared capability and model behavior |
| Semantic goldens | user-visible scenes and representative widgets |
| API tests | exports, signatures, naming, no aliases |
| Architecture tests | import direction and forbidden dependencies |
| Performance tests | complexity-sensitive workloads and p95 budgets |
| Demo consumer tests | public API is sufficient without private imports |

### 16.3 Test rules

- Tests assert public contracts, not private fields.
- Layout tests may inspect `LayoutBox` because it is a public scene value.
- Interactive paths use scripted events through the real router.
- Timings live in benchmarks, not unit tests.
- Golden frames are generated, never hand-edited.
- The external demo must import only public namespaces.

## 17. Implementation plan

No backward compatibility is provided. A temporary parallel implementation may exist during development, but it must be deleted before 3.0 is released.

### Phase 0: Baseline and decisions

- Freeze 2.x behavior with semantic and interaction snapshots.
- Write ADRs for retained layout, explicit state, capability protocols, callback results, and demo extraction.
- Define the 3.0 public naming table and module boundaries.

**Exit criteria**: every later phase has a stable contract and a measurable baseline.

### Phase 1: Core and state

- Implement `motui.core` immutable values, including `Constraints`, `Measurement`, and `LayoutPolicy`.
- Implement `State`, `Computed`, `Store`, batching, and subscriptions.
- Port width, wrapping, style, theme, and event values.
- Define the terminal-native default theme plus dark, light, flat, and Signal variants.
- Add property and state tests.

**Exit criteria**: core has no I/O or mutable scene objects; state tests prove deterministic invalidation.

### Phase 2: Scene and render

- Implement `Node`, `LayoutBox`, `LayoutTree`, `Scene`, and `PaintTarget` on top of core constraints and measurement.
- Implement `Canvas`, `Surface`, `Renderer`, and `Painter`.
- Port basic layout policies and hit testing.
- Add layout, clipping, hit-tree, and row-diff tests.

**Exit criteria**: a custom component can measure, arrange, paint, and receive hits without a widget base class or terminal import.

### Phase 3: Runtime and interaction

- Implement `Application`, `Session`, terminal options, scheduler, and event pump.
- Implement key contexts, command registry, focus scopes, overlay stack, pointer, and drag controller.
- Remove all router access to application private fields.

**Exit criteria**: modal, palette, find, toast, focus, mouse, and keyboard behavior run through narrow public interfaces.

### Phase 4: Base widgets

- Implement text, layout, actions, input, scrolling, and basic data widgets.
- Build all stateful widgets on shared models and the terminal-native default style policy.
- Ensure every component starts unfocused and uses typed callbacks.
- Add widget contract tests and semantic goldens.

**Exit criteria**: a useful application can be built without complex widgets or private APIs.

### Phase 5: Complex widgets

- Implement `Table`, `Tree`, `Form`, `Dialog`, `CommandPalette`, `FindBar`, and virtualized views.
- Split `Table` into model, column specifications, and view; keep its complete four-sided outer border as the default.
- Remove duplicated cursor, selection, and result state machines.
- Add interaction and virtualization tests.

**Exit criteria**: complex widgets are compositions of public models and capabilities.

### Phase 6: External demo

- Move the Signal Lab to `motui-demo`.
- Rewrite it against the 3.0 public API.
- Remove demo code from the core wheel.
- Add an installed-package smoke test.

**Exit criteria**: `pip install motui` contains only the library; `pip install motui-demo` runs the showcase.

### Phase 7: Cleanup and release

- Delete the 2.x source tree, old tests, aliases, and forwarding modules.
- Rewrite `README`, architecture, contract, widget catalogue, and migration notes.
- Update API snapshots, import contracts, goldens, and benchmarks.
- Cut 3.0.0 only after all gates pass on Linux and Windows.

## 18. Risks and tradeoffs

| Risk | Mitigation |
|---|---|
| Two-phase layout is more complex than the current single render call | Keep protocols small, test layout independently, and provide thin convenience containers |
| Explicit state adds ceremony for tiny widgets | Component-owned local state is automatic; hosts opt into `State` only when they need control |
| Retained layout trees consume memory | Store compact boxes and virtualize off-screen children |
| Callbacks can create host/component cycles | Document ownership and provide explicit unmount/disposal behavior |
| A full rewrite can regress subtle terminal behavior | Characterization tests, semantic goldens, scripted interaction tests, and Linux/Windows CI |
| Separate demo packaging adds release coordination | Treat `motui-demo` as a versioned external consumer with its own compatibility policy |
| Optional content may distract from core stability | Keep parsers and drawing surfaces in `motui.content`, outside the core component facade |
| API churn during the rewrite | Freeze contracts per phase and forbid new synonyms once a phase exits |

## 19. Acceptance criteria

MotUI 3 is complete when:

1. All source modules obey the dependency contracts.
2. No 2.x alias, deprecated name, forwarding module, or `take()` result mechanism remains.
3. A minimal application, controlled form, virtualized list, split layout, modal, and command palette can be built using public APIs only.
4. Hit testing works before paint and remains correct after resize, scroll, and overlay changes.
5. Idle frames write zero bytes and perform no layout or paint work.
6. Local state changes dirty only the affected subtree.
7. Large lists and tables arrange and paint only visible rows.
8. The default theme is terminal-native and quiet; `Theme.signal()` is optional.
9. `Table` renders a complete four-sided outer border by default, with light internal rules that can be disabled.
10. Core components, thin presets, and optional content components are clearly separated, with no duplicated selection, cursor, focus, scroll, editing, or result mechanisms.
11. All components start unfocused, and `None` is a valid explicit `Option` value.
12. The full test suite, API snapshot, import contracts, semantic goldens, and performance budgets pass on Linux and Windows.
13. The demo is installable separately and imports no private core modules.
14. Documentation describes only the 3.0 model and contains no legacy vocabulary.

## 20. Summary

MotUI 3 is a model-level rewrite: immutable core values, explicit observable state, retained layout and hit trees, a narrow interaction layer, composable capability-based components, and a runtime that owns terminal side effects. The component library is tiered into core components, thin presets, and optional content components. Its default style is terminal-native and quiet, while the Ink & Signal look remains an optional showcase theme; `Table` keeps a complete four-sided border by default. The 2.x test and golden baseline protects behavior during the rewrite, while the new architecture removes the coupling that made incremental improvement unreliable.
