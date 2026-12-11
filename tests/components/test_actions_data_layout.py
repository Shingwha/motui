"""Action, data, and extended layout component contracts."""

from __future__ import annotations

from motui.components import (
    Align,
    Checkbox,
    Grid,
    List,
    ProgressBar,
    Radio,
    Slider,
    Spacer,
    Spinner,
    Stack,
    Text,
    Toggle,
)
from motui.core import Constraints, HorizontalAlign, KeyEvent, Rect, VerticalAlign
from motui.render import Renderer
from motui.scene import Scene
from motui.state import State


def test_toggle_checkbox_and_radio_share_explicit_boolean_state() -> None:
    state = State(False)
    seen: list[bool] = []
    toggle = Toggle("Enabled", state, on_change=seen.append)
    assert toggle.on_key(KeyEvent("space")) is True
    assert state.get() is True
    assert seen == [True]
    checkbox = Checkbox("Cache", state)
    assert checkbox.state is state
    radio = Radio("Only", state)
    assert radio.toggle() is False


def test_slider_moves_by_step_and_clamps() -> None:
    value = State(5.0)
    slider = Slider(value, minimum=0.0, maximum=10.0, step=2.0, width=10)
    assert slider.on_key(KeyEvent("right")) is True
    assert value.get() == 7.0
    slider.move(10)
    assert value.get() == 10.0


def test_list_selects_and_activates_items() -> None:
    activated: list[str] = []
    items = List(["a", "b", "c"], on_activate=activated.append)
    assert items.on_key(KeyEvent("down")) is True
    assert items.state.get() == 1
    assert items.on_key(KeyEvent("enter")) is True
    assert activated == ["b"]


def test_progress_bar_and_spinner_render_deterministically() -> None:
    progress = ProgressBar(State(0.5), width=4)
    surface = Renderer().render(Scene(progress).layout(Rect(width=4, height=1)), 4, 1)
    assert surface.rows[0].text == "██░░"
    spinner = Spinner("wait")
    spinner.advance()
    surface = Renderer().render(Scene(spinner).layout(Rect(width=8, height=1)), 8, 1)
    assert surface.rows[0].text.startswith(spinner.frames[1])


def test_stack_align_grid_and_spacer_arrange_children() -> None:
    stack = Stack([Text("bottom"), Text("top")])
    tree = Scene(stack).layout(Rect(width=10, height=1))
    assert len(tree.root.children) == 2
    aligned = Align(
        Text("x"),
        horizontal=HorizontalAlign.RIGHT,
        vertical=VerticalAlign.BOTTOM,
    )
    tree = Scene(aligned).layout(Rect(width=10, height=3))
    assert tree.root.children[0].rect.x == 9
    grid = Grid([Text("a"), Text("b"), Text("c")], columns=2)
    tree = Scene(grid).layout(Rect(width=10, height=2))
    assert len(tree.root.children) == 3
    spacer = Spacer(width=2, height=1)
    assert spacer.measure(Constraints(max_width=5)).width == 2
