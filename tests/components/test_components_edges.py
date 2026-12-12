"""Edge contracts for stable list windows and width-aware components."""

from __future__ import annotations

import pytest

from motui.components import (
    Button,
    ColumnSpec,
    Input,
    List,
    ListModel,
    Notice,
    ProgressBar,
    Select,
    ShortcutBar,
    Slider,
    Spinner,
    StatusLine,
    TableModel,
    TableView,
    Text,
    Toggle,
)
from motui.core import Constraints, Pos, Rect, visible_width
from motui.render import Renderer
from motui.scene import Scene
from motui.state import State


def test_table_measure_fills_granted_width_but_reports_natural_content_width() -> None:
    table = TableView(
        TableModel([("a", "long value")]),
        [
            ColumnSpec("name", width=4),
            ColumnSpec("value", intrinsic=True, accessor=lambda row: row[1]),
        ],
    )
    measurement = table.measure(Constraints(max_width=30, max_height=10))
    assert measurement.width == 30
    assert table.natural_width == (4 + 2) + (len("long value") + 2) + 2 + 1
    assert table.natural_height == 5
    table.arrange(Rect(width=30, height=5), Constraints(max_width=30, max_height=5))
    assert table.content_width == 28


def test_list_accepts_repeated_values_and_keeps_window_on_selection() -> None:
    items = List(["same"] * 8, max_rows=3)
    scene = Scene(items)
    scene.layout(Rect(width=8, height=3))
    Renderer().render(scene.tree, 8, 3)
    items.select(7)
    Renderer().render(scene.tree, 8, 3)
    assert items._start == 5
    assert items.state.get() == 7


def test_zero_height_select_does_not_activate_hidden_rows() -> None:
    select = Select(["a", "b"])
    select.arrange(Rect(width=8, height=0), Constraints(max_width=8, max_height=0))
    assert select.on_click(Pos(x=0, y=0)) is False


def test_shortcut_bar_measure_includes_visible_inter_item_gaps() -> None:
    shortcuts = ShortcutBar([("Enter", "界"), ("Esc", "back")])
    expected = visible_width(" Enter 界 ") + 1 + visible_width(" Esc back ")
    assert shortcuts.measure(Constraints(max_width=40)).width == expected


def test_table_header_separator_does_not_sort_a_column() -> None:
    table = TableView(
        TableModel([("a", "b")]),
        [
            ColumnSpec("left", width=4, sort_key=lambda row: row[0]),
            ColumnSpec("right", width=4, sort_key=lambda row: row[1]),
        ],
    )
    table.arrange(Rect(width=11, height=4), Constraints(max_width=11, max_height=4))
    assert table.on_click(Pos(x=5, y=1)) is False
    assert table.model.sort_column is None


def test_measure_respects_minimum_constraints() -> None:
    for component in (Text("x"), Button("go", on_activate=lambda: None), Input()):
        measurement = component.measure(
            Constraints(min_width=5, max_width=10, min_height=2, max_height=4)
        )
        assert measurement.fits(Constraints(min_width=5, max_width=10, min_height=2, max_height=4))


def test_table_clear_sort_restores_the_original_row_order() -> None:
    model = TableModel([("b",), ("c",), ("a",)])
    columns = [ColumnSpec("value", sort_key=lambda row: row[0])]
    assert model.sort_by(0, columns) is True
    assert [row[0] for row in model.rows.get()] == ["a", "b", "c"]
    assert model.sort_by(0, columns, reverse=True) is True
    assert [row[0] for row in model.rows.get()] == ["c", "b", "a"]
    assert model.clear_sort() is True
    assert [row[0] for row in model.rows.get()] == ["b", "c", "a"]
    assert model.sort_column is None


def test_list_model_disambiguates_ids_without_colliding_with_real_ids() -> None:
    model = ListModel([("a",), ("a",), ("a#2",)], id_key=lambda row: row[0])
    assert len(set(model._ids)) == 3
    assert model.index_of("a#2") == 2


def test_list_selection_tracks_external_state_into_model() -> None:
    state = State(0)
    items = List(["a", "b", "c"], state)
    state.set(2)
    assert items.model.selected.get() == "c"
    assert items.state.get() == 2


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Button("go", on_activate=lambda: None),
        lambda: Input(),
        lambda: Toggle("toggle"),
        lambda: Slider(),
        lambda: ProgressBar(),
        lambda: Spinner(),
        lambda: StatusLine(left=("ready",)),
        lambda: Notice("notice"),
        lambda: ShortcutBar([("enter", "go")]),
    ],
)
def test_leaf_components_measure_zero_height_as_zero(factory) -> None:
    component = factory()
    measurement = component.measure(Constraints(max_width=20, max_height=0))
    assert measurement.height == 0
    assert Scene(component).layout(Rect(width=20, height=0)).root.rect.height == 0
