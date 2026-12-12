# LIFE ENGINE

LIFE ENGINE is a terminal cellular-automata laboratory built with MotUI 3. It
opens directly into a 48×24 living field with a bioluminescent palette, classic
patterns, rule presets, playback controls and live population statistics. Each
logical cell occupies two terminal columns by one row, so the grid stays square
instead of collapsing into half-block strips.

The starter scene is deterministic and asset-free: a central pulsar, gliders,
small oscillators and sparse random life are already evolving when the demo
opens.

## Run

```bash
uv run --project demo python -m motui_demo
uv run --project demo python -m motui_demo --headless
uv run --project demo python -m motui_demo \
  --headless --width 120 --height 40 --generations 120
```

Open and save projects from the CLI:

```bash
uv run --project demo python -m motui_demo --project path/to/life.json
uv run --project demo python -m motui_demo --headless --save path/to/life.json
```

`--generations` advances before rendering or before an interactive session.
`--save` writes after headless rendering or when the interactive session exits.

## Rules

| Preset | Rule |
|---|---|
| Conway | B3/S23 |
| HighLife | B36/S23 |
| Seeds | B2/S |
| Day & Night | B3678/S34678 |

Edge wrapping is optional. Cell age drives the color gradient: newborn cells
are bright cyan, young cells green, mature cells teal and old cells violet.

## Controls

| Key | Action |
|---|---|
| `D` / `E` | draw / erase |
| `Space` | play / pause |
| `←` / `→` | step back / forward |
| `R` / `C` | random seed / clear |
| `1`–`4` | Conway / HighLife / Seeds / Day & Night |
| `W` / `T` / `G` | wrap edges / trails / grid |
| `+` / `-` | simulation speed |
| `[` / `]` | random density |
| `P` / `Enter` | select / place pattern |
| `Ctrl+S` / `Ctrl+O` | save / open JSON |
| `F1` / `?` | field manual |
| `Ctrl+Q` / `Q` | quit |

Mouse users can drag on the field, click rules and patterns, and use the
transport controls. Select a pattern and click the field to stamp it.

## Implementation boundaries

The demo imports only public MotUI namespaces:

- `motui.core`, `motui.state`, `motui.scene`, `motui.render`
- `motui.components`, `motui.interaction`, `motui.runtime`

`model.py` owns immutable age grids, rules, patterns and simulation;
`storage.py` owns JSON I/O; `view.py` owns cached square-cell rendering; and
`app.py` owns the single-screen layout, input, playback and statistics.

## Validation

```bash
uv run --project demo pytest -q -p no:cacheprovider
uv run ruff check demo/src/motui_demo demo/tests
uv run pyright --pythonpath .venv/Scripts/python.exe demo/src/motui_demo
uv run python tools/semantic.py --check
uv run python tools/framebench.py --check-budgets
uv run python tools/smoke_demo.py
```

The semantic gate records one deterministic 100×30 laboratory frame. Tests
cover simulation rules, patterns, trails, JSON round trips, drawing, playback,
dialogs and the 100×30 / 120×40 / 160×50 layout matrix. The editor needs at least
100×30 terminal cells so the square grid remains intact.
