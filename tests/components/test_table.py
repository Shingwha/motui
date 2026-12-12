"""Legacy full-grid geometry, styling, sizing, and hit contracts for tables."""

from __future__ import annotations

from dataclasses import replace

from motui.components import ColumnSpec, Table, TableModel, TableView
from motui.core import (
    DEFAULT_THEME,
    BorderStyles,
    Constraints,
    Pos,
    Rect,
    RowStyles,
    Style,
    TextStyles,
)
from motui.render import Renderer
from motui.scene import Scene


def test_table_paints_full_grid_without_stretching_or_empty_data_rows() -> None:
    rows = [("a", "1"), ("b", "2")]
    table = TableView(
        TableModel(rows),
        [
            ColumnSpec("name", accessor=lambda row: row[0]),
            ColumnSpec("value", accessor=lambda row: row[1]),
        ],
    )
    surface = Renderer().render(Scene(table).layout(Rect(width=30, height=12)), 30, 12)

    assert table.natural_width == 16
    assert table.natural_height == 7
    assert [row.text.rstrip() for row in surface.rows[:7]] == [
        "┌──────┬───────┐",
        "│ name │ value │",
        "├──────┼───────┤",
        "│ a    │ 1     │",
        "├──────┼───────┤",
        "│ b    │ 2     │",
        "└──────┴───────┘",
    ]
    assert all(row.text == " " * 30 for row in surface.rows[7:])


def test_table_keeps_grid_header_and_data_styles_separate() -> None:
    grid = Style(fg="red")
    muted = Style(fg="green")
    base = Style(fg="blue")
    selected = Style(bg="bright_black")
    theme = replace(
        DEFAULT_THEME,
        borders=BorderStyles(grid=grid),
        text=TextStyles(base=base, muted=muted),
        rows=RowStyles(selected=selected),
    )
    table = TableView(
        TableModel([("a",), ("b",)]),
        [ColumnSpec("value", accessor=lambda row: row[0])],
        theme=theme,
    )
    surface = Renderer().render(Scene(table).layout(Rect(width=12, height=7)), 12, 7)

    header = surface.rows[1].segments
    assert header[0].style == grid
    assert header[1].style == muted
    assert header[2].style == grid
    data = surface.rows[3].segments
    assert data[0].style == grid
    assert data[1].style == base
    assert data[2].style == grid
    assert surface.rows[4].segments[0].style == grid
    assert surface.rows[6].segments[0].style == grid

    table.select(0)
    surface = Renderer().render(Scene(table).layout(Rect(width=12, height=7)), 12, 7)
    assert surface.rows[3].segments[1].style == selected.merge(base)


def test_table_column_widths_shrink_proportionally_without_stretching() -> None:
    table = TableView(
        TableModel([("a", "b")]),
        [
            ColumnSpec("left", width=10, min_width=4),
            ColumnSpec("right", width=20, min_width=4),
        ],
    )

    assert table.natural_width == (10 + 2) + (20 + 2) + 2 + 1
    assert table._column_widths(100) == [10, 20]
    assert table._column_widths(20) == [5, 10]
    assert table._column_widths(16) == [4, 7]
    assert table._column_widths(7) == [4, 4]


def test_table_wrapped_records_pay_for_content_lines_and_separators() -> None:
    table = TableView(
        TableModel([("aa bb cc",), ("x",)]),
        [ColumnSpec("value", width=3, wrap=True, accessor=lambda row: row[0])],
    )
    assert table.natural_height == 9
    assert table.measure(Constraints(max_width=7, max_height=20)).height == 9
    surface = Renderer().render(Scene(table).layout(Rect(width=7, height=9)), 7, 9)

    assert [row.text for row in surface.rows] == [
        "┌─────┐",
        "│ val │",
        "├─────┤",
        "│ aa  │",
        "│ bb  │",
        "│ cc  │",
        "├─────┤",
        "│ x   │",
        "└─────┘",
    ]
    assert table._visible_rows(Rect(width=7, height=9))[1] == [(0, 0, 3), (1, 4, 1)]


def test_empty_table_has_no_blank_data_record() -> None:
    table = Table([], headers=["value"])
    surface = Renderer().render(Scene(table).layout(Rect(width=10, height=8)), 10, 8)

    assert table.natural_height == 4
    assert table._visible_rows(Rect(width=10, height=8)) == (0, [])
    assert [row.text.rstrip() for row in surface.rows[:4]] == [
        "┌───────┐",
        "│ value │",
        "├───────┤",
        "└───────┘",
    ]
    assert all(row.text == " " * 10 for row in surface.rows[4:])


def test_table_convenience_constructor_reads_positional_and_scalar_rows() -> None:
    rows: list[tuple[str, int] | list[str | int]] = [("a", 1), ["b", 2]]
    table = Table(rows, headers=["name", "value"])
    assert table._text(table.columns[0], rows[0]) == "a"
    assert table._text(table.columns[1], rows[0]) == "1"
    assert table._text(table.columns[0], rows[1]) == "b"
    assert table._text(table.columns[1], rows[1]) == "2"

    scalar = Table(["a", "b"], headers=["value"])
    assert scalar._text(scalar.columns[0], "a") == "a"
    assert scalar._text(scalar.columns[0], "b") == "b"

    explicit = TableView(TableModel([("a", 1)]), [ColumnSpec("row")])
    assert explicit._text(explicit.columns[0], ("a", 1)) == "('a', 1)"
    accessed = TableView(
        TableModel([("a", 1)]),
        [ColumnSpec("row", accessor=lambda row: row[1])],
    )
    assert accessed._text(accessed.columns[0], ("a", 1)) == "1"


def test_table_click_and_hover_skip_rules_and_start_data_at_y_three() -> None:
    table = TableView(
        TableModel([("b",), ("a",)]),
        [ColumnSpec("value", width=2, sort_key=lambda row: row[0], accessor=lambda row: row[0])],
    )
    table.arrange(Rect(width=7, height=9), Constraints(max_width=7, max_height=9))

    assert table.on_click(Pos(x=1, y=2)) is False
    assert table.on_click(Pos(x=1, y=5)) is True
    assert table.model.selected.get() == "('a',)"
    assert table.on_click(Pos(x=1, y=3)) is True
    assert table.model.selected.get() == "('b',)"
    assert table.on_hover(Pos(x=1, y=4)) is False
    assert table.hovered is None
    assert table.on_hover(Pos(x=1, y=5)) is True
    assert table.hovered == 1
    assert table.on_click(Pos(x=1, y=4)) is False
    assert table.on_click(Pos(x=1, y=6)) is False
    assert table.on_click(Pos(x=1, y=7)) is False
    assert table.on_click(Pos(x=1, y=1)) is True
    assert (table.model.sort_column, table.model.sort_reverse) == (0, False)


def test_table_virtualization_only_reads_visible_rows_for_ten_thousand_rows() -> None:
    rows = tuple((index, "x") for index in range(10_000))
    calls = 0

    def accessor(row: tuple[int, str]) -> object:
        nonlocal calls
        calls += 1
        return row[1]

    table = TableView(TableModel(rows), [ColumnSpec("value", accessor=accessor)])
    assert table.natural_width == 9
    assert table.natural_height == 43
    calls = 0
    tree = Scene(table).layout(Rect(width=9, height=7))
    Renderer().render(tree, 9, 7)

    assert calls == 2
    assert table._start == 0
    assert table._visible_range(tree.root.rect) == (0, 2)
    table.select(9_999)
    Renderer().render(tree, 9, 7)
    assert calls == 4
    assert table._start == 9_998
