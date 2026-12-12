# motui-demo

Signal Lab is the external MotUI 3 showcase. It restores the v2.1.2 demo's
Ink & Signal layout, four global palettes, live Home previews, animation
rhythm, keyboard-first controls and mouse reporting using only MotUI 3 public
APIs.

## Run

```bash
uv run --project demo python -m motui_demo --list
uv run --project demo python -m motui_demo --pages
uv run --project demo python -m motui_demo --headless
uv run --project demo python -m motui_demo
```

The interactive demo opens on `splash`; headless output defaults to `menu`.
Every scene supports deterministic width/height and frame controls:

```bash
uv run --project demo python -m motui_demo \
  --headless --scene splash --width 100 --height 30 --frames 120
```

## Scenes

| Scene | What it demonstrates |
| --- | --- |
| `splash` | 5×7 pixel wordmark, 86-star field, continuous effect acts and queued remix |
| `menu` | Six-experiment index with live miniature previews and mouse launch targets |
| `components` | Real inputs, choices, table sorting, generated source, toasts and dialogs |
| `layout` | Split, dock, two-axis overflow, editable notes and a wide table drill |
| `motion` | Braille rhythm rings, judgment windows, score/combo, pause and reset |
| `dashboard` | 60 Hz deep-space story with 4 Hz samples, relays, interference and recovery |
| `terminal` | Input-to-cell pipeline, capability colors, marker ladder and mouse feed |
| `themes` | Four global palettes, real controls and side-by-side comparison |
| `gallery` | Tree/Table/Markdown/Input/Slider/ProgressBar component archive |

## Themes

Signal Lab ships four product themes, separate from the kernel's transparent
`Theme()` default:

- **Signal / Cyan** — opaque deep blue-black with a cyan accent.
- **Aurora / Violet** — opaque deep violet with violet/blue accents.
- **Paper / Blueprint** — opaque warm paper with teal and technical ink.
- **Mono / Phosphor** — transparent terminal colors with a phosphor-green accent.

`c-t` cycles the four themes; Skin Lab compares them side by side.

## Controls

Global keys:

- `F1` or `?`: field manual
- `F2`: calm mode (freeze ambient motion)
- `c-t`: cycle the global theme
- `c-p`: command palette
- `c-c` or `q` outside text fields: quit
- `esc`: close an overlay or return to Home/opening

Scene keys include `1`–`6` on Home, `s` in Components, `1`–`4` in Layout,
`space`/`p`/`r` in Pulse, `space`/`n`/`r` in Dashboard, arrow/Enter reports in
X-Ray, and `1`–`4`/`c` in Skin Lab. `Tab`/`Shift-Tab` move focus through real
controls; editable fields keep printable keys, including `q` and digits.

## Implementation boundaries

The demo imports only public MotUI namespaces:

- `motui.core`, `motui.state`, `motui.scene`, `motui.render`
- `motui.components`, `motui.content`
- `motui.interaction`, `motui.runtime`

Scene files contain product layout, state machines and visual assets. They do
not create private `Widget`, `ScrollPanel`, `PixelCanvas`, decoder or renderer
compatibility layers. Containers never paint their children directly; retained
`LayoutBox` geometry and MotUI's `Renderer` own recursion and hit testing.

## Validation

```bash
uv run --project demo pytest -q -p no:cacheprovider
uv run ruff check demo/src/motui_demo demo/tests
uv run pyright --pythonpath .venv/Scripts/python.exe demo/src/motui_demo
uv run python tools/semantic.py --check
uv run python tools/smoke_demo.py
```

The semantic gate records nine 100×30 frames. Demo tests also render every
scene at 100×30, 80×24 and 120×40 and exercise keyboard, mouse, focus, reset,
animation, dialog, sorting, pause/resume and theme comparison behavior.
