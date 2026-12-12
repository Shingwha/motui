# Contributing

One page of rules: how code changes, how it lands, and how a release is cut.
The mechanisms are in [`docs/`](docs/); this page is the process.

## Invariants

1. **Dependency direction is one-way.** `core` is a leaf; `state` depends only
   on core; `scene` adds retained layout; `render` adds frame materialization;
   `components` and `content` stay above the runtime boundary; `runtime` owns
   terminal and session side effects.
2. **One name, one home.** The root is a curated facade. Complete APIs live in
   their owning namespace, and every `__all__` is explicit.
3. **Rendering is explicit.** Components implement `measure`, `arrange`,
   `paint`, and `hit_test`. Hit testing reads retained geometry, never paint
   state.
4. **State is explicit.** Use `State`, `Computed`, `Store`, and `batch`; do not
   add attribute setters that invalidate implicitly.
5. **No compatibility shims.** A renamed name is deleted with its last
   consumer. No aliases, deprecated re-exports, forwarding modules, or legacy
   string arguments.
6. **The library never sleeps.** Time enters through `Session`; tests use
   `Session.advance(dt)` or scripted events.
7. **Public-surface changes are deliberate.** Update `tools/api-3.0.txt` and
   the documentation in the same change.
8. **Demo code is an external consumer.** It imports only public MotUI
   namespaces and ships as `motui-demo`.

## Directory

```text
src/motui/
  __init__.py       curated root facade
  core/             immutable values, text, style, geometry, events, metrics
  state/            observable state, computed values, stores, batching
  scene/            nodes, retained layout trees, hit testing
  render/           canvas, surfaces, renderer, row diff
  components/       core components, shared models, thin presets
  content/          optional Code, Diff, Markdown, drawing and pixel surfaces
  interaction/      commands, key contexts, focus, overlays, routing
  runtime/          application/session, terminal edge, decoder, raw input
  testing/          headless harness, emulator, snapshots
tests/
  core/ state/ scene/ render/ interaction/ runtime/ components/ content/
  test_public_api.py, test_api.py, test_packaging.py, test_testing.py
  golden/semantic/  LIFE ENGINE laboratory cell-grid snapshot
demo/               separate motui-demo distribution
tools/              API, semantic, benchmark, growth, and wheel-smoke tools
docs/               architecture and contract, components, migration, ADRs
```

`import-linter` enforces nine structural contracts in `pyproject.toml`. If a
change needs a new edge, fix the seam instead of weakening a contract.

## Gates

Every change must pass:

```bash
uv sync --locked
uv run ruff check .
uv run pyright
uv run lint-imports
uv run pytest -q -p no:cacheprovider
uv run --project demo pytest -q
uv run python tools/api.py --check
uv run python tools/semantic.py --check
uv run python tools/framebench.py
uv run python tools/growth.py
uv build
uv build --project demo
uv run python tools/smoke_demo.py
uv run --project demo python -m motui_demo --headless
```

| Gate | Protects |
|---|---|
| `pytest` | behavior, public API, packaging, and import graph |
| `semantic.py --check` | the cell grid users actually see |
| `framebench.py` | LIFE ENGINE editor/simulation, table, overlay, replay, and render-hash workloads |
| `api.py --check` | exported names and selected method signatures |
| `growth.py` | defaulted value fields remain additive |
| `ruff` / `pyright` | style, imports, and types |
| `lint-imports` | layer boundaries |
| wheel smoke | installed core + demo distributions boot without the source tree |

CI runs the same set on Linux and Windows with Python 3.12. Use
`-p no:cacheprovider` in parallel work so sessions do not share a pytest cache.

## Changing code

`main` is always releasable. Large work uses short-lived branches and one
commit per completed, verified phase. Do not push or publish without an
explicit request.

The definition of done for a behavior change:

- tests for the behavior in the same change;
- documentation updated in the same change;
- semantic frames re-recorded only for an intended visual change;
- API snapshot updated for any facade or signature change;
- performance workloads reviewed when a hot path changes.

Interactive paths need tests that reach them. A headless application with
scripted events runs the same router and component hooks as a live session.

Do not hand-edit golden frames. Do not commit local tool directories, build
outputs, or virtual environments.

## Commit style

One logical change per commit. The subject is
`area: imperative lowercase phrase`; the body explains why and names any API
or golden snapshot change.

```text
core: add shared layout metrics
components: split table state from its virtualized view
runtime: restore terminal state after callback failures
docs: describe the MotUI 3 component matrix
release: publish MotUI 3.0.0
```

## Adding a component

1. Implement `measure`, `arrange`, `paint`, and `hit_test`.
2. Add `Node` only when identity, children, or dirty flags are needed.
3. Bind explicit `State` to `Node.mark_dirty()`; never intercept attribute
   assignment.
4. Add typed callbacks and shared models instead of a new result mechanism.
5. Add rendering, interaction, clipping, and boundary tests.
6. Add a catalogue entry in [`docs/COMPONENTS.md`](docs/COMPONENTS.md).
7. Update the owning facade and API snapshot when the component is public.

Optional parsers and drawing surfaces belong in `motui.content`; thin presets
belong in `motui.components`.

## Changing the demo

The external demo is LIFE ENGINE. Its simulation model, JSON storage, cached
square-cell view, theme and editor live under `demo/src/motui_demo`. Changes must
remain deterministic, import only public MotUI namespaces, and render bounded
frames at 100×30, 120×40 and 160×50.

```bash
uv run python tools/semantic.py --update
uv run --project demo python -m motui_demo --headless
```

Do not invent a second rendering path: headless frames, tests, and semantic
goldens share the same public application pipeline.

## Versioning

Semantic Versioning. The current release is **3.0.0**.

- **MAJOR** — incompatible API, naming, or behavior changes.
- **MINOR** — additive public names, components, hooks, or behavior.
- **PATCH** — fixes that do not change the public contract.

MotUI 3 has no compatibility window. A breaking change is a MAJOR decision,
and the migration map is updated with it.

## Releasing

The release is a two-distribution bundle and waits for an explicit go-ahead:

1. On `main`, every gate and CI job is green.
2. Confirm `3.0.0` in both `pyproject.toml` files, both source fallbacks, and
   `uv.lock`.
3. Update [`CHANGELOG.md`](CHANGELOG.md).
4. Commit the release bundle, push, and wait for green CI.
5. Create an annotated `v3.0.0` tag and push it. `release.yml` builds both
   packages on Linux and Windows and publishes through PyPI trusted publishing.
6. Create the GitHub release from the changelog entry.
7. Verify a scratch install of both wheels and run the demo list command.

A published version cannot be re-uploaded. A broken release is yanked and fixed
in a PATCH; the tag stays where it is.
