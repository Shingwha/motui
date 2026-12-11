"""Model-backed, virtualized tree component."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Tree", "TreeModel", "TreeNode", "TreeView"]


@dataclass(frozen=True, slots=True)
class TreeNode:
    """One immutable tree node value."""

    id: str
    label: str
    children: tuple[TreeNode, ...] = ()


class TreeModel:
    """Tree data, expanded ids, and selected node id."""

    def __init__(
        self,
        nodes: Sequence[TreeNode] | State[Sequence[TreeNode]],
        *,
        expanded: State[frozenset[str]] | None = None,
        selected: State[str | None] | None = None,
    ) -> None:
        self.nodes = nodes if isinstance(nodes, State) else State(nodes)
        self.expanded = expanded or State(frozenset())
        self.selected = selected or State(None)
        self.nodes.subscribe(self._ensure_selection)
        self.expanded.subscribe(self._ensure_selection)

    def _ensure_selection(self, _value: object) -> None:
        visible = tuple(self.visible())
        if not visible:
            self.selected.set(None)
        elif self.selected.get() not in {node.id for node, _depth in visible}:
            self.selected.set(visible[0][0].id)

    def visible(self) -> Iterator[tuple[TreeNode, int]]:
        """Yield visible ``(node, depth)`` pairs in display order."""
        expanded = self.expanded.get()

        def walk(nodes: Sequence[TreeNode], depth: int) -> Iterator[tuple[TreeNode, int]]:
            for node in nodes:
                yield node, depth
                if node.id in expanded and node.children:
                    yield from walk(node.children, depth + 1)

        yield from walk(self.nodes.get(), 0)

    def toggle(self, node_id: str) -> bool:
        expanded = set(self.expanded.get())
        if node_id in expanded:
            expanded.remove(node_id)
        else:
            expanded.add(node_id)
        self.expanded.set(frozenset(expanded))
        return True


class TreeView:
    """A virtualized tree view over a :class:`TreeModel`."""

    focusable = True
    activatable = True

    def __init__(
        self,
        model: TreeModel,
        *,
        max_rows: int | None = 20,
        on_activate: Callable[[TreeNode], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.model = model
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.model.nodes.subscribe(lambda _value: self.node.mark_dirty())
        self.model.expanded.subscribe(lambda _value: self.node.mark_dirty())
        self.model.selected.subscribe(lambda _value: self.node.mark_dirty())

    def _visible(self) -> tuple[tuple[TreeNode, int], ...]:
        return tuple(self.model.visible())

    @property
    def selected(self) -> TreeNode | None:
        selected = self.model.selected.get()
        return next((node for node, _depth in self._visible() if node.id == selected), None)

    def _selected_index(self) -> int:
        selected = self.model.selected.get()
        return next(
            (i for i, (node, _depth) in enumerate(self._visible()) if node.id == selected), 0
        )

    def _range(self, height: int) -> tuple[int, int]:
        visible = self._visible()
        if len(visible) <= height:
            return 0, len(visible)
        index = self._selected_index()
        start = max(0, min(index - height // 2, len(visible) - height))
        return start, start + height

    def measure(self, constraints: Constraints) -> Measurement:
        count = len(self._visible())
        height = min(count, self.max_rows) if self.max_rows is not None else count
        return Measurement(
            width=constraints.max_width, height=min(height, constraints.max_height or height)
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        visible = self._visible()
        if not visible:
            return False
        target = max(0, min(index, len(visible) - 1))
        return self.model.selected.set(visible[target][0].id)

    def select_id(self, node_id: str) -> bool:
        if any(node.id == node_id for node, _depth in self._visible()):
            return self.model.selected.set(node_id)
        return False

    def move(self, delta: int) -> bool:
        return self.select(self._selected_index() + delta)

    def activate(self) -> bool:
        visible = self._visible()
        index = self._selected_index()
        if not visible:
            return False
        node = visible[index][0]
        if self.on_activate:
            self.on_activate(node)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "up":
            return self.move(-1)
        if event.key == "down":
            return self.move(1)
        if event.key == "home":
            return self.select(0)
        if event.key == "end":
            return self.select(len(self._visible()) - 1)
        if event.key == "left":
            visible = self._visible()
            node = visible[self._selected_index()][0]
            return (
                self.model.toggle(node.id)
                if node.id in self.model.expanded.get()
                else self.move(-1)
            )
        if event.key == "right":
            visible = self._visible()
            node = visible[self._selected_index()][0]
            return (
                self.model.toggle(node.id)
                if node.children and node.id not in self.model.expanded.get()
                else self.move(1)
            )
        if event.key in ("enter", "space"):
            return self.activate()
        return False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        visible = self._visible()
        if not visible or box.rect.height <= 0:
            return
        start, stop = self._range(box.rect.height)
        for row, index in enumerate(range(start, stop)):
            node, depth = visible[index]
            marker = (
                "v"
                if node.id in self.model.expanded.get() and node.children
                else ">"
                if node.children
                else " "
            )
            selected = node.id == self.model.selected.get()
            style = (
                self.theme.text.base.merge(self.theme.rows.active)
                if selected
                else self.theme.text.base
            )
            text = f"{' ' * (depth * 2)}{marker} {node.label}"
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), text[: box.rect.width], style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Tree(TreeView):
    """Convenience tree over node values and a :class:`TreeModel`."""

    def __init__(
        self,
        nodes: Sequence[TreeNode],
        *,
        expanded: State[frozenset[str]] | None = None,
        selected: State[str | None] | None = None,
        max_rows: int | None = 20,
        on_activate: Callable[[TreeNode], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        super().__init__(
            TreeModel(nodes, expanded=expanded, selected=selected),
            max_rows=max_rows,
            on_activate=on_activate,
            theme=theme,
        )
