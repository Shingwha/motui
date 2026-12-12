"""LIFE ENGINE editor interaction and rendering contracts."""

from __future__ import annotations

from pathlib import Path

from motui.core import Constraints, KeyEvent, Pos, Rect, visible_width
from motui.runtime import Application

from motui_demo.app import EditTool, LifeEngineApp
from motui_demo.cli import scene_text
from motui_demo.model import HEIGHT, HIGHLIFE, WIDTH, empty_state, state_from_rows
from motui_demo.storage import load_project


def _editor(width: int = 100, height: int = 30) -> LifeEngineApp:
    editor = LifeEngineApp(empty_state(), autoplay=False)
    editor.arrange(
        Rect(width=width, height=height),
        Constraints(max_width=width, max_height=height),
    )
    return editor


def test_editor_renders_at_standard_sizes() -> None:
    for width, height in ((100, 30), (120, 40), (160, 50)):
        text = scene_text(width=width, height=height)
        assert "LIFE ENGINE" in text
        assert "LIFE FIELD" in text
        assert all(visible_width(line) <= width for line in text.splitlines())
    assert "RULES" in scene_text(width=160, height=50)
    assert "PATTERNS" in scene_text(width=160, height=50)
    transport = scene_text(width=160, height=50).splitlines()[-2]
    assert "SLOW" in transport
    assert "FAST" in transport
    assert "G GRID" in transport


def test_small_layout_shows_clear_guidance() -> None:
    text = scene_text(width=80, height=24)
    assert "needs at least 100x30" in text


def test_mouse_draw_and_erase_edit_the_grid() -> None:
    editor = _editor()
    field = editor._geometry.field
    editor.on_press(Pos(x=field.x + 2, y=field.y))
    assert editor.state.get().grid[0][1] > 0
    editor.on_drag(Pos(x=field.x + 8, y=field.y), "motion")
    editor.on_drag(Pos(x=field.x + 8, y=field.y), "release")
    assert editor.state.get().grid[0][4] > 0
    editor.on_key(KeyEvent("e"))
    assert editor.tool.get() is EditTool.ERASE
    editor.on_press(Pos(x=field.x + 2, y=field.y))
    assert editor.state.get().grid[0][1] == 0


def test_step_forward_and_back_restore_snapshots() -> None:
    rows = ["0" * WIDTH for _ in range(HEIGHT)]
    for y in (11, 12, 13):
        rows[y] = rows[y][: WIDTH // 2] + "1" + rows[y][WIDTH // 2 + 1 :]
    editor = LifeEngineApp(state_from_rows(rows), autoplay=False)
    editor.advance(1)
    assert editor.state.get().generation == 1
    assert editor.state.get().population == 3
    editor.step_back()
    assert editor.state.get().generation == 0
    editor.step_forward()
    assert editor.state.get().generation == 1


def test_playback_advances_at_selected_speed() -> None:
    editor = _editor()
    editor.speed.set(4)
    editor.playing.set(True)
    editor.tick(1.0 / 8.0)
    assert editor.state.get().generation == 0
    editor.tick(1.0 / 4.0)
    assert editor.state.get().generation == 1


def test_rule_wrap_and_density_shortcuts() -> None:
    editor = _editor()
    editor.on_key(KeyEvent("2"))
    assert editor.rule.get() is HIGHLIFE
    editor.on_key(KeyEvent("w"))
    assert editor.wrap.get() is True
    editor.on_key(KeyEvent("t"))
    assert editor.show_trail.get() is False
    editor.on_key(KeyEvent("]"))
    assert "DENSITY" in editor.status.get()


def test_pattern_selection_and_stamp() -> None:
    editor = _editor()
    editor.on_key(KeyEvent("p"))
    assert editor.pattern.get() is not None
    editor.cursor.set((32, 16))
    before = editor.state.get().population
    editor.on_key(KeyEvent("enter"))
    assert editor.state.get().population > before
    assert editor.pattern.get() is None


def test_random_and_clear_are_deterministic_commands() -> None:
    editor = _editor()
    editor.on_key(KeyEvent("r"))
    first = editor.state.get()
    assert first.population > 0
    editor.on_key(KeyEvent("r"))
    assert editor.state.get() != first
    editor.on_key(KeyEvent("c"))
    assert editor.state.get().population == 0


def test_project_round_trip_through_editor(tmp_path: Path) -> None:
    editor = _editor()
    editor.on_key(KeyEvent("2"))
    editor.on_key(KeyEvent("w"))
    editor.advance(3)
    path = tmp_path / "life.json"
    editor.save_to(path)
    loaded_state, loaded_rule, loaded_wrap = load_project(path)
    assert loaded_state == editor.state.get()
    assert loaded_rule is editor.rule.get()
    assert loaded_wrap is True
    other = LifeEngineApp(empty_state(), autoplay=False)
    other.load_from(path)
    assert other.state.get() == loaded_state
    assert other.rule.get() is loaded_rule
    assert other.wrap.get() is True


def test_help_dialog_opens_and_removes_itself() -> None:
    editor = _editor()
    app = Application(editor)
    editor.attach(app)
    editor.on_key(KeyEvent("f1"))
    assert len(app.overlays.opened()) == 1
    dialog = editor._dialog
    assert dialog is not None
    dialog.close(True)
    assert not app.overlays.opened()
    assert editor._dialog is None


def test_release_events_do_not_trigger_commands() -> None:
    editor = _editor()
    editor.on_key(KeyEvent("r", kind="release"))
    assert editor.state.get().population == 0
