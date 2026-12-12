"""Canvas, surface, and pure painter contracts."""

from __future__ import annotations

from motui.components import Panel
from motui.core import Constraints, Measurement, Pos, Rect, Style, visible_width
from motui.render import Canvas, Line, Painter, Renderer, Segment, Surface, fuse
from motui.scene import LayoutBox, Scene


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
    assert canvas.surface().rows[0].text == "  c   "


def test_painter_returns_only_changed_rows() -> None:
    painter = Painter()
    first = Surface.of([Line.from_text("a"), Line.from_text("b")], 2)
    assert [index for index, _line in painter.paint(first)] == [0, 1]
    assert painter.paint(first) == ()
    second = Surface.of([Line.from_text("a"), Line.from_text("c")], 2)
    assert [index for index, _line in painter.paint(second)] == [1]


def test_canvas_writes_whole_clusters_without_exceeding_row_width() -> None:
    canvas = Canvas(6, 1)
    canvas.write(Pos(x=0, y=0), "e\u0301👩\u200d💻树")
    row = canvas.surface().rows[0]
    assert row.text == "e\u0301👩\u200d💻树 "
    assert row.width == canvas.width == 6
    assert visible_width(row.text) == 6


def test_canvas_narrow_write_erases_both_halves_of_intersected_wide_cell() -> None:
    canvas = Canvas(4, 1)
    canvas.write(Pos(x=1, y=0), "树", Style(fg="red"))
    canvas.write(Pos(x=2, y=0), "x", Style(fg="blue"))
    row = canvas.surface().rows[0]
    assert row.text == "  x "
    assert row.width == 4


def test_canvas_wide_write_erases_partially_overlapped_wide_cell() -> None:
    canvas = Canvas(5, 1)
    canvas.write(Pos(x=1, y=0), "树")
    canvas.write(Pos(x=2, y=0), "猫")
    row = canvas.surface().rows[0]
    assert row.text == "  猫 "
    assert row.width == 5
    assert all(segment.text != "树" for segment in row.segments)


def test_canvas_clip_does_not_erase_the_wide_lead_outside_its_view() -> None:
    canvas = Canvas(4, 1)
    canvas.write(Pos(x=1, y=0), "树")
    view = canvas.clip(Rect(x=2, y=0, width=1, height=1))
    view.write(Pos(x=2, y=0), "x")
    assert canvas.surface().rows[0].text == " 树 "
    assert canvas.surface().rows[0].width == 4


def test_canvas_fill_does_not_leave_a_dangling_wide_lead() -> None:
    canvas = Canvas(3, 1)
    canvas.write(Pos(x=0, y=0), "界")
    canvas.fill(Rect(x=1, y=0, width=1, height=1), Style(fg="red"))
    row = canvas.surface().rows[0]
    assert row.text == "   "
    assert row.width == visible_width(row.text) == 3


def test_renderer_merges_base_style_under_painted_text() -> None:
    class Leaf:
        base_style = Style(bg="#123456")

        def measure(self, constraints: Constraints) -> Measurement:
            return Measurement(width=1, height=1)

        def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
            return LayoutBox(self, rect, rect, rect)

        def paint(self, box: LayoutBox, canvas: Canvas) -> None:
            canvas.write(box.rect.origin, "x", Style(fg="red"))

        def hit_test(self, box: LayoutBox, pos: Pos):
            return None

    tree = Scene(Leaf()).layout(Rect(width=1, height=1))
    surface = Renderer().render(tree, 1, 1)
    style = surface.rows[0].segments[0].style
    assert style.fg == "red"
    assert style.bg == "#123456"


def test_canvas_clip_skips_text_before_the_left_edge() -> None:
    canvas = Canvas(6, 1)
    view = canvas.clip(Rect(x=2, y=0, width=2, height=1))
    view.write(Pos(x=-1, y=0), "abcdef")
    assert canvas.surface().rows[0].text == "  de  "

    class Leaf:
        def __init__(self) -> None:
            self.paints = 0

        def measure(self, constraints: Constraints) -> Measurement:
            return Measurement(width=1, height=1)

        def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
            return LayoutBox(self, rect, rect, rect)

        def paint(self, box: LayoutBox, canvas: Canvas) -> None:
            self.paints += 1
            canvas.write(box.rect.origin, "x")

        def hit_test(self, box: LayoutBox, pos: Pos):
            return None

    leaf = Leaf()
    tree = Scene(Panel(leaf)).layout(Rect(width=5, height=5))
    Renderer().render(tree, 5, 5)
    assert leaf.paints == 1


def test_renderer_blit_clips_segments_to_target_rect() -> None:
    canvas = Canvas(10, 1)
    surface = Surface.of([Line.from_text("abcdef")], 10, pad=False)
    Renderer.blit(surface, Rect(width=3, height=1), canvas)
    assert canvas.surface().rows[0].text == "abc" + " " * 7


def test_renderer_blit_preserves_transparent_spaces_inside_plain_runs() -> None:
    canvas = Canvas(10, 1)
    canvas.write(Pos(x=0, y=0), "ABCDEFGHIJ")
    surface = Surface.of([Line.from_text("  x  ")], 5, pad=False)
    Renderer.blit(surface, Rect(width=5, height=1), canvas)
    assert canvas.surface().rows[0].text == "ABxDEFGHIJ"


def test_renderer_blit_keeps_combining_marks_attached_to_spaces() -> None:
    canvas = Canvas(6, 1)
    canvas.write(Pos(x=0, y=0), "ABCDEF")
    surface = Surface.of([Line.from_text(" \u0301x")], 2, pad=False)
    Renderer.blit(surface, Rect(width=2, height=1), canvas)
    assert canvas.surface().rows[0].text == " \u0301xCDEF"


def test_ascii_canvas_fast_path_preserves_link_and_action() -> None:
    canvas = Canvas(4, 1)
    canvas.write(Pos(x=0, y=0), "go", link="https://example.com", action="open")
    segment = canvas.surface().rows[0].segments[0]
    assert segment.link == "https://example.com"
    assert segment.action == "open"


def test_fuse_coalesces_runs_without_merging_distinct_links() -> None:
    segments = [Segment("a"), Segment("b"), Segment("c", link="target")]
    assert fuse(segments) == [Segment("ab"), Segment("c", link="target")]


def test_canvas_does_not_split_regional_indicator_clusters() -> None:
    canvas = Canvas(4, 1)
    canvas.write(Pos(x=0, y=0), "🇨🇳")
    canvas.write(Pos(x=1, y=0), "x")
    assert canvas.surface().rows[0].text == " x  "


def test_canvas_keeps_combining_marks_attached_to_wide_glyphs() -> None:
    canvas = Canvas(4, 1)
    canvas.write(Pos(x=0, y=0), "树\u0301")
    canvas.write(Pos(x=1, y=0), "x")
    assert canvas.surface().rows[0].text == " x  "


def test_cut_width_handles_ascii_wide_and_combining_text() -> None:
    assert Line.from_text("abcdef").cut_width(3).text == "abc"
    assert Line.from_text("树a").cut_width(1).text == ""
    assert Line.from_text("e\u0301x").cut_width(1).text == "e\u0301"
