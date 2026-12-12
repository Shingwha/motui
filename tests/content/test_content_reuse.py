"""Regression tests for content cache keys and batched drawing."""

from __future__ import annotations

from motui.content import Code, Diff, DrawingCanvas, Markdown, default_highlighter, highlight
from motui.core import Constraints, Rect, Theme
from motui.render import Line, Renderer
from motui.scene import Scene


class _UnhashableHighlighter:
    __hash__ = None

    def __eq__(self, other: object) -> bool:
        return self is other

    def highlight(self, code: str, lang: str) -> list[Line]:
        return [Line.from_text(code)]


def test_markdown_accepts_unhashable_custom_highlighter() -> None:
    markdown = Markdown("x", highlighter=_UnhashableHighlighter())

    assert markdown.measure(Constraints(max_width=10)).width == 1
    assert markdown.measure(Constraints(max_width=10)).width == 1


def test_code_and_markdown_share_theme_default_engine() -> None:
    theme = Theme()
    code = Code("x", theme=theme)
    markdown = Markdown("```txt\nx\n```", theme=theme)

    assert code._engine() is markdown._context().highlighter
    assert default_highlighter() is default_highlighter()
    assert highlight("x", "txt", theme=theme)


def test_diff_multiple_hunks_keep_prefix_line_numbers() -> None:
    before = "\n".join(f"L{index}" for index in range(10))
    after_lines = [f"L{index}" for index in range(10)]
    after_lines[1] = "first"
    after_lines[8] = "second"
    diff = Diff(before, "\n".join(after_lines), context=0, line_numbers=True)
    surface = Renderer().render(Scene(diff).layout(Rect(width=40, height=12)), 40, 12)
    text = "\n".join(row.text for row in surface.rows)

    assert "@@ -2,1 +2,1 @@" in text
    assert "@@ -9,1 +9,1 @@" in text


def test_drawing_canvas_batches_multi_cell_invalidation() -> None:
    canvas = DrawingCanvas(width=20, height=5)
    version = canvas.node.version
    canvas.node.dirty.clear()

    canvas.box(0, 0, 20, 5)

    assert canvas.node.version == version + 1
    assert canvas.node.dirty.paint
    assert not canvas.node.dirty.measure
    assert not canvas.node.dirty.arrange
