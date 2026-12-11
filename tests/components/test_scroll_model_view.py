"""Two-axis scroll model and ScrollView interaction contracts."""

from __future__ import annotations

from motui.components.basic import Button, Text
from motui.components.containers import ScrollView
from motui.components.layout import Column, Sized
from motui.components.scroll import ScrollModel
from motui.core import Axis, Constraints, Glyphs, KeyEvent, MouseEvent, Pos, Rect
from motui.render import Renderer
from motui.scene import Scene
from motui.state import State

SCROLL_GLYPHS = Glyphs(horizontal_rule="-", vertical_rule="|", bar_full="#")


def test_scroll_model_keeps_vertical_api_and_clamps_both_axes() -> None:
    model = ScrollModel()
    model.extent.set(10)
    model.viewport.set(4)
    assert model.scroll_to(99) is True
    assert model.offset.get() == 6
    model.viewport.set(20)
    assert model.offset.get() == 0

    model.x_extent.set(12)
    model.x_viewport.set(5)
    assert model.scroll_to_x(99) is True
    assert model.x_offset.get() == 7
    assert model.offset.get() == 0
    model.x_viewport.set(20)
    assert model.x_offset.get() == 0


def test_scroll_model_reveal_is_two_axis_and_sticky_is_opt_in() -> None:
    model = ScrollModel()
    model.extent.set(20)
    model.viewport.set(5)
    model.x_extent.set(30)
    model.x_viewport.set(10)
    assert model.sticky is False
    assert model.reveal(Rect(x=12, y=8, width=2, height=2)) is True
    assert (model.x_offset.get(), model.offset.get()) == (12, 8)

    model.scroll_to(5)
    assert model.reveal_y(9, 2) is False
    assert model.reveal_y(9, 2, sticky=True) is True
    assert model.offset.get() == 6

    sticky = ScrollModel(sticky=True)
    sticky.extent.set(20)
    sticky.viewport.set(5)
    sticky.scroll_to(5)
    assert sticky.reveal_y(9, 2) is True
    assert sticky.offset.get() == 6


def test_scroll_view_supports_dynamic_natural_extents_and_both_scrollbars() -> None:
    content_width = 20
    view = ScrollView(
        Sized(Text(""), width=1, height=1),
        width=8,
        height=4,
        axes=(Axis.X, Axis.Y),
        scrollbars=True,
        content_width=lambda: content_width,
        content_height=lambda: 10,
        glyphs=SCROLL_GLYPHS,
    )
    tree = Scene(view).layout(Rect(width=8, height=4))
    assert view.model.x_extent.get() == 20
    assert view.model.extent.get() == 10
    assert view.model.x_viewport.get() == 7
    assert view.model.viewport.get() == 3
    assert tree.root.children[0].rect.width == 20
    assert tree.root.children[0].rect.height == 10
    surface = Renderer().render(tree, 8, 4)
    assert surface.rows[0].text[-1] in {"|", "#"}
    assert surface.rows[3].text.strip()

    content_width = 4
    Scene(view).layout(Rect(width=8, height=4))
    assert view.model.x_extent.get() == 4
    assert view.model.x_viewport.get() == 7


def test_scroll_view_keyboard_and_wheel_use_active_axes() -> None:
    vertical = ScrollView(
        Column([Text("a"), Text("b"), Text("c")]),
        height=3,
        content_height=10,
    )
    Scene(vertical).layout(Rect(width=5, height=3))
    assert vertical.on_key(KeyEvent("down")) is True
    assert vertical.offset.get() == 1
    assert vertical.on_key(KeyEvent("page_down")) is True
    assert vertical.offset.get() == 4
    assert vertical.on_key(KeyEvent("pgdn")) is True
    assert vertical.offset.get() == 7
    assert vertical.on_key(KeyEvent("end")) is True
    assert vertical.offset.get() == 7
    assert vertical.on_key(KeyEvent("home")) is True
    assert vertical.offset.get() == 0
    assert vertical.on_key(KeyEvent("right")) is False
    assert vertical.on_wheel(MouseEvent(button="wheel_down")) is True
    assert vertical.offset.get() == 1

    x_state = State(2)
    horizontal = ScrollView(
        Text("abcdefghij"),
        width=5,
        height=1,
        axes=(Axis.X,),
        x_offset=x_state,
        content_width=10,
    )
    Scene(horizontal).layout(Rect(width=5, height=1))
    assert horizontal.x_offset is x_state
    assert horizontal.on_key(KeyEvent("right")) is True
    assert x_state.get() == 3
    assert horizontal.on_key(KeyEvent("end")) is True
    assert x_state.get() == 5
    assert horizontal.on_wheel(MouseEvent(button="wheel_left")) is True
    assert x_state.get() == 4
    assert horizontal.on_key(KeyEvent("down")) is False


def test_scroll_view_draws_opt_in_horizontal_scrollbar_and_clips_content() -> None:
    view = ScrollView(
        Text("abcdefghijkl"),
        width=5,
        height=2,
        axes=(Axis.X,),
        content_width=12,
        scrollbars=True,
        glyphs=SCROLL_GLYPHS,
    )
    tree = Scene(view).layout(Rect(width=5, height=2))
    surface = Renderer().render(tree, 5, 2)
    assert surface.rows[0].text.startswith("abcde")
    assert set(surface.rows[1].text[:4]) <= {"-", "#"}
    assert view.model.x_viewport.get() == 5
    assert view.model.viewport.get() == 0


def test_scroll_view_horizontal_offset_clips_text_instead_of_blanking_it() -> None:
    view = ScrollView(
        Text("abcdef"),
        width=3,
        height=1,
        axes=(Axis.X,),
        content_width=6,
    )
    scene = Scene(view)
    scene.layout(Rect(width=3, height=1))
    view.scroll_to_x(2)
    tree = scene.layout(Rect(width=3, height=1))
    surface = Renderer().render(tree, 3, 1)
    assert surface.rows[0].text == "cde"


def test_scrollbar_on_one_axis_can_trigger_the_other_axis() -> None:
    view = ScrollView(
        Text("x"),
        width=5,
        height=3,
        axes=(Axis.X, Axis.Y),
        content_width=5,
        content_height=10,
        scrollbars=True,
        glyphs=SCROLL_GLYPHS,
    )
    tree = Scene(view).layout(Rect(width=5, height=3))
    assert (view.model.x_viewport.get(), view.model.viewport.get()) == (4, 2)
    surface = Renderer().render(tree, 5, 3)
    assert surface.rows[0].text[-1] in {"|", "#"}
    assert set(surface.rows[2].text[:4]) <= {"-", "#"}


def test_passive_content_hit_is_owned_by_scroll_view() -> None:
    view = ScrollView(Text("abc"), width=5, height=3, content_height=10)
    scene = Scene(view)
    scene.layout(Rect(width=5, height=3))
    hit = scene.hit_test(Pos(x=4, y=2))
    assert hit is not None
    assert hit.node is view

    interactive = ScrollView(
        Button("go", on_activate=lambda: None),
        width=5,
        height=3,
        content_height=10,
    )
    scene = Scene(interactive)
    scene.layout(Rect(width=5, height=3))
    hit = scene.hit_test(Pos(x=1, y=1))
    assert hit is not None
    assert hit.node is interactive.child


def test_scrollbar_drag_uses_local_positions_and_clamps_to_extent() -> None:
    view = ScrollView(
        Text("x"),
        width=3,
        height=4,
        content_height=10,
        scrollbars=True,
    )
    Scene(view).layout(Rect(x=5, y=7, width=3, height=4))
    assert view.on_drag(Pos(x=2, y=0), "press") is True
    assert view.on_drag(Pos(x=2, y=3), "motion") is True
    assert view.offset.get() == view.model.max_offset
    assert view.on_drag(Pos(x=2, y=3), "release") is True

    assert view.on_mouse(MouseEvent(button="left", x=7, y=7, kind="press")) is True
    assert view.on_mouse(MouseEvent(button="left", x=7, y=10, kind="motion")) is True
    assert view.offset.get() == view.model.max_offset
    assert view.on_mouse(MouseEvent(button="left", x=7, y=10, kind="release")) is True
    assert view.on_drag(Pos(x=2, y=3), "motion") is False
    assert view.on_click(Pos(x=2, y=0)) is False


def test_scroll_view_zero_height_and_natural_extent_are_legal() -> None:
    view = ScrollView(Column([Text("a"), Text("b")]), height=0)
    assert view.measure(Constraints(max_width=5, max_height=0)).height == 0
    Scene(view).layout(Rect(width=5, height=0))
    assert view.model.viewport.get() == 0

    natural = ScrollView(Column([Text("a"), Text("b")]), height=2)
    Scene(natural).layout(Rect(width=5, height=2))
    assert natural.model.extent.get() == 2
