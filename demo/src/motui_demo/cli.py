"""Command line entry points for the external Signal Lab demo."""

from __future__ import annotations

import argparse
import contextlib
import sys
import time
from collections.abc import Sequence

from motui.components import CommandPalette
from motui.core import visible_width
from motui.interaction import Command, KeyContext
from motui.runtime import Application, MouseMode, TerminalOptions

from .registry import SCENES, SPEC_BY_NAME, SPECS
from .scene import TICK_HZ
from .showcase import Showcase, scene_text

__all__ = ["main"]


def _nonneg(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="motui-demo", description="The MotUI 3 Signal Lab showcase."
    )
    parser.add_argument("--pages", action="store_true", help="print every scene")
    parser.add_argument("--headless", action="store_true", help="print one deterministic frame")
    parser.add_argument("--scene", choices=SCENES, help="scene to open")
    parser.add_argument("--frames", type=_nonneg, default=0, help="ticks to advance")
    parser.add_argument("--width", type=_nonneg, default=100, help="frame width")
    parser.add_argument("--height", type=_nonneg, default=30, help="frame height")
    parser.add_argument("--list", action="store_true", help="list scenes")
    parser.add_argument("--version", action="version", version="motui-demo 3.0.0")
    return parser


def _utf8_stdout() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(ValueError, OSError):
            reconfigure(encoding="utf-8")


def _surface_text(app: Application, width: int, height: int) -> str:
    surface = app.render_surface(width, height)
    lines = [row.text.rstrip() for row in surface.rows]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def _frame(name: str, frames: int, width: int, height: int) -> str:
    spec = SPEC_BY_NAME[name]
    showcase = Showcase(name, phase=spec.preview_phase)
    for _ in range(frames):
        showcase.tick(1.0 / TICK_HZ)
    app = Application(showcase)
    showcase.attach(app)
    return _surface_text(app, width, height)


def _interactive(scene: str) -> None:
    showcase = Showcase(scene, seed=None, status_line=True)
    app = Application(
        showcase,
        terminal=TerminalOptions(mouse=MouseMode.MOVE),
        throttle=1.0 / TICK_HZ,
    )
    showcase.on_quit = app.quit
    showcase.attach(app)

    for spec in SPECS:
        if not spec.jumpable:
            continue
        app.commands.add(
            Command(
                f"jump.{spec.name}",
                f"{spec.title} — {spec.blurb}",
                lambda name=spec.name: showcase.switch(name),
                group="Scenes",
            )
        )
    app.commands.add(
        Command("theme.next", "Next global theme", showcase.cycle_theme, group="Appearance")
    )
    app.commands.add(
        Command(
            "theme.previous",
            "Previous global theme",
            lambda: showcase.cycle_theme(-1),
            group="Appearance",
        )
    )
    app.commands.add(
        Command("calm.toggle", "Toggle calm mode", showcase.toggle_motion, group="Appearance")
    )
    app.commands.add(
        Command("help.toggle", "Show field manual", showcase.toggle_help, group="Demo")
    )
    app.commands.add(
        Command(
            "status.toggle",
            "Toggle status line",
            lambda: setattr(showcase, "status_line", not showcase.status_line),
            group="Demo",
        )
    )
    app.commands.add(Command("app.quit", "Quit the demo", app.quit, group="Demo"))

    palette = CommandPalette(
        app.commands,
        on_invalidate=app.session.request_render,
        theme=showcase.theme.get(),
    )

    def open_palette() -> None:
        palette.theme = showcase.theme.get()
        palette.open()

    app.overlays.add(palette)
    palette_context = KeyContext()
    palette_context.bind("c-p", open_palette)
    app.keys.push(palette_context)

    since = time.monotonic()
    frames = 0

    def tick() -> None:
        nonlocal since, frames
        showcase.tick(1.0 / TICK_HZ)
        showcase.toasts.tick(1.0 / TICK_HZ)
        frames += 1
        now = time.monotonic()
        if now - since >= 1.0:
            showcase.set_status(f"{round(frames / (now - since))} fps")
            since = now
            frames = 0

    app.animation(TICK_HZ, tick)
    app.run()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the demo in pages, headless, or interactive mode."""

    _utf8_stdout()
    parser = _parser()
    try:
        options = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    if options.list:
        for spec in SPECS:
            print(f"{spec.name:<12} {spec.title:<18} {spec.blurb}")
        return 0
    if options.pages:
        for spec in SPECS:
            header = f"\n── /{spec.name} — {spec.title} "
            print(header + "─" * max(0, 100 - visible_width(header)))
            print(scene_text(spec.name, width=options.width, height=options.height))
        return 0
    if options.headless or not (sys.stdin.isatty() and sys.stdout.isatty()):
        name = options.scene or "menu"
        print(_frame(name, options.frames, options.width, options.height))
        return 0
    _interactive(options.scene or "splash")
    return 0
