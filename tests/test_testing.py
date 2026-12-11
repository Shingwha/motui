"""Public headless testing helpers for MotUI 3."""

from __future__ import annotations

import pytest

from motui import Application, Column, Input, Text
from motui.core import GLYPHS, KeyEvent, Pos, Style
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
    assert f"{GLYPHS.prompt} a" in harness.text()


def test_snapshot_accepts_an_application_without_terminal_bytes() -> None:
    app = Application(Text("plain"))
    assert snapshot(app, width=20, height=4) == "plain"
    assert app.terminal is None


def test_headless_snapshot_is_pure_and_honours_requested_size() -> None:
    harness = headless_app(Text("plain"), width=5, height=2)
    before = harness.screen.output
    assert snapshot(harness, width=20, height=4) == "plain"
    assert harness.screen.output == before
    assert harness.screen.size == (5, 2)


def test_headless_app_advances_virtual_time() -> None:
    harness = headless_app(Text("plain"), width=20, height=4)
    seen: list[float] = []
    started = harness.app.session.clock()
    harness.app.every(1.0, lambda: seen.append(harness.app.session.clock() - started))
    assert harness.advance(2.0) == "plain"
    assert seen == pytest.approx([1.0, 2.0], rel=1e-5, abs=1e-5)


def test_emulator_uses_the_3x_style_and_cell_values() -> None:
    emulator = Emulator(8, 2)
    emulator.feed("\x1b[1;31m中\x1b[0m")
    assert emulator.cell(0, 0).char == "中"
    assert emulator.cell(1, 0).char == ""
    assert emulator.sgr_at(0, 0) == Style(bold=True, fg="red")
    assert emulator.cursor == Pos(x=2, y=0)
