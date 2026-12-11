"""Model-backed, virtualized table components with stable row ids."""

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

__all__ = ["ColumnSpec", "Table", "TableModel", "TableView"]


def _default_row_id(row: object) -> str:
    value = getattr(row, "id", None)
    return str(value) if value is not None else str(row)


@dataclass(frozen=True, slots=True)
class ColumnSpec[T]:
    """One table column definition."""

    title: str
    width: int | None = None
    align: str = "left"
    sort_key: Callable[[T], Any] | None = None
    accessor: Callable[[T], object] | None = None


class TableModel[T]:
    """Rows, stable ids, selection, marks, and sorting for a table."""

    def __init__(
        self,
        rows: Sequence[T] | State[Sequence[T]],
        *,
        id_key: Callable[[T], str] | None = None,
        selected: State[str | None] | None = None,
        marked: State[frozenset[str]] | None = None,
    ) -> None:
        self.rows = rows if isinstance(rows, State) else State(rows)
        self.id_key = id_key or _default_row_id
        self.selected = selected or State(None)
        self.marked = marked or State(frozenset())
        self.sort_column: int | None = None
        self.sort_reverse = False
        self._ids: tuple[str, ...] = ()
        self.rows.subscribe(self._sync_ids)
        self._sync_ids(self.rows.get())

    def _sync_ids(self, _value: object) -> None:
        ids = tuple(self.id_key(row) for row in self.rows.get())
        if len(set(ids)) != len(ids):
            raise ValueError("table row ids must be unique")
        self._ids = ids
        if self.selected.get() not in ids:
            self.selected.set(ids[0] if ids else None)
        marked = self.marked.get().intersection(ids)
        if marked != self.marked.get():
            self.marked.set(marked)

    def id_at(self, index: int) -> str | None:
        return self._ids[index] if 0 <= index < len(self._ids) else None

    def index_of(self, row_id: str | None) -> int | None:
        if row_id is None:
            return None
        try:
            return self._ids.index(row_id)
        except ValueError:
            return None

    def row_at(self, index: int) -> T | None:
        values = self.rows.get()
        return values[index] if 0 <= index < len(values) else None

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

    @property
    def selected(self) -> T | None:
        index = self.model.index_of(self.model.selected.get())
        return self.model.row_at(index) if index is not None else None

    def _inner_height(self, rect: Rect) -> int:
        return max(0, rect.height - 3)

    def _visible_range(self, rect: Rect) -> tuple[int, int]:
        count = len(self._values())
        height = self._inner_height(rect)
        if count <= height:
            return 0, count
        selected = self.model.index_of(self.model.selected.get()) or 0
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
        target = max(0, min(index, count - 1)) if count else None
        return self.model.selected.set(self.model.id_at(target) if target is not None else None)

    def select_id(self, row_id: str) -> bool:
        return self.model.selected.set(row_id) if self.model.index_of(row_id) is not None else False

    def move(self, delta: int) -> bool:
        index = self.model.index_of(self.model.selected.get()) or 0
        return self.select(index + delta)

    def toggle_marked(self) -> bool:
        row_id = self.model.selected.get()
        if row_id is None:
            return False
        marked = set(self.model.marked.get())
        if row_id in marked:
            marked.remove(row_id)
        else:
            marked.add(row_id)
        self.model.marked.set(frozenset(marked))
        return True

    def activate(self) -> bool:
        row = self.selected
        if row is None:
            return False
        if self.on_activate:
            self.on_activate(row)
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
        selected_id = self.model.selected.get()
        for row, index in enumerate(range(start, stop)):
            y = rect.y + 2 + row
            if y >= rect.bottom - 1:
                break
            cells: list[str] = []
            for spec, width in zip(self.columns, widths, strict=True):
                value = spec.accessor(values[index]) if spec.accessor is not None else values[index]
                cells.append(self._fit(str(value), width, spec.align))
            line = "│" + "│".join(cells) + "│"
            row_style = self.theme.text.base
            row_id = self.model.id_at(index)
            if row_id == selected_id:
                row_style = row_style.merge(self.theme.rows.active)
            elif row_id in self.model.marked.get():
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


class Table[T](TableView[T]):
    """Convenience table over rows, headers, and a :class:`TableModel`."""

    def __init__(
        self,
        rows: Sequence[T],
        columns: Sequence[ColumnSpec[T]] | None = None,
        *,
        headers: Sequence[str] | None = None,
        max_rows: int | None = 20,
        on_activate: Callable[[T], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        if columns is None:
            labels = tuple(headers) if headers is not None else ("value",)
            columns = tuple(ColumnSpec(label) for label in labels)
        super().__init__(
            TableModel(rows),
            columns,
            max_rows=max_rows,
            on_activate=on_activate,
            theme=theme,
        )
