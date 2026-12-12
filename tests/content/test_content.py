"""Optional MotUI content components."""

from __future__ import annotations

from motui.content import Code, Diff, DrawingCanvas, Markdown, PixelCanvas, Sparkline
from motui.core import Rect, Style
from motui.render import Renderer
from motui.scene import Component, Scene


def _text(component: Component, width: int = 40, height: int = 8) -> str:
    surface = Renderer().render(
        Scene(component).layout(Rect(width=width, height=height)), width, height
    )
    return "\n".join(row.text.rstrip() for row in surface.rows).rstrip()


def test_code_diff_and_markdown_render_content() -> None:
    assert _text(Code("print('x')")).strip().startswith("1 print")
    assert "+ added" in _text(Diff("old", "added"))
    markdown = _text(Markdown("# Title\n\n- one\n\n```py\nx = 1\n```"))
    assert "# Title" in markdown
    assert "• one" in markdown
    assert "x = 1" in markdown


def test_drawing_and_pixel_canvases_materialize_marks() -> None:
    drawing = DrawingCanvas(width=8, height=2)
    drawing.text(1, 0, "hi", Style(fg="red"))
    assert "hi" in _text(drawing)
    pixel = PixelCanvas(width=2, height=1)
    pixel.plot(0, 0)
    assert _text(pixel, width=2, height=1)


def test_sparkline_renders_one_row_per_value_range() -> None:
    text = _text(Sparkline([0.0, 0.5, 1.0], width=3), width=3, height=1)
    assert len(text) == 3
    assert text[0] != text[-1]


def test_sparkline_domain_change_invalidates_cached_surface() -> None:
    spark = Sparkline([0.0, 0.25], width=2, height=3, marker="cell")

    def surface() -> object:
        return Renderer().render(
            Scene(spark).layout(Rect(width=2, height=3)), 2, 3
        )

    before = surface()
    spark.domain = (0.0, 1.0)
    assert surface() != before
