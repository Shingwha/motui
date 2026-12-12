"""Regression tests for reused component snapshots and row layouts."""

from __future__ import annotations

from collections.abc import Callable

from motui.components import ColumnSpec, TableModel, TableView, Tree, TreeNode
from motui.core import Constraints, KeyEvent, Pos, Rect
from motui.render import Canvas, Renderer
from motui.scene import Scene
from motui.state import State


def _count_visible(tree: Tree, operation: Callable[[], object]) -> int:
    original = tree._visible
    calls = 0

    def counted() -> tuple[tuple[TreeNode, int], ...]:
        nonlocal calls
        calls += 1
        return original()

    tree._visible = counted  # type: ignore[method-assign]
    operation()
    return calls


def test_tree_disabled_selection_reuses_one_visible_snapshot() -> None:
    nodes = [
        TreeNode(
            "root",
            "Root",
            tuple(TreeNode(f"n{index}", f"N{index}", disabled=True) for index in range(100)),
            disabled=True,
        )
    ]
    tree = Tree(nodes, expanded=State(frozenset({"root"})))
    tree.arrange(Rect(width=20, height=5), Constraints(max_width=20, max_height=5))

    assert _count_visible(tree, lambda: tree.select(0)) == 1


def test_tree_keyboard_and_click_reuse_one_visible_snapshot() -> None:
    nodes = [TreeNode("root", "Root", (TreeNode("leaf", "Leaf"),))]
    tree = Tree(nodes, expanded=State(frozenset({"root"})))
    tree.arrange(Rect(width=20, height=3), Constraints(max_width=20, max_height=3))

    assert _count_visible(tree, lambda: tree.on_key(KeyEvent("end"))) == 1
    assert tree.model.selected.get() == "leaf"
    assert _count_visible(tree, lambda: tree.on_click(Pos(x=0, y=1))) == 1


def test_tree_paint_reuses_one_visible_snapshot() -> None:
    tree = Tree(
        [TreeNode("root", "Root", (TreeNode("leaf", "Leaf"),))],
        expanded=State(frozenset({"root"})),
    )
    rect = Rect(width=20, height=3)
    box = tree.arrange(rect, Constraints(max_width=20, max_height=3))

    assert _count_visible(tree, lambda: tree.paint(box, Canvas(20, 3))) == 1


def test_wrapped_table_reuses_cell_layout_within_paint() -> None:
    calls = 0

    def accessor(row: tuple[str]) -> object:
        nonlocal calls
        calls += 1
        return row[0]

    table = TableView(
        TableModel([("aa bb cc",), ("x",)]),
        [ColumnSpec("value", width=3, wrap=True, accessor=accessor)],
    )
    tree = Scene(table).layout(Rect(width=7, height=9))
    Renderer().render(tree, 7, 9)

    # Measure and paint each read the two wrapped rows once; paint reuses its
    # height/wrapping pass instead of invoking the accessor again for text.
    assert calls == 4


def test_table_paint_computes_column_widths_once() -> None:
    table = TableView(TableModel([("a",), ("b",)]), [ColumnSpec("value", width=4)])
    rect = Rect(width=12, height=7)
    box = table.arrange(rect, Constraints(max_width=12, max_height=7))
    original = table._column_widths
    calls = 0

    def counted(total: int) -> list[int]:
        nonlocal calls
        calls += 1
        return original(total)

    table._column_widths = counted  # type: ignore[method-assign]
    table.paint(box, Canvas(12, 7))

    assert calls == 1
