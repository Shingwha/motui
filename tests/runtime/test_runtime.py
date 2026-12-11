"""Runtime composition, scheduling, and rendering contracts."""

from __future__ import annotations

from motui.core import Constraints, KeyEvent, Measurement, Pos, Rect
from motui.render import Canvas
from motui.runtime import Application, Session
from motui.scene import Component, LayoutBox


class TextNode(Component):
    def __init__(self, text: str) -> None:
        self.text = text

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=constraints.max_height or 1,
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
