"""Frame-cost benchmarks for the MotUI 3 renderer and Signal Lab demo."""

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

from motui_demo.showcase import SCENES, Showcase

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
    name: str, width: int, height: int, *, live: bool = False
) -> tuple[Application, Showcase]:
    showcase = Showcase(name)
    screen = HeadlessScreen(width, height) if live else None
    app = Application(
        showcase,
        terminal=TerminalOptions(screen=screen, sync=False) if screen is not None else None,
    )
    return app, showcase


def scene_render_workload(frames: int) -> tuple[str, float, float]:
    ranked: list[tuple[float, str]] = []
    for name in SCENES:
        app, showcase = _demo_app(name, 100, 30)

        def probe(index: int = 0, app: Application = app, showcase: Showcase = showcase) -> object:
            showcase.phase = index
            return app.render_surface(100, 30)

        samples: list[float] = []
        probe()
        for index in range(12):
            started = time.perf_counter()
            probe(index + 1)
            samples.append((time.perf_counter() - started) * 1000.0)
        _p50, p95 = _stats(samples)
        ranked.append((p95, name))
    name = max(ranked)[1]
    app, showcase = _demo_app(name, 100, 30)

    def render(index: int = 0) -> object:
        showcase.phase = index
        return app.render_surface(100, 30)

    return name, *_timed(render, frames)


def scene_paint_workload(frames: int, name: str) -> tuple[float, float]:
    app, showcase = _demo_app(name, 100, 30, live=True)
    app.render_now(100, 30)

    def paint(index: int = 0) -> object:
        showcase.phase = index
        app.session.request_render()
        app.render_now(100, 30)
        return None

    return _timed(paint, frames)


def dashboard_workload(frames: int) -> tuple[float, float]:
    app, showcase = _demo_app("dashboard", 200, 60, live=True)
    app.render_now(200, 60)

    def paint(index: int = 0) -> object:
        showcase.phase = index
        app.session.request_render()
        app.render_now(200, 60)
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
    digest = hashlib.sha256()
    for name in SCENES:
        app, _showcase = _demo_app(name, 100, 30, live=True)
        app.render_now(100, 30)
        digest.update(app.terminal.screen.output.encode("utf-8"))  # type: ignore[union-attr]
    return digest.hexdigest()


BUDGETS = {
    "scene": 4.0,
    "dashboard": 8.0,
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
    scene, render_p50, render_p95 = scene_render_workload(frames)
    print(
        f"scene-render : {render_p50:7.2f} ms p50 {render_p50:5.2f}"
        f"  p95 {render_p95:5.2f}  (100x30, {scene})"
    )
    paint_p50, paint_p95 = scene_paint_workload(frames, scene)
    print(
        f"scene-paint  : {paint_p50:7.2f} ms p50 {paint_p50:5.2f}"
        f"  p95 {paint_p95:5.2f}  (100x30, {scene})"
    )
    dashboard_p50, dashboard_p95 = dashboard_workload(frames)
    print(
        f"dashboard    : {dashboard_p50:7.2f} ms p50 {dashboard_p50:5.2f}"
        f"  p95 {dashboard_p95:5.2f}  (200x60)"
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
        "dashboard": dashboard_p95,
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
