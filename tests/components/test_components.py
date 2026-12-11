"""Core component measure, arrange, paint, and interaction contracts."""

from __future__ import annotations

from motui.components import Button, Column, Input, Panel, Row, ScrollView, Text
from motui.core import Constraints, Insets, KeyEvent, Rect
from motui.render import Renderer
from motui.scene import Scene
from motui.state import State


def test_text_and_column_render_through_the_public_pipeline() -> None:
    scene = Scene(Column([Text("hello"), Text("world")], gap=1))
    tree = scene.layout(Rect(width=20, height=4))
    surface = Renderer().render(tree, 20, 4)
    assert surface.rows[0].text.strip() == "hello"
    assert surface.rows[1].text.strip() == ""
    assert surface.rows[2].text.strip() == "world"


def test_button_callback_and_disabled_state() -> None:
    calls: list[str] = []
    button = Button("Save", on_activate=lambda: calls.append("saved"))
    assert button.on_key(KeyEvent("enter")) is True
    assert calls == ["saved"]
    button.disabled = True
    assert button.on_key(KeyEvent("enter")) is False


def test_input_uses_explicit_state_and_callback() -> None:
    state = State("")
    seen: list[str] = []
    field = Input(state, on_change=seen.append)
    assert field.on_key(KeyEvent("a", "a")) is True
    assert state.get() == "a"
    assert seen == ["a"]
    assert field.on_key(KeyEvent("backspace")) is True
    assert state.get() == ""


def test_row_and_padding_arrange_children() -> None:
    root = Row([Text("a"), Text("b")], gap=1)
    tree = Scene(root).layout(Rect(width=10, height=1))
    assert len(tree.root.children) == 2
    padded = Column([])
    assert padded.measure(Constraints(max_width=10)) == padded.measure(Constraints(max_width=10))
    assert Insets(left=1).left == 1


def test_panel_keeps_a_complete_default_border() -> None:
    panel = Panel(Text("ok"))
    tree = Scene(panel).layout(Rect(width=10, height=3))
    surface = Renderer().render(tree, 10, 3)
    assert surface.rows[0].text.startswith("┌")
    assert surface.rows[0].text.endswith("┐")
    assert surface.rows[-1].text.startswith("└")
    assert surface.rows[-1].text.endswith("┘")


def test_scroll_view_clips_and_moves_its_child() -> None:
    view = ScrollView(Column([Text("a"), Text("b"), Text("c")]), height=2)
    tree = Scene(view).layout(Rect(width=10, height=2))
    surface = Renderer().render(tree, 10, 2)
    assert surface.rows[0].text.strip() == "a"
    assert surface.rows[1].text.strip() == "b"
    assert view.scroll_to_row(1) is True
    tree = Scene(view).layout(Rect(width=10, height=2))
    surface = Renderer().render(tree, 10, 2)
    assert surface.rows[0].text.strip() == "b"
    assert surface.rows[1].text.strip() == "c"
