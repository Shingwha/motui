"""Model-backed, virtualized table component."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from ..core import (
    DEFAULT_THEME,
    Border,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["ColumnSpec", "TableModel", "TableView"]


@dataclass(frozen=True, slots=True)
class ColumnSpec[T]:
    """One table column definition."""

    title: str
    width: int | None = None
    align: str = "left"
    sort_key: Callable[[T], Any] | None = None


class TableModel[T]:
    """Rows, selection, marks, and sorting for a table."""

    def __init__(
        self,
        rows: Sequence[T] | State[Sequence[T]],
        *,
        selected: State[int] | None = None,
        marked: State[frozenset[int]] | None = None,
    ) -> None:
        self.rows = rows if isinstance(rows, State) else State(rows)
        self.selected = selected or State(0)
        self.marked = marked or State(frozenset())
        self.sort_column: int | None = None
        self.sort_reverse = False
        self.rows.subscribe(self._clamp)
        self.selected.subscribe(self._clamp)

    def _clamp(self, _value: object) -> None:
        count = len(self.rows.get())
        target = max(0, min(self.selected.get(), count - 1)) if count else 0
        if target != self.selected.get():
            self.selected.set(target)

    def sort_by(
        self, column: int, columns: Sequence[ColumnSpec[T]], *, reverse: bool = False
    ) -> bool:
        if not self.rows.get() or not 0 <= column < len(columns):
            return False
        spec = columns[column]
        key: Callable[[T], Any] = spec.sort_key or (lambda item: str(item))
        ordered = sorted(self.rows.get(), key=key, reverse=reverse)
        if list(ordered) == list(self.rows.get()):
            return False
        self.rows.set(tuple(ordered))
        self.sort_column = column
        self.sort_reverse = reverse
        return True


class TableView[T]:
    """A virtualized table with a complete four-sided default border."""

    focusable = True
    activatable = True

    def __init__(
        self,
        model: TableModel[T],
        columns: Sequence[ColumnSpec[T]],
        *,
        max_rows: int | None = 20,
        on_activate: Callable[[T], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        if not columns:
            raise ValueError("table needs at least one column")
        self.model = model
        self.columns = tuple(columns)
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.model.rows.subscribe(lambda _value: self.node.mark_dirty())
        self.model.selected.subscribe(lambda _value: self.node.mark_dirty())
        self.model.marked.subscribe(lambda _value: self.node.mark_dirty())

    def _values(self) -> Sequence[T]:
        return self.model.rows.get()

    def _inner_height(self, rect: Rect) -> int:
        return max(0, rect.height - 3)

    def _visible_range(self, rect: Rect) -> tuple[int, int]:
        count = len(self._values())
        height = self._inner_height(rect)
        if count <= height:
            return 0, count
        selected = self.model.selected.get()
        start = max(0, min(selected - height // 2, count - height))
        return start, start + height

    def measure(self, constraints: Constraints) -> Measurement:
        count = len(self._values())
        height = min(count, self.max_rows) if self.max_rows is not None else count
        return Measurement(
            width=constraints.max_width,
            height=min(height + 3, constraints.max_height or height + 3),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        count = len(self._values())
        target = max(0, min(index, count - 1)) if count else 0
        return self.model.selected.set(target)

    def move(self, delta: int) -> bool:
        return self.select(self.model.selected.get() + delta)

    def toggle_marked(self) -> bool:
        index = self.model.selected.get()
        if not self._values():
            return False
        marked = set(self.model.marked.get())
        if index in marked:
            marked.remove(index)
        else:
            marked.add(index)
        self.model.marked.set(frozenset(marked))
        return True

    def activate(self) -> bool:
        values = self._values()
        index = self.model.selected.get()
        if not values or not 0 <= index < len(values):
            return False
        if self.on_activate:
            self.on_activate(values[index])
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "up":
            return self.move(-1)
        if event.key == "down":
            return self.move(1)
        if event.key == "home":
            return self.select(0)
        if event.key == "end":
            return self.select(len(self._values()) - 1)
        if event.key == "space":
            return self.toggle_marked()
        if event.key == "enter":
            return self.activate()
        return False

    def on_click(self, pos: Pos) -> bool:
        row = pos.y - 2
        start, _stop = self._visible_range(Rect(width=pos.x + 1, height=pos.y + 3))
        index = start + row
        if 0 <= index < len(self._values()):
            self.select(index)
            return True
        return False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        rect = box.rect
        if rect.width < 3 or rect.height < 3:
            return
        border = Border.square()
        style = self.theme.borders.grid
        canvas.write(Pos(x=rect.x, y=rect.y), border.top_left, style)
        canvas.write(Pos(x=rect.x + 1, y=rect.y), border.top * (rect.width - 2), style)
        canvas.write(Pos(x=rect.right - 1, y=rect.y), border.top_right, style)
        canvas.write(Pos(x=rect.x, y=rect.bottom - 1), border.bottom_left, style)
        canvas.write(Pos(x=rect.x + 1, y=rect.bottom - 1), border.bottom * (rect.width - 2), style)
        canvas.write(Pos(x=rect.right - 1, y=rect.bottom - 1), border.bottom_right, style)
        for y in range(rect.y + 1, rect.bottom - 1):
            canvas.write(Pos(x=rect.x, y=y), border.left, style)
            canvas.write(Pos(x=rect.right - 1, y=y), border.right, style)

        inner_width = max(0, rect.width - 2)
        widths = self._column_widths(inner_width)
        header = (
            "│"
            + "│".join(
                self._fit(spec.title, width, spec.align)
                for spec, width in zip(self.columns, widths, strict=True)
            )
            + "│"
        )
        canvas.write(Pos(x=rect.x, y=rect.y + 1), header[: rect.width], self.theme.text.muted)

        start, stop = self._visible_range(rect)
        values = self._values()
        for row, index in enumerate(range(start, stop)):
            y = rect.y + 2 + row
            if y >= rect.bottom - 1:
                break
            cells: list[str] = []
            for spec, width in zip(self.columns, widths, strict=True):
                value = values[index]
                cells.append(self._fit(str(value), width, spec.align))
            line = "│" + "│".join(cells) + "│"
            row_style = self.theme.text.base
            if index == self.model.selected.get():
                row_style = row_style.merge(self.theme.rows.active)
            elif index in self.model.marked.get():
                row_style = row_style.merge(self.theme.rows.marked)
            canvas.write(Pos(x=rect.x, y=y), line[: rect.width], row_style)

    def _column_widths(self, total: int) -> list[int]:
        count = len(self.columns)
        if total <= count + 1:
            return [0] * count
        available = total - count - 1
        fixed = [spec.width or 0 for spec in self.columns]
        if sum(fixed) <= available:
            remaining = available - sum(fixed)
            return [
                width or remaining // max(1, count - sum(1 for w in fixed if w)) for width in fixed
            ]
        return [max(1, available // count)] * count

    @staticmethod
    def _fit(text: str, width: int, align: str) -> str:
        if width <= 0:
            return ""
        clipped = text[:width]
        if align == "right":
            return clipped.rjust(width)
        if align == "center":
            return clipped.center(width)
        return clipped.ljust(width)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
