"""Command line entry point for LIFE ENGINE."""

from __future__ import annotations

import argparse
import contextlib
import sys
from collections.abc import Sequence
from pathlib import Path

from motui.runtime import Application, MouseMode, TerminalOptions

from .app import LifeEngineApp
from .model import LifeState, Rule
from .storage import load_project
from .version import APP_NAME, APP_VERSION

__all__ = ["main", "scene_text"]


def _nonneg(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be non-negative")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="motui-demo", description=f"{APP_NAME} cellular automata laboratory."
    )
    parser.add_argument("--headless", action="store_true", help="print one deterministic frame")
    parser.add_argument("--project", type=Path, help="open a LIFE ENGINE JSON project")
    parser.add_argument(
        "--save", type=Path, help="save after headless rendering or on interactive exit"
    )
    parser.add_argument(
        "--generations",
        type=_nonneg,
        default=0,
        help="advance before starting or rendering",
    )
    parser.add_argument("--width", type=_nonneg, default=100, help="frame width")
    parser.add_argument("--height", type=_nonneg, default=30, help="frame height")
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {APP_VERSION}")
    return parser


def _utf8_stdout() -> None:
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(ValueError, OSError):
            reconfigure(encoding="utf-8")


def _surface_lines(
    editor: LifeEngineApp,
    width: int,
    height: int,
    generations: int = 0,
) -> list[str]:
    if generations:
        editor.advance(generations)
    app = Application(editor)
    surface = app.render_surface(width, height)
    lines = [row.text.rstrip() for row in surface.rows]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def scene_text(
    state: LifeState | None = None,
    *,
    rule: Rule | None = None,
    wrap: bool = False,
    width: int = 100,
    height: int = 30,
    generations: int = 0,
) -> str:
    """Render the laboratory as deterministic plain text."""

    editor = LifeEngineApp(state, rule=rule, wrap=wrap, autoplay=False)
    return "\n".join(_surface_lines(editor, width, height, generations))


def _interactive(editor: LifeEngineApp, save_path: Path | None = None) -> None:
    app = Application(editor, terminal=TerminalOptions(mouse=MouseMode.MOVE))
    editor.attach(app)
    app.session.every(1.0 / 60.0, lambda: editor.tick(1.0 / 60.0))
    app.run()
    if save_path is not None:
        editor.save_to(save_path)


def main(argv: Sequence[str] | None = None) -> int:
    _utf8_stdout()
    parser = _parser()
    try:
        options = parser.parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 1
    try:
        loaded = load_project(options.project) if options.project is not None else None
    except (OSError, ValueError) as error:
        print(f"{APP_NAME}: {error}", file=sys.stderr)
        return 1
    headless = options.headless or not (sys.stdin.isatty() and sys.stdout.isatty())
    if loaded is None:
        editor = LifeEngineApp(autoplay=not headless)
    else:
        state, rule, wrap = loaded
        editor = LifeEngineApp(state, rule=rule, wrap=wrap, autoplay=not headless)
    if options.generations:
        editor.advance(options.generations)
    if headless:
        print("\n".join(_surface_lines(editor, options.width, options.height)))
        if options.save is not None:
            try:
                editor.save_to(options.save)
            except (OSError, ValueError) as error:
                print(f"{APP_NAME}: {error}", file=sys.stderr)
                return 1
        return 0
    try:
        _interactive(editor, options.save)
    except (OSError, ValueError) as error:
        print(f"{APP_NAME}: {error}", file=sys.stderr)
        return 1
    return 0
