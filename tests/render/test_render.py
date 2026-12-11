"""Canvas, surface, and pure painter contracts."""

from __future__ import annotations

from motui.core import Pos, Rect, Style
from motui.render import Canvas, Line, Painter, Surface


def test_canvas_clips_and_materializes_a_surface() -> None:
    canvas = Canvas(6, 2)
    canvas.write(Pos(x=1, y=0), "abc", Style(fg="red"))
    canvas.fill(Rect(x=4, y=1, width=4, height=1), Style(bg="blue"))
    surface = canvas.surface()
    assert surface.rows[0].text == " abc  "
    assert surface.rows[1].text == "      "
    assert any(segment.style.bg == "blue" for segment in surface.rows[1].segments)


def test_canvas_clip_is_geometric() -> None:
    canvas = Canvas(6, 2)
    view = canvas.clip(Rect(x=2, y=0, width=2, height=1))
    view.write(Pos(x=0, y=0), "abc")
    assert canvas.surface().rows[0].text == "      "


def test_painter_returns_only_changed_rows() -> None:
    painter = Painter()
    first = Surface.of([Line.from_text("a"), Line.from_text("b")], 2)
    assert [index for index, _line in painter.paint(first)] == [0, 1]
    assert painter.paint(first) == ()
    second = Surface.of([Line.from_text("a"), Line.from_text("c")], 2)
    assert [index for index, _line in painter.paint(second)] == [1]
