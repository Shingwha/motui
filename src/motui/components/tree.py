"""Model-backed, virtualized tree component with stable node ids."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Styles,
    Theme,
    fit_text,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Tree", "TreeModel", "TreeNode", "TreeView"]


@dataclass(frozen=True, slots=True)
class TreeNode:
    """One immutable tree node value; ids are unique across the whole tree."""

    id: str
    label: str
    children: tuple[TreeNode, ...] = ()
    disabled: bool = False


class TreeModel:
    """Tree data, expanded ids, filtering, and stable selected node id."""

    def __init__(
        self,
        nodes: Sequence[TreeNode] | State[Sequence[TreeNode]],
        *,
        expanded: State[frozenset[str]] | None = None,
        selected: State[str | None] | None = None,
        query: State[str] | None = None,
    ) -> None:
        self.nodes = nodes if isinstance(nodes, State) else State(nodes)
        self.expanded = expanded or State(frozenset())
        self.selected = selected or State(None)
        self.query = query or State("")
        self._validate(self.nodes.get())
        self.nodes.subscribe(self._nodes_changed)
        self.expanded.subscribe(self._ensure_selection)
        self.query.subscribe(self._ensure_selection)
        self._ensure_selection(self.nodes.get())

    @staticmethod
    def _validate(nodes: Sequence[TreeNode]) -> None:
        ids: set[str] = set()

        def walk(values: Sequence[TreeNode]) -> None:
            for node in values:
                if node.id in ids:
                    raise ValueError(f"duplicate tree node id: {node.id!r}")
                ids.add(node.id)
                walk(node.children)

        walk(nodes)

    def _nodes_changed(self, value: object) -> None:
        self._validate(self.nodes.get())
        self._ensure_selection(value)

    def _ensure_selection(self, _value: object) -> None:
        visible = tuple(self.visible())
        selectable = [node.id for node, _depth in visible if not node.disabled]
        if self.selected.get() not in selectable:
            self.selected.set(selectable[0] if selectable else None)

    def visible(self) -> Iterator[tuple[TreeNode, int]]:
        """Yield matching nodes and their ancestors in display order."""
        expanded = self.expanded.get()
        query = self.query.get().strip().casefold()

        def matches(nodes: Sequence[TreeNode]) -> set[str]:
            found: set[str] = set()

            def walk(values: Sequence[TreeNode]) -> bool:
                any_match = False
                for node in values:
                    child_match = walk(node.children)
                    if query in node.label.casefold() or child_match:
                        found.add(node.id)
                        any_match = True
                return any_match

            walk(nodes)
            return found

        matching = matches(self.nodes.get()) if query else None

        def walk(nodes: Sequence[TreeNode], depth: int) -> Iterator[tuple[TreeNode, int]]:
            for node in nodes:
                if matching is not None and node.id not in matching:
                    continue
                yield node, depth
                if (matching is not None or node.id in expanded) and node.children:
                    yield from walk(node.children, depth + 1)

        yield from walk(self.nodes.get(), 0)

    def toggle(self, node_id: str) -> bool:
        if not any(node.id == node_id for node, _depth in self.visible()):
            return False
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
        on_select: Callable[[TreeNode], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.model = model
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.on_select = on_select
        self.disabled = disabled
        self.focused = False
        self.hovered: str | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._start: int | None = None
        self._rect = Rect(width=1, height=0)
        self._typeahead = ""
        self._typeahead_anchor: str | None = None
        self.model.nodes.subscribe(lambda _value: self.node.mark_dirty())
        self.model.expanded.subscribe(lambda _value: self.node.mark_dirty())
        self.model.selected.subscribe(self._selected_changed)
        self.model.query.subscribe(lambda _value: self.node.mark_dirty())

    def _visible(self) -> tuple[tuple[TreeNode, int], ...]:
        return tuple(self.model.visible())

    def _selected_changed(self, node_id: str | None) -> None:
        self.node.mark_dirty()
        node = self.selected
        if node is not None and self.on_select:
            self.on_select(node)

    @property
    def selected(self) -> TreeNode | None:
        selected = self.model.selected.get()
        return next((node for node, _depth in self._visible() if node.id == selected), None)

    def set_filter(self, text: str) -> None:
        self.model.query.set(text)
        self._typeahead = ""
        self._start = None
        self.node.mark_dirty()

    def _selected_index(self) -> int:
        selected = self.model.selected.get()
        return next(
            (i for i, (node, _depth) in enumerate(self._visible()) if node.id == selected), 0
        )

    def _range(self, height: int) -> tuple[int, int]:
        visible = self._visible()
        if len(visible) <= height:
            return 0, len(visible)
        if self._start is not None:
            start = max(0, min(self._start, len(visible) - height))
            return start, start + height
        index = self._selected_index()
        start = max(0, min(index - height // 2, len(visible) - height))
        return start, start + height

    def measure(self, constraints: Constraints) -> Measurement:
        count = len(self._visible())
        height = min(count, self.max_rows) if self.max_rows is not None else count
        return Measurement(
            width=constraints.max_width,
            height=min(
                height, (constraints.max_height if constraints.max_height is not None else height)
            ),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        self._start = None
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        if self.disabled:
            return False
        visible = self._visible()
        target = max(0, min(index, len(visible) - 1))
        while 0 <= target < len(visible):
            node = visible[target][0]
            if not node.disabled:
                return self.model.selected.set(node.id)
            target += 1 if index >= self._selected_index() else -1
        return False

    def select_id(self, node_id: str) -> bool:
        if self.disabled:
            return False
        node = next((node for node, _depth in self._visible() if node.id == node_id), None)
        return node is not None and not node.disabled and self.model.selected.set(node_id)

    def move(self, delta: int) -> bool:
        return self.select(self._selected_index() + delta)

    def activate(self) -> bool:
        node = self.selected
        if self.disabled or node is None or node.disabled:
            return False
        if self.on_activate:
            self.on_activate(node)
        return True

    def typeahead(self, text: str) -> bool:
        """Select the next enabled node whose label starts with typed text."""
        if self.disabled or not text:
            return False
        visible = self._visible()
        enabled = [
            (index, node) for index, (node, _depth) in enumerate(visible) if not node.disabled
        ]
        if not enabled:
            return False
        typed = text if len(text) > 1 else self._typeahead + text
        anchor = self.model.selected.get()
        if typed == text or self._typeahead != text[:-1]:
            anchor = self._typeahead_anchor
        folded = typed.casefold()
        ordered = enabled
        if anchor is not None:
            position = next(
                (i for i, (_index, node) in enumerate(enabled) if node.id == anchor), -1
            )
            if position >= 0:
                ordered = enabled[position + 1 :] + enabled[: position + 1]
        match = next(
            (node for _index, node in ordered if node.label.casefold().startswith(folded)), None
        )
        if match is None:
            return False
        self._typeahead = typed
        self._typeahead_anchor = match.id
        self.model.selected.set(match.id)
        self._start = None
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
        if event.key == "up":
            return self.move(-1)
        if event.key == "down":
            return self.move(1)
        if event.key == "home":
            return self.select(0)
        if event.key == "end":
            return self.select(len(self._visible()) - 1)
        node = self.selected
        if node is None or node.disabled:
            return False
        if event.key == "left":
            return (
                self.model.toggle(node.id)
                if node.id in self.model.expanded.get()
                else self.move(-1)
            )
        if event.key == "right":
            return (
                self.model.toggle(node.id)
                if node.children and node.id not in self.model.expanded.get()
                else self.move(1)
            )
        if event.key in ("enter", "space"):
            return self.activate()
        if event.char and not event.modifiers and event.char.isprintable():
            return self.typeahead(event.char)
        return False

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        visible = self._visible()
        start, stop = self._range(self._rect.height)
        index = start + pos.y
        if not start <= index < stop or index >= len(visible):
            return False
        node, depth = visible[index]
        if node.disabled:
            return False
        if node.children and pos.x <= depth * 2 + 1:
            self.model.toggle(node.id)
            self.model.selected.set(node.id)
            return True
        self.model.selected.set(node.id)
        self.activate()
        return True

    def on_hover(self, pos: Pos) -> bool:
        visible = self._visible()
        start, stop = self._range(self._rect.height)
        index = start + pos.y
        hovered = visible[index][0].id if start <= index < stop else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        visible = self._visible()
        if not visible or box.rect.height <= 0:
            return
        start, stop = self._range(box.rect.height)
        self._start = start
        for row, index in enumerate(range(start, stop)):
            node, depth = visible[index]
            marker = (
                self.glyphs.fold_open
                if node.id in self.model.expanded.get() and node.children
                else self.glyphs.fold_closed
                if node.children
                else " "
            )
            selected = node.id == self.model.selected.get()
            style = self.theme.text.base.merge(
                self.theme.rows.band(
                    active=selected and self.focused,
                    selected=selected,
                    hovered=node.id == self.hovered,
                    disabled=node.disabled or self.disabled,
                )
            )
            if node.disabled or self.disabled:
                style = style.merge(self.theme.text.disabled)
            text = f"{' ' * (depth * 2)}{marker} {node.label}"
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + row),
                fit_text(text, box.rect.width),
                style,
            )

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
        on_select: Callable[[TreeNode], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        super().__init__(
            TreeModel(nodes, expanded=expanded, selected=selected),
            max_rows=max_rows,
            on_activate=on_activate,
            on_select=on_select,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
