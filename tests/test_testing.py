"""Public headless testing helpers for MotUI 3."""

from __future__ import annotations

from motui import Application, Column, Input, Text
from motui.core import KeyEvent, Pos, Style
from motui.interaction import FocusScope
from motui.state import State
from motui.testing import Emulator, headless_app, snapshot


def test_headless_app_renders_and_dispatches_through_public_services() -> None:
    name = State("")
    field = Input(state=name)
    harness = headless_app(Column([Text("hello"), field]), width=30, height=5)
    assert "hello" in harness.text()
    harness.app.focus.push(FocusScope([field]))
    assert harness.dispatch(KeyEvent("a", "a")) is True
    assert name.get() == "a"
    assert "> a" in harness.text()


def test_snapshot_accepts_an_application_without_terminal_bytes() -> None:
    app = Application(Text("plain"))
    assert snapshot(app, width=20, height=4) == "plain"
    assert app.terminal is None


def test_emulator_uses_the_3x_style_and_cell_values() -> None:
    emulator = Emulator(8, 2)
    emulator.feed("\x1b[1;31m中\x1b[0m")
    assert emulator.cell(0, 0).char == "中"
    assert emulator.cell(1, 0).char == ""
    assert emulator.sgr_at(0, 0) == Style(bold=True, fg="red")
    assert emulator.cursor == Pos(x=2, y=0)
