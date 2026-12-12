"""External Signal Lab demo contracts."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path

from motui.core import NONE, Event, KeyEvent, Pos, visible_width
from motui.runtime import Application, HeadlessScreen, TerminalOptions

from motui_demo import SCENES, Showcase, main, scene_text
from motui_demo.cli import _frame
from motui_demo.palettes import DEMO_THEMES

ROOT = Path(__file__).resolve().parents[1]


def test_scenes_render_bounded_deterministic_frames() -> None:
    assert SCENES == (
        "splash",
        "menu",
        "components",
        "layout",
        "motion",
        "dashboard",
        "terminal",
        "themes",
        "gallery",
    )
    for width, height in ((100, 30), (80, 24), (120, 40)):
        for name in SCENES:
            text = scene_text(name, width=width, height=height)
            assert text.strip(), (name, width, height)
            assert len(text.splitlines()) <= height, (name, width, height)
            assert all(visible_width(line) <= width for line in text.splitlines()), (
                name,
                width,
                height,
            )
            assert text == scene_text(name, width=width, height=height), (
                name,
                width,
                height,
            )


def test_showcase_switches_scenes_and_themes() -> None:
    showcase = Showcase()
    assert showcase.scene.get() == "splash"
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
                KeyEvent("enter"),
                KeyEvent("1"),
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
    showcase.on_quit = app.quit
    showcase.attach(app)
    before = showcase.theme.get()
    asyncio.run(app.run_async())
    assert showcase.scene.get() == "components"
    assert showcase.theme.get() != before
    assert app.session.stopped is True


def test_menu_launches_tiles_and_keeps_the_home_selection() -> None:
    showcase = Showcase("menu")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    app.dispatch(KeyEvent("down"))
    assert showcase.children[0].index == 1
    app.dispatch(KeyEvent("3"))
    assert showcase.scene.get() == "motion"
    showcase.switch("menu")
    assert showcase.children[0].index == 2


def test_components_focus_editor_and_sort_probes() -> None:
    showcase = Showcase("components")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    targets = showcase.focus_targets
    assert len(targets) >= 5
    assert app.focus.focused is targets[0]
    app.dispatch(KeyEvent("tab"))
    assert app.focus.focused is targets[1]
    app.dispatch(KeyEvent("q"))
    app.dispatch(KeyEvent("2"))
    assert targets[1].text.get() == "DSN-07q2"
    assert not app.session.stopped
    scene = showcase.children[0]
    scene._tabs.select(1)
    app.dispatch(KeyEvent("s"))
    assert scene._table.model.sort_column == 0
    app.dispatch(KeyEvent("s"))
    assert scene._table.model.sort_column == 1
    app.dispatch(KeyEvent("s"))
    assert scene._table.model.sort_column == 2
    app.dispatch(KeyEvent("s"))
    assert scene._table.model.sort_column is None
    scene._tabs.select(1)
    text = "\n".join(row.text for row in app.render_surface(100, 30).rows)
    assert "andromeda" in text and "42 ms" in text and "0.99" in text
    assert "('andromeda'" not in text
    assert scene._table.on_click(Pos(x=2, y=3)) is True
    assert scene._selected.get() == "andromeda"
    assert scene._status.get() == "picked andromeda"


def test_layout_drills_refresh_focus_and_scroll() -> None:
    showcase = Showcase("layout")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    app.dispatch(KeyEvent("3"))
    app.render_surface(100, 30)
    assert any(type(target).__name__ == "ScrollView" for target in showcase.focus_targets)
    assert any(type(target).__name__ == "TextArea" for target in showcase.focus_targets)
    app.dispatch(KeyEvent("right"))
    assert showcase.children[0].code_scroll.x_offset.get() == 4
    app.dispatch(KeyEvent("4"))
    app.render_surface(100, 30)
    app.dispatch(KeyEvent("right"))
    assert showcase.children[0].wide_scroll.x_offset.get() == 4
    app.dispatch(KeyEvent("enter"))
    assert showcase.children[0].drill == 0
    assert showcase.children[0].split == 12


def test_dashboard_pause_interfere_recover_and_relay() -> None:
    showcase = Showcase("dashboard")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    scene = showcase.children[0]
    assert not hasattr(scene, "relay_list")
    assert len(scene.samples) == 48
    app.dispatch(KeyEvent("space"))
    assert scene.paused is True
    paused_at = scene.time
    for _ in range(20):
        showcase.tick()
    assert scene.time == paused_at
    app.dispatch(KeyEvent("n"))
    assert scene.stage == "MANUAL INTERFERENCE"
    app.dispatch(KeyEvent("r"))
    assert scene.stage == "RECOVERING UPLINK"
    app.dispatch(KeyEvent("2"))
    assert scene.channel == 1
    resumed_at = scene.time
    app.dispatch(KeyEvent("space"))
    showcase.tick()
    assert scene.time == resumed_at + 1


def test_gallery_focus_and_partial_reset() -> None:
    assert "('Tree'" not in scene_text("gallery", width=80, height=24)
    showcase = Showcase("gallery")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    scene = showcase.children[0]
    targets = showcase.focus_targets
    assert len(targets) == 4
    app.focus.focus(targets[2])
    app.dispatch(KeyEvent("right"))
    assert scene._slider_value.get() == 8.0
    app.focus.focus(targets[3])
    app.dispatch(KeyEvent("q"))
    assert scene._input_text.get() == "type hereq"
    scene._tree.model.toggle("app")
    showcase.switch("gallery")
    assert scene._input_text.get() == "type here"
    assert scene._slider_value.get() == 8.0
    assert "app" not in scene._expanded.get()


def test_home_previews_follow_the_selected_experiment() -> None:
    assert "COMPOSE A LIVE CONSOLE" in scene_text("menu", width=100, height=30)
    showcase = Showcase("menu")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    app.dispatch(KeyEvent("down"))
    text = "\n".join(row.text for row in app.render_surface(100, 30).rows)
    assert "CONSTRAINTS" in text


def test_scene_transition_is_deterministic_and_finite() -> None:
    showcase = Showcase("menu", seed=7)
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    showcase.switch("dashboard")
    assert showcase._previous == "menu"
    first = app.render_surface(100, 30)
    assert first.width == 100 and first.height == 30
    for _ in range(10):
        showcase.tick()
    assert showcase._previous is None
    app.render_surface(100, 30)


def test_themes_use_real_controls_and_compare() -> None:
    assert tuple(item.name for item in DEMO_THEMES) == ("signal", "aurora", "paper", "mono")
    assert all(item.theme.surfaces.base != NONE for item in DEMO_THEMES[:3])
    assert DEMO_THEMES[3].theme.surfaces.base == NONE
    signal_app = Application(Showcase("themes", theme=DEMO_THEMES[0].theme))
    signal_surface = signal_app.render_surface(80, 24)
    assert all(
        segment.style.bg is not None for row in signal_surface.rows for segment in row.segments
    )
    mono_app = Application(Showcase("themes", theme=DEMO_THEMES[3].theme))
    mono_surface = mono_app.render_surface(80, 24)
    assert any(segment.style.bg is None for row in mono_surface.rows for segment in row.segments)
    showcase = Showcase("themes")
    app = Application(showcase)
    showcase.attach(app)
    app.render_surface(100, 30)
    scene = showcase.children[0]
    targets = showcase.focus_targets
    assert len(targets) == 5
    assert [type(target).__name__ for target in targets] == [
        "Input",
        "Checkbox",
        "RadioGroup",
        "Slider",
        "Button",
    ]
    app.dispatch(KeyEvent("q"))
    assert scene.input.text.get() == "DSN-07q"
    app.focus.focus(targets[4])
    app.dispatch(KeyEvent("tab"))
    assert showcase.theme_index == 1
    scene = showcase.children[0]
    app.dispatch(KeyEvent("c"))
    assert scene.compare is True
    assert showcase.focus_targets == ()
    app.dispatch(KeyEvent("4"))
    assert showcase.theme_index == 3
    scene = showcase.children[0]
    assert scene.compare is False
    app.dispatch(KeyEvent("c"))
    assert scene.compare is True


def test_all_themes_and_scenes_render_bounded_with_status() -> None:
    for item in DEMO_THEMES:
        for name in SCENES:
            for width, height in ((100, 30), (80, 24), (120, 40)):
                showcase = Showcase(name, theme=item.theme, status_line=True)
                app = Application(showcase)
                showcase.attach(app)
                surface = app.render_surface(width, height)
                assert (surface.width, surface.height) == (width, height)
                assert any(row.text.strip() for row in surface.rows)
                assert all(visible_width(row.text) <= width for row in surface.rows)
                assert "SIGNAL LAB /" in surface.rows[-1].text


def test_status_line_reserves_the_bottom_row() -> None:
    showcase = Showcase("dashboard", status_line=True)
    app = Application(showcase)
    showcase.attach(app)
    rows = app.render_surface(100, 30).rows
    assert "SIGNAL LAB / Deep Space" in rows[-1].text
    assert "space pause" not in rows[-1].text


def test_help_calm_and_status_are_explicit_state() -> None:
    showcase = Showcase(status_line=True)
    app = Application(showcase)
    showcase.attach(app)
    assert "SIGNAL LAB / Opening" in app.render_surface(100, 30).rows[-1].text
    showcase.toggle_help()
    assert "field manual" in "\n".join(row.text for row in app.render_surface(100, 30).rows)
    showcase.toggle_help()
    assert showcase.help_open is False
    showcase.toggle_motion()
    assert showcase.motion is False
    phase = showcase.phase
    showcase.tick()
    assert showcase.phase == phase
    showcase.toggle_motion()
    showcase.tick()
    assert showcase.phase == phase + 1
    showcase.status_line = True
    assert showcase.status_line is True


def test_cli_rejects_negative_dimensions() -> None:
    assert main(["--headless", "--width", "-1"]) == 2


def test_demo_imports_only_public_motui_namespaces() -> None:
    allowed = {
        "motui.components",
        "motui.content",
        "motui.core",
        "motui.interaction",
        "motui.render",
        "motui.runtime",
        "motui.scene",
        "motui.state",
    }
    for path in (ROOT / "src" / "motui_demo").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("motui"):
                assert node.module in allowed, (path, node.module)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("motui"):
                        assert alias.name in allowed, (path, alias.name)
