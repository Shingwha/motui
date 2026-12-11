"""External Signal Lab demo contracts."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

from motui.core import Event, KeyEvent
from motui.interaction import FocusScope
from motui.runtime import Application, HeadlessScreen, TerminalOptions

from motui_demo import SCENES, Showcase, main, scene_text
from motui_demo.cli import _frame

ROOT = Path(__file__).resolve().parents[1]


def test_scenes_render_bounded_deterministic_frames() -> None:
    assert SCENES == ("menu", "components", "layout", "dashboard", "themes", "gallery")
    for name in SCENES:
        text = scene_text(name, width=80, height=24)
        assert text.strip(), name
        assert len(text.splitlines()) <= 24, name
        assert all(len(line) <= 80 for line in text.splitlines()), name
        assert text == scene_text(name, width=80, height=24), name


def test_showcase_switches_scenes_and_themes() -> None:
    showcase = Showcase()
    showcase.switch("dashboard")
    assert showcase.scene.get() == "dashboard"
    before = showcase.theme.get()
    showcase.cycle_theme()
    assert showcase.theme.get() != before
    for _ in range(5):
        showcase.tick()
    assert showcase.phase == 5


def test_cli_list_pages_and_headless(capsys) -> None:
    assert main(["--list"]) == 0
    assert "dashboard" in capsys.readouterr().out
    assert main(["--scene", "menu", "--headless"]) == 0
    assert "SIGNAL LAB" in capsys.readouterr().out
    assert main(["--scene", "nope"]) == 2
    assert "usage:" in capsys.readouterr().err


def test_pages_dump_every_scene(capsys) -> None:
    assert main(["--pages", "--width", "60", "--height", "18"]) == 0
    output = capsys.readouterr().out
    for name in SCENES:
        assert f"── /{name}" in output


def test_frame_advances_without_crashing() -> None:
    assert _frame("dashboard", 30, 80, 24).strip()


def test_interactive_demo_dispatches_keys_through_the_application() -> None:
    class Script:
        def __init__(self) -> None:
            self.events: list[Event | None] = [
                KeyEvent("2"),
                KeyEvent("c-t"),
                KeyEvent("q"),
                None,
            ]
            self.index = 0

        async def read(self) -> Event | None:
            if self.index >= len(self.events):
                return None
            event = self.events[self.index]
            self.index += 1
            return event

    showcase = Showcase()
    app = Application(
        showcase,
        terminal=TerminalOptions(screen=HeadlessScreen(80, 24), input=Script()),
    )
    app.focus.push(FocusScope([showcase]))
    showcase.on_quit = app.quit
    before = showcase.theme.get()
    asyncio.run(app.run_async())
    assert showcase.scene.get() == "components"
    assert showcase.theme.get() != before
    assert app.session.stopped is True


def test_demo_imports_only_public_motui_namespaces() -> None:
    allowed = {
        "motui.components",
        "motui.core",
        "motui.interaction",
        "motui.render",
        "motui.runtime",
        "motui.scene",
        "motui.state",
    }
    for path in (ROOT / "src" / "motui_demo").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("motui"):
                assert node.module in allowed, (path, node.module)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("motui"):
                        assert alias.name in allowed, (path, alias.name)
