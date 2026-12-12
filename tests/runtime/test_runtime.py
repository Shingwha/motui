"""Runtime composition, scheduling, and rendering contracts."""

from __future__ import annotations

from motui.core import Constraints, KeyEvent, Measurement, Pos, Rect
from motui.render import Canvas
from motui.runtime import Application, Session
from motui.scene import Component, LayoutBox, Node


class TextNode(Component):
    def __init__(self, text: str) -> None:
        self.text = text

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=(1 if constraints.max_height is None else constraints.max_height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect)

    def paint(self, box: LayoutBox, canvas: Canvas) -> None:
        canvas.write(box.rect.origin, self.text)

    def hit_test(self, box: LayoutBox, pos: Pos):
        return None


def test_session_advances_deadline_timers_without_sleeping() -> None:
    session = Session(clock=lambda: 0.0)
    calls: list[float] = []
    session.every(1.0, lambda: calls.append(session.clock()))
    session.advance(2.5)
    assert len(calls) == 2
    assert calls == [1.0, 2.0]


def test_application_renders_and_dispatches_through_public_services() -> None:
    app = Application(TextNode("hello"))
    app.render_now(20, 4)
    assert app.scene.tree is not None
    assert app.session.dirty is False
    calls: list[str] = []
    from motui.interaction import KeyContext

    context = KeyContext()
    context.bind("x", lambda: calls.append("x"))
    app.keys.push(context)
    assert app.dispatch(KeyEvent("x")) is True
    assert calls == ["x"]
    assert app.session.dirty is True
    app.render_now(20, 4)
    assert app.dispatch(KeyEvent("unbound")) is False
    assert app.session.dirty is False


def test_application_timer_callbacks_request_render() -> None:
    app = Application(TextNode("hello"))
    app.render_now(20, 4)
    app.every(1.0, lambda: None)
    app.session.advance(1.0)
    assert app.session.dirty is True
    app.render_now(20, 4)
    app.animation(10.0, lambda: None)
    app.session.advance(0.1)
    assert app.session.dirty is True


def test_application_connects_scene_invalidation_to_render_request() -> None:
    root = TextNode("hello")
    root.node = Node()
    app = Application(root)
    app.render_now(20, 4)
    root.node.mark_dirty()
    assert app.session.dirty is True


def test_application_discovers_default_focus_and_rebuilds_it_for_new_root() -> None:
    from motui.components import Button
    from motui.interaction import FocusScope

    first = Button("first", on_activate=lambda: None)
    second = Button("second", on_activate=lambda: None)
    modal = Button("modal", on_activate=lambda: None)
    app = Application(first)
    app.render_now(20, 4)
    assert app.focus.focused is first
    app.focus.push(FocusScope([modal]))
    app.set_root(second)
    app.focus.pop()
    app.render_now(20, 4)
    assert app.focus.focused is second
