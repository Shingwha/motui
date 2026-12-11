"""Command line entry points for the external Signal Lab demo."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
from collections.abc import Sequence

from motui.interaction import Command, CommandRegistry, FocusScope, KeyContext
from motui.runtime import Application

from .showcase import SCENES, TITLES, Showcase, scene_text
from .terminal import DemoTerminal

__all__ = ["main"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="motui-demo", description="MotUI 3 Signal Lab showcase.")
    parser.add_argument("--pages", action="store_true", help="print every scene")
    parser.add_argument("--headless", action="store_true", help="print one deterministic frame")
    parser.add_argument("--scene", choices=SCENES, help="scene to open")
    parser.add_argument("--frames", type=int, default=0, help="ticks to advance")
    parser.add_argument("--width", type=int, default=100, help="frame width")
    parser.add_argument("--height", type=int, default=30, help="frame height")
    parser.add_argument("--list", action="store_true", help="list scenes")
    parser.add_argument("--version", action="version", version="motui-demo 3.0.0")
    return parser


def _utf8_stdout() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(ValueError, OSError):
            reconfigure(encoding="utf-8")


def _frame(name: str, frames: int, width: int, height: int) -> str:
    showcase = Showcase(name)
    for _ in range(max(0, frames)):
        showcase.tick()
    app = Application(showcase)
    surface = app.render_surface(width, height)
    return "\n".join(row.text.rstrip() for row in surface.rows).rstrip()


def _interactive(scene: str) -> None:
    terminal = DemoTerminal()
    showcase = Showcase(scene)
    app = Application(showcase, terminal=terminal)
    showcase.on_quit = app.session.stop
    app.focus.push(FocusScope([showcase]))

    registry = CommandRegistry()
    for name in SCENES:
        registry.add(Command(name, TITLES[name], lambda name=name: showcase.switch(name)))
    registry.add(Command("theme.next", "Next theme", showcase.cycle_theme))
    registry.add(Command("app.quit", "Quit", app.session.stop))

    from motui.components import CommandPalette

    palette = CommandPalette(registry)
    app.overlays.add(palette)
    context = KeyContext()
    context.bind("ctrl+p", palette.open)
    app.keys.push(context)

    async def run() -> None:
        terminal.enter()
        try:
            while not app.session.stopped:
                app.render_now()
                try:
                    event = await asyncio.wait_for(terminal.read_event(), timeout=1 / 30)
                except TimeoutError:
                    showcase.tick()
                    continue
                if event is None:
                    break
                app.dispatch(event)
        finally:
            terminal.leave()

    asyncio.run(run())


def main(argv: Sequence[str] | None = None) -> int:
    """Run the demo in pages, headless, or interactive mode."""
    _utf8_stdout()
    parser = _parser()
    try:
        options = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    if options.width < 0 or options.height < 0 or options.frames < 0:
        parser.error("width, height and frames must be non-negative")
    if options.list:
        for name in SCENES:
            print(f"{name:<12} {TITLES[name]}")
        return 0
    if options.pages:
        for name in SCENES:
            print(f"\n── /{name} — {TITLES[name]} " + "─" * 40)
            print(scene_text(name, width=options.width, height=options.height))
        return 0
    if options.headless or not (sys.stdin.isatty() and sys.stdout.isatty()):
        name = options.scene or "menu"
        print(_frame(name, options.frames, options.width, options.height))
        return 0
    _interactive(options.scene or "menu")
    return 0
