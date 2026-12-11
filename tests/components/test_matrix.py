"""MotUI 3 component-matrix and shared-model contracts."""

from __future__ import annotations

import pytest

from motui.components import (
    Collapsible,
    Column,
    ColumnSpec,
    Flow,
    Link,
    Notice,
    Option,
    RichText,
    ScrollModel,
    ShortcutBar,
    Split,
    StatusLine,
    TableModel,
    TableView,
    TextArea,
    ToastStack,
    Tooltip,
)
from motui.core import Axis, Constraints, KeyEvent, PasteEvent, Pos, Rect, Style
from motui.render import Renderer, Segment
from motui.scene import Scene


def test_option_requires_an_explicit_value_and_has_a_label_shortcut() -> None:
    with pytest.raises(TypeError):
        Option("missing")  # type: ignore[call-arg]
    assert Option("none", None).resolved_value is None
    assert Option.label("same").resolved_value == "same"


def test_table_selection_and_marks_follow_stable_row_ids() -> None:
    model = TableModel([("a", 1), ("b", 2)], id_key=lambda row: row[0])
    columns = [ColumnSpec("name", sort_key=lambda row: row[0], accessor=lambda row: row[0])]
    assert model.selected.get() == "a"
    assert model.sort_by(0, columns, reverse=True) is True
    assert model.selected.get() == "a"
    assert model.index_of("a") == 1
    model.selected.set("b")
    model.marked.set(frozenset({"a"}))
    assert model.row_at(model.index_of("b")) == ("b", 2)
    view = TableView(model, columns)
    surface = Renderer().render(Scene(view).layout(Rect(width=20, height=4)), 20, 4)
    assert "b" in surface.rows[2].text
    assert "('b'," not in surface.rows[2].text


def test_scroll_model_clamps_to_extent_and_viewport() -> None:
    model = ScrollModel()
    model.extent.set(10)
    model.viewport.set(4)
    assert model.scroll_to(99) is True
    assert model.offset.get() == 6
    model.viewport.set(20)
    assert model.offset.get() == 0


def test_rich_text_preserves_links_and_styles() -> None:
    rich = RichText([Segment("go", Style(fg="red"), link="https://example.com")])
    surface = Renderer().render(Scene(rich).layout(Rect(width=8, height=1)), 8, 1)
    assert surface.rows[0].segments[0].link == "https://example.com"
    assert surface.rows[0].segments[0].style.fg == "red"


def test_text_area_inserts_newlines_and_paste() -> None:
    area = TextArea()
    assert area.on_key(KeyEvent("enter")) is True
    assert area.on_paste(PasteEvent("x")) is True
    assert area.text.get() == "\nx"


def test_flow_split_and_collapsible_compose() -> None:
    split = Split(RichText([Segment("left")]), RichText([Segment("right")]), axis=Axis.X)
    tree = Scene(split).layout(Rect(width=12, height=1))
    assert tree.root.children[0].rect.width == 6
    assert isinstance(Flow([]), Column)
    section = Collapsible(RichText([Segment("body")]), title="Head")
    assert section.measure(Constraints(max_width=20)).height == 2
    section.toggle()
    assert section.measure(Constraints(max_width=20)).height == 1


def test_feedback_and_link_components_render_and_dispatch() -> None:
    calls: list[str] = []
    link = Link("docs", target="https://example.com", on_activate=lambda: calls.append("open"))
    assert link.on_key(KeyEvent("enter")) is True
    assert calls == ["open"]
    surface = Renderer().render(Scene(link).layout(Rect(width=8, height=1)), 8, 1)
    assert surface.rows[0].segments[0].link == "https://example.com"
    for component in (
        StatusLine(left=("ready",), right=("3",)),
        Notice("saved", level="success"),
        ShortcutBar([("^P", "commands")]),
    ):
        assert Renderer().render(Scene(component).layout(Rect(width=40, height=1)), 40, 1).rows


def test_toast_and_tooltip_use_explicit_host_time() -> None:
    toasts = ToastStack()
    toasts.add("saved", duration=1.0)
    assert toasts.is_open is True
    toasts.tick(0.5)
    assert toasts.is_open is True
    toasts.tick(0.6)
    assert toasts.is_open is False
    tooltip = Tooltip("hint", delay=0.5)
    tooltip.show(Pos(x=2, y=2))
    assert tooltip.is_open is False
    tooltip.tick(0.5)
    assert tooltip.is_open is True
