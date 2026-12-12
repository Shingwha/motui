"""Frame-cost benchmarks for MotUI 3 and the LIFE ENGINE demo."""

from __future__ import annotations

import hashlib
import math
import os
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "demo" / "src"))

from motui_demo.app import LifeEngineApp

from motui.components import (
    ButtonSpec,
    ColumnSpec,
    Dialog,
    TableModel,
    TableView,
    Text,
)
from motui.runtime import Application, HeadlessScreen, TerminalOptions


def _stats(samples: list[float]) -> tuple[float, float]:
    ordered = sorted(samples)
    p50 = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)]
    return p50, p95


def _timed(fn: Callable[[], object], frames: int) -> tuple[float, float]:
    fn()
    samples: list[float] = []
    for _ in range(frames):
        started = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - started) * 1000.0)
    return _stats(samples)


def _demo_app(
    width: int = 100, height: int = 30, *, live: bool = False
) -> tuple[Application, LifeEngineApp]:
    editor = LifeEngineApp(autoplay=False)
    screen = HeadlessScreen(width, height) if live else None
    app = Application(
        editor,
        terminal=TerminalOptions(screen=screen, sync=False) if screen is not None else None,
    )
    return app, editor


def scene_render_workload(frames: int) -> tuple[float, float]:
    app, _editor = _demo_app()
    return _timed(lambda: app.render_surface(100, 30), frames)


def scene_paint_workload(frames: int) -> tuple[float, float]:
    app, _editor = _demo_app(live=True)
    app.render_now(100, 30)
    return _timed(lambda: app.render_now(100, 30), frames)


def simulation_workload(frames: int) -> tuple[float, float]:
    app, editor = _demo_app(live=True)
    editor.speed.set(32)
    editor.playing.set(True)
    app.render_now(100, 30)

    def paint() -> object:
        editor.tick(1.0 / 32.0)
        app.render_now(100, 30)
        return None

    return _timed(paint, frames)


def table_scroll_workload(notches: int) -> float:
    model = TableModel(tuple(range(10_000)))
    table = TableView(model, [ColumnSpec("row", width=24)], max_rows=20)
    app = Application(table)
    app.render_surface(80, 24)
    started = time.perf_counter()
    for index in range(notches):
        table.select(index % len(model.rows.get()))
        app.render_surface(80, 24)
    return (time.perf_counter() - started) / notches * 1000.0


def overlay_workload(frames: int) -> tuple[float, float]:
    dialog = Dialog(Text("Overlay composition"), buttons=[ButtonSpec("OK")])
    dialog.open()
    app = Application(Text("background"))
    app.overlays.add(dialog)
    app.render_surface(100, 30)
    return _timed(lambda: app.render_surface(100, 30), frames)


def replay_workload() -> float:
    started = time.perf_counter()
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(ROOT / "src"), str(ROOT / "demo" / "src")))
    done = subprocess.run(
        [sys.executable, "-m", "motui_demo", "--headless"],
        cwd=ROOT / "demo",
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        check=False,
    )
    if done.returncode != 0:
        raise SystemExit(f"demo replay exited {done.returncode}")
    return (time.perf_counter() - started) * 1000.0


def hash_workload() -> str:
    app, _editor = _demo_app(live=True)
    app.render_now(100, 30)
    return hashlib.sha256(app.terminal.screen.output.encode("utf-8")).hexdigest()  # type: ignore[union-attr]


BUDGETS = {
    "scene": 5.0,
    "simulation": 8.0,
    "table": 1.0,
    "overlay": 2.0,
}


def main() -> int:
    frames = 60
    check_budgets = False
    index = 1
    while index < len(sys.argv):
        if sys.argv[index] == "--frames" and index + 1 < len(sys.argv):
            frames = int(sys.argv[index + 1])
            index += 2
        elif sys.argv[index] == "--check-budgets":
            check_budgets = True
            index += 1
        else:
            raise SystemExit(f"unknown argument: {sys.argv[index]}")
    render_p50, render_p95 = scene_render_workload(frames)
    print(
        f"scene-render : {render_p50:7.2f} ms p50 {render_p50:5.2f}"
        f"  p95 {render_p95:5.2f}  (100x30, LIFE ENGINE)"
    )
    paint_p50, paint_p95 = scene_paint_workload(frames)
    print(
        f"scene-paint  : {paint_p50:7.2f} ms p50 {paint_p50:5.2f}"
        f"  p95 {paint_p95:5.2f}  (100x30, LIFE ENGINE)"
    )
    simulation_p50, simulation_p95 = simulation_workload(frames)
    print(
        f"simulation   : {simulation_p50:7.2f} ms p50 {simulation_p50:5.2f}"
        f"  p95 {simulation_p95:5.2f}  (100x30, 32 gen/s)"
    )
    table_ms = table_scroll_workload(frames)
    print(f"table-scroll : {table_ms:7.2f} ms/notch (10k rows)")
    overlay_p50, overlay_p95 = overlay_workload(frames)
    print(
        f"overlay      : {overlay_p50:7.2f} ms p50 {overlay_p50:5.2f}"
        f"  p95 {overlay_p95:5.2f}  (100x30)"
    )
    print(f"replay       : {replay_workload():7.0f} ms total")
    print(f"render-hash  : {hash_workload()}")
    if not check_budgets:
        return 0
    measured = {
        "scene": max(render_p95, paint_p95),
        "simulation": simulation_p95,
        "table": table_ms,
        "overlay": overlay_p95,
    }
    failures = [name for name, value in measured.items() if value > BUDGETS[name]]
    for name, value in measured.items():
        status = "FAIL" if name in failures else "pass"
        print(f"budget: {name:<9} {value:6.2f} ms / {BUDGETS[name]:5.2f} ms {status}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
