# Tests

The suite mirrors the MotUI 3 package layout:

```text
tests/
  core/        immutable values, text, style, geometry and events
  state/       observable state, computed values, stores and batching
  scene/       retained layout trees, hit testing and dirty flags
  render/      surfaces, canvas painting and row diffing
  interaction/ commands, key contexts, focus, overlays and routing
  runtime/     application/session loop and terminal edge
  components/  core components, complex components and thin presets
  content/     optional parsers and drawing surfaces
  test_public_api.py, test_testing.py, test_api.py, test_packaging.py
  golden/semantic/   LIFE ENGINE laboratory cell-grid snapshot
```

Rules:

1. Test public contracts or real regressions; avoid pinning private fields.
2. Visual details belong in a semantic golden.
3. Timings belong in `tools/framebench.py`, never in a unit test.
4. Keep boundary matrices for width, clipping, errors and state transitions.
5. Demo tests live in the external `demo/` distribution and import only public
   MotUI namespaces.

Run `uv run pytest -q -p no:cacheprovider` for the core suite and
`uv run --project demo pytest -q` for the demo.
