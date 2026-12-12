"""Optional content P1/P2 behavior."""

from __future__ import annotations

from dataclasses import replace

import pytest

from motui.content.code import Code, Highlighter, RegexHighlighter
from motui.content.diff import Diff
from motui.content.drawing import DrawingCanvas
from motui.content.markdown import Markdown
from motui.content.pixel import (
    Ink,
    Marker,
    PixelCanvas,
    PixelLayer,
    PixelPalette,
    Raster,
    quantize,
)
from motui.content.sparkline import Sparkline
from motui.core import (
    GLYPHS,
    ColorPalette,
    Constraints,
    Pos,
    Rect,
    Style,
    Theme,
    WrapMode,
    visible_width,
)
from motui.core.glyphs import Border, Glyphs
from motui.render import Line, Renderer, Segment, Surface
from motui.scene import Scene
from motui.state import State


def _surface(component: object, width: int = 40, height: int = 12) -> Surface:
    return Renderer().render(
        Scene(component).layout(Rect(width=width, height=height)), width, height
    )


def _text(component: object, width: int = 40, height: int = 12) -> str:
    return "\n".join(row.text.rstrip() for row in _surface(component, width, height).rows).rstrip()


def test_drawing_canvas_cell_verbs_and_wide_glyphs() -> None:
    drawing = DrawingCanvas(width=5, height=3, glyphs=Glyphs(box=Border.ascii()))
    drawing.box(0, 0, 5, 3)
    assert [row.text for row in drawing.surface().rows] == ["+---+", "|   |", "+---+"]

    drawing.clear()
    drawing.put(0, 0, "界")
    assert drawing.surface().rows[0].text.rstrip() == "界"
    drawing.put(1, 0, "x")
    assert drawing.surface().rows[0].text == " x   "
    drawing.clear()
    drawing.text(0, 0, "e\u0301")
    assert drawing.surface().rows[0].text.rstrip() == "e\u0301"
    assert visible_width(drawing.surface().rows[0].text.rstrip()) == 1

    drawing.clear()
    drawing.fill(Rect(x=1, y=0, width=2, height=1), Style(fg="red"))
    assert drawing.surface().rows[0].text == "     "
    assert any(
        segment.text == "  " and segment.style.fg == "red"
        for segment in drawing.surface().rows[0].segments
    )

    source = DrawingCanvas(width=2, height=1)
    source.text(0, 0, "hi")
    drawing.clear()
    drawing.blit(source, 1, 0)
    assert drawing.surface().rows[0].text.rstrip() == " hi"


def test_drawing_plot_markers_combine_subcells() -> None:
    cell = DrawingCanvas(width=2, height=1, plot_marker="cell")
    cell.plot([(0, 0), (1, 1)])
    assert cell.surface().rows[0].text == "██"

    half = DrawingCanvas(width=2, height=1, plot_marker="half")
    half.plot([(0, 0), (1, 1)])
    assert half.surface().rows[0].text == "▄▀"

    braille = DrawingCanvas(width=1, height=1, plot_marker="braille")
    braille.plot([(0, 0), (1, 1)])
    assert braille.surface().rows[0].text == "⡈"


def test_drawing_resize_and_clear_invalidate_correctly() -> None:
    drawing = DrawingCanvas(width=2, height=1)
    drawing.put(0, 0, "x")
    cached = drawing.surface()
    version = drawing.node.version
    drawing.resize(2, 1)
    assert drawing.node.version == version
    assert drawing.surface() is cached

    drawing.resize(3, 1)
    assert drawing.node.version == version + 1
    assert drawing.node.dirty.measure and drawing.node.dirty.arrange
    assert drawing.node.dirty.paint
    assert drawing.surface().rows[0].text == "   "

    drawing.put(0, 0, "y")
    drawing.node.dirty.clear()
    drawing.clear()
    assert drawing.node.dirty.measure and drawing.node.dirty.arrange
    assert drawing.node.dirty.paint
    assert drawing.surface().rows[0].text == "   "


def test_pixel_palette_and_ordered_quantizer() -> None:
    palette = PixelPalette(
        {
            1: ((255, 0, 0), (100, 0, 0)),
            2: ((0, 255, 0), (0, 100, 0)),
        },
        roles={"warm": 1},
    )
    assert palette.resolve("warm") == 1
    assert palette.quad(1)[0].fg == (255, 0, 0)
    assert palette.quad(1)[1].fg == (100, 0, 0)
    assert Ink("warm", 0.5).heat == 128

    art = Raster(1, 1)
    art.plot(0, 0, 1, 255)
    fill = Raster(1, 1)
    fill.rect(0, 0, 1, 3, fill=True, slot=2, heat=255)
    layers = [PixelLayer(art, Marker.BRAILLE), PixelLayer(fill, Marker.HALF)]
    assert quantize(layers, palette)[0].text == "⠁"
    assert quantize(list(reversed(layers)), palette)[0].text == "█"


def test_pixel_canvas_layers_ink_decay_erase_and_resize() -> None:
    canvas = PixelCanvas(width=1, height=1)
    canvas.plot(0, 0, ink=Ink("success", 1.0))
    assert canvas.surface().rows[0].text == "⠁"
    canvas.decay(255)
    assert canvas.surface().rows[0].text == " "

    canvas.plot(0, 0, slot=1, heat=255, layer="fill")
    assert canvas.surface().rows[0].text == "▀"
    canvas.erase(0, 0, layer="fill")
    assert canvas.surface().rows[0].text == " "

    canvas.marker = "half"
    canvas.plot(0, 0, role="warning", intensity=0.8)
    assert canvas.surface().rows[0].text == "▀"
    version = canvas.node.version
    canvas.resize(1, 1)
    assert canvas.node.version == version
    canvas.resize(2, 1)
    assert canvas.node.version == version + 1
    assert canvas.node.dirty.measure and canvas.node.dirty.arrange
    assert canvas.node.dirty.paint
    assert canvas.surface().rows[0].text == "  "


def test_raster_drawing_verbs_and_read_views() -> None:
    raster = Raster(3, 2)
    raster.stamp([(0, 0), (1, 0)], slot=2, heat=200)
    raster.line(0, 1, 5, 1, slot=3, heat=255)
    raster.rect(0, 0, 5, 7, slot=4, heat=255)
    raster.disc(2, 3, 1.5, slot=5, heat=255)
    raster.ring(2, 3, 2, thickness=1, slot=6, heat=255)
    assert raster.at(0, 0)[0] != 0
    slots, heat = raster.grids()
    assert slots.readonly and heat.readonly
    raster.decay(100)
    assert raster.at(5, 1)[1] == 155
    raster.erase(5, 1)
    assert raster.at(5, 1) == (0, 0)
    raster.clear()
    assert raster.at(0, 0) == (0, 0)


def test_regex_highlighter_language_and_theme_roles() -> None:
    theme = Theme()
    theme = replace(
        theme,
        content=replace(theme.content, code=Style(fg="white")),
        syntax=replace(
            theme.syntax,
            keyword=Style(fg="red"),
            builtin=Style(fg="magenta"),
            number=Style(fg="yellow"),
            comment=Style(fg="blue", italic=True),
        ),
    )
    engine = RegexHighlighter(theme=theme)
    assert isinstance(engine, Highlighter)
    line = engine.highlight("def print(42) # note", "python")[0]
    by_text = {segment.text: segment for segment in line.segments}
    assert by_text["def"].style.fg == "red"
    assert by_text["print"].style.fg == "magenta"
    assert by_text["42"].style.fg == "yellow"
    assert by_text["# note"].style.fg == "blue"
    assert by_text["# note"].style.italic
    plain = engine.highlight("def print(42)", "unknown")[0]
    assert all(segment.style.fg == "white" for segment in plain.segments)


def test_code_line_numbers_wrap_and_custom_highlighter() -> None:
    assert _surface(Code("x", line_numbers=True), 10, 2).rows[0].text.rstrip() == "1 x"
    measurement = Code(
        "one two three", line_numbers=False, wrap=WrapMode.WORD
    ).measure(Constraints(max_width=7))
    assert measurement.width <= 7
    assert measurement.height == 2

    class RecordingHighlighter:
        def __init__(self) -> None:
            self.args: tuple[str, str] | None = None

        def highlight(self, code: str, lang: str) -> list[Line]:
            self.args = (code, lang)
            return [Line.from_text(code.upper(), Style(fg="red"))]

    engine = RecordingHighlighter()
    code = Code("x", language="demo", line_numbers=False, highlighter=engine)
    assert _surface(code, 5, 1).rows[0].text.rstrip() == "X"
    assert engine.args == ("x", "demo")


def test_code_clicks_resolve_custom_highlighter_actions() -> None:
    class ActionHighlighter:
        def highlight(self, code: str, lang: str) -> list[Line]:
            return [Line((Segment(code, action="run"),))]

    seen: list[str] = []
    code = Code(
        "x",
        line_numbers=False,
        highlighter=ActionHighlighter(),
        on_action=seen.append,
    )
    _surface(code, 5, 1)
    assert code.on_click(Pos(x=0, y=0))
    assert seen == ["run"]


def test_markdown_inline_styles_links_and_optional_actions() -> None:
    markdown = Markdown(
        "`code` **bold** *em* ~~del~~ [go](https://example.test)"
    )
    row = _surface(markdown, 80, 2).rows[0]
    by_text = {segment.text: segment for segment in row.segments}
    assert by_text["code"].style.fg == Theme().content.inline_code.fg
    assert by_text["bold"].style.bold
    assert by_text["em"].style.italic
    assert by_text["del"].style.strike
    assert by_text["go"].style.underline
    assert by_text["go"].link == "https://example.test"
    assert by_text["go"].action == "https://example.test"

    plain = Markdown("[go](https://example.test)", actions=False)
    link = next(
        segment
        for segment in _surface(plain, 40, 1).rows[0].segments
        if segment.text == "go"
    )
    assert link.link == "https://example.test"
    assert link.action is None


def test_markdown_clicks_resolve_retained_action_spans() -> None:
    seen: list[str] = []
    markdown = Markdown("[go](https://example.test)", on_action=seen.append)
    _surface(markdown, 40, 1)
    assert markdown.on_click(Pos(x=0, y=0))
    assert seen == ["https://example.test"]
    assert not markdown.on_click(Pos(x=20, y=0))


def test_markdown_word_wrap_tables_and_nested_lists() -> None:
    paragraph = Markdown("one two three four", wrap=WrapMode.WORD)
    measurement = paragraph.measure(Constraints(max_width=9))
    assert measurement.width <= 9
    assert measurement.height >= 2
    assert Markdown("界界").measure(Constraints(max_width=10)).width == 4

    document = Markdown(
        "# Title\n\n- one\n  - child\n\n| A | B |\n| :--- | ---: |\n| x | y |"
    )
    text = _text(document, 50, 12)
    assert "# Title" in text
    assert "one" in text and "child" in text
    assert "A" in text and "B" in text and "x" in text and "y" in text
    assert any(
        row.text.startswith("  ") and "child" in row.text
        for row in _surface(document, 50, 12).rows
    )


def test_markdown_task_action_spans_are_optional() -> None:
    actionable = _surface(Markdown("- [x] done"), 30, 2).rows[0]
    assert any(segment.action == "todo:0" for segment in actionable.segments)
    plain = _surface(Markdown("- [x] done", actions=False), 30, 2).rows[0]
    assert all(segment.action is None for segment in plain.segments)


def test_diff_context_elision_and_line_number_gutter() -> None:
    before = "\n".join(f"L{index}" for index in range(20))
    after = "\n".join("CHANGED" if index in (2, 17) else f"L{index}" for index in range(20))
    compact = Diff(before, after, context=0, line_numbers=True)
    spacious = Diff(before, after, context=1, line_numbers=True)
    assert compact.measure(Constraints(max_width=80)).height == 7
    assert spacious.measure(Constraints(max_width=80)).height == 11
    text = _text(spacious, 80, 20)
    assert "…" in text
    assert "L10" not in text
    assert "3 - L2" in text
    assert Diff("a", "b", line_numbers=True).line_numbers


def test_sparkline_markers_height_state_and_domain() -> None:
    assert _text(Sparkline([0, 1], width=2, marker="cell", domain=(0, 1)), 2, 1) == "██"
    assert _text(Sparkline([0, 1], width=2, marker="half", domain=(0, 1)), 2, 1) == "▄▀"
    assert _text(Sparkline([0, 1], width=2, marker="braille", domain=(0, 1)), 2, 1) == "⡀⠈"
    assert _text(Sparkline([0, 1], width=2, height=2, marker="half"), 2, 2).count("\n") == 1

    automatic = Sparkline([2, 4], width=2, marker="half")
    fixed = Sparkline([2, 4], width=2, marker="half", domain=(0, 10))
    assert _text(automatic, 2, 1) == "▄▀"
    assert _text(fixed, 2, 1) == "▄▄"


def test_sparkline_state_and_set_values_invalidate() -> None:
    state = State([0, 1])
    spark = Sparkline(state, width=2, marker="half", domain=(0, 1))
    version = spark.node.version
    state.set([1, 0])
    assert spark.values == (1.0, 0.0)
    assert spark.node.version == version + 1

    imperative = Sparkline([0, 1], width=2)
    imperative.set_values([1, 0])
    assert imperative.values == (1.0, 0.0)
    with pytest.raises(ValueError):
        imperative.marker = "nope"
    with pytest.raises(ValueError):
        imperative.domain = (2, 1)


@pytest.mark.parametrize(
    "component",
    [
        DrawingCanvas(width=4, height=2),
        PixelCanvas(width=4, height=2),
        Code("x"),
        Markdown("text"),
        Diff("a", "b"),
        Sparkline([0, 1]),
    ],
)
def test_every_measure_respects_zero_max_height(component: object) -> None:
    measurement = component.measure(Constraints(max_width=20, max_height=0))  # type: ignore[attr-defined]
    assert measurement.height == 0
    assert 0 <= measurement.width <= 20


def test_measure_uses_display_width_for_wide_text() -> None:
    assert Code("界界", line_numbers=False).measure(Constraints(max_width=10)).width == 4
    assert Markdown("界界").measure(Constraints(max_width=10)).width == 4
    assert visible_width(GLYPHS.bar_full) == 1


def test_code_reuses_rendered_rows_until_an_input_changes() -> None:
    code = Code("one\ntwo", line_numbers=False)
    first = code._rows(40)
    assert code._rows(40) is first
    code.text = "three"
    assert code._rows(40) is not first


def test_pixel_canvas_theme_change_rebuilds_an_automatic_palette() -> None:
    canvas = PixelCanvas(width=1, height=1)
    before = canvas.palette.slots[1]
    canvas.theme = Theme.from_palette(ColorPalette(accent=Style(fg="#ff00ff")))
    assert canvas.palette.slots[1] != before


def test_content_measure_respects_minimum_constraints() -> None:
    constraints = Constraints(min_width=5, max_width=20, min_height=2, max_height=4)
    for component in (Code("x"), Markdown("x"), Diff("a", "b"), DrawingCanvas(width=1, height=1)):
        measurement = component.measure(constraints)
        assert measurement.fits(constraints)
