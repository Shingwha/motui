"""Model-backed, virtualized table components with stable row ids."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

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
    ellipsize_tail,
    fit_text,
    visible_width,
    wrap_text,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["ColumnSpec", "Table", "TableModel", "TableView"]


def _default_row_id(row: object) -> str:
    value = getattr(row, "id", None)
    return str(value) if value is not None else str(row)


@dataclass(frozen=True, slots=True)
class ColumnSpec[T]:
    """One table column, optionally sized from its content and wrapped."""

    title: str
    width: int | None = None
    align: str = "left"
    sort_key: Callable[[T], Any] | None = None
    accessor: Callable[[T], object] | None = None
    min_width: int = 1
    max_width: int | None = None
    intrinsic: bool = False
    wrap: bool = False
    overflow: str = "ellipsis"

    def __post_init__(self) -> None:
        if self.overflow not in {"clip", "ellipsis", "overflow"}:
            raise ValueError(f"unknown overflow mode: {self.overflow!r}")
        if self.min_width < 0 or (self.max_width is not None and self.max_width < self.min_width):
            raise ValueError("invalid column width bounds")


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
        self._unsorted_rows: tuple[T, ...] | None = None
        self._sorting = False
        self.rows.subscribe(self._sync_ids)
        self._sync_ids(self.rows.get())

    def _sync_ids(self, _value: object) -> None:
        if not self._sorting and self._unsorted_rows is not None:
            self._unsorted_rows = None
            self.sort_column = None
            self.sort_reverse = False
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
        if not 0 <= column < len(columns):
            return False
        spec = columns[column]
        key: Callable[[T], Any] = spec.sort_key or (lambda item: str(item))
        ordered = sorted(self.rows.get(), key=key, reverse=reverse)
        if self._unsorted_rows is None:
            self._unsorted_rows = tuple(self.rows.get())
        self.sort_column = column
        self.sort_reverse = reverse
        if list(ordered) == list(self.rows.get()):
            return False
        self._sorting = True
        try:
            self.rows.set(tuple(ordered))
        finally:
            self._sorting = False
        return True

    def clear_sort(self) -> bool:
        changed = self.sort_column is not None or self._unsorted_rows is not None
        if self._unsorted_rows is not None:
            self._sorting = True
            try:
                self.rows.set(self._unsorted_rows)
            finally:
                self._sorting = False
        self._unsorted_rows = None
        self.sort_column = None
        self.sort_reverse = False
        return changed


class TableView[T]:
    """A virtualized table with complete width and retained-range hit testing."""

    focusable = True
    activatable = True

    def __init__(
        self,
        model: TableModel[T],
        columns: Sequence[ColumnSpec[T]],
        *,
        max_rows: int | None = 20,
        on_activate: Callable[[T], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        if not columns:
            raise ValueError("table needs at least one column")
        self.model = model
        self.columns = tuple(columns)
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._start: int | None = None
        self._rect = Rect(width=3, height=3)
        self._width_version = -1
        self._width_cache: dict[int, int] = {}
        self.model.rows.subscribe(lambda _value: self.node.mark_dirty())
        self.model.selected.subscribe(lambda _value: self.node.mark_dirty())
        self.model.marked.subscribe(lambda _value: self.node.mark_dirty())

    def _values(self) -> Sequence[T]:
        return self.model.rows.get()

    @property
    def selected(self) -> T | None:
        index = self.model.index_of(self.model.selected.get())
        return self.model.row_at(index) if index is not None else None

    @property
    def content_width(self) -> int:
        """The currently arranged inner width, including cell separators."""
        return max(0, self._rect.width - 2)

    def _text(self, spec: ColumnSpec[T], row: T) -> str:
        value = spec.accessor(row) if spec.accessor is not None else row
        return str(value)

    def _natural_column_width(self, spec: ColumnSpec[T]) -> int:
        if spec.width is not None:
            width = spec.width
        else:
            width = self._intrinsic_width(spec)
            if not spec.intrinsic:
                width = max(width, 1)
        return max(
            spec.min_width,
            min(width, spec.max_width) if spec.max_width is not None else width,
        )

    def _intrinsic_width(self, spec: ColumnSpec[T]) -> int:
        version = self.model.rows.version
        if version != self._width_version:
            self._width_version = version
            self._width_cache.clear()
        key = id(spec)
        width = self._width_cache.get(key)
        if width is None:
            width = max(
                visible_width(spec.title),
                max((visible_width(self._text(spec, row)) for row in self._values()), default=0),
            )
            self._width_cache[key] = width
        return width

    @property
    def natural_width(self) -> int:
        """Width needed by headers and cell content, including frame/separators."""
        return (
            sum(self._natural_column_width(spec) for spec in self.columns) + len(self.columns) + 3
        )

    def _inner_height(self, rect: Rect) -> int:
        return max(0, rect.height - 3)

    def _visible_range(self, rect: Rect) -> tuple[int, int]:
        count = len(self._values())
        height = self._inner_height(rect)
        if count <= height:
            return 0, count
        if self._start is not None:
            start = max(0, min(self._start, max(0, count - height)))
            return start, min(count, start + height)
        selected = self.model.index_of(self.model.selected.get()) or 0
        start = max(0, min(selected - height // 2, count - height))
        return start, start + height

    def _row_texts(self, index: int, widths: Sequence[int]) -> list[list[str]]:
        row = self._values()[index]
        columns: list[list[str]] = []
        for spec, width in zip(self.columns, widths, strict=True):
            text = self._text(spec, row)
            lines = wrap_text(text, width) if spec.wrap and width > 0 else [text]
            columns.append(lines)
        return columns

    def _visible_rows(self, rect: Rect) -> tuple[int, list[tuple[int, int, int]]]:
        """Return the retained start and ``(index, offset, row_height)`` entries."""
        widths = self._column_widths(max(0, rect.width - 2))
        height = self._inner_height(rect)
        start, _stop = self._visible_range(rect)
        rows: list[tuple[int, int, int]] = []
        offset = 0
        for index in range(start, len(self._values())):
            columns = self._row_texts(index, widths)
            row_height = max((len(lines) for lines in columns), default=1)
            rows.append((index, offset, row_height))
            offset += row_height
            if offset >= height:
                break
        return start, rows

    def measure(self, constraints: Constraints) -> Measurement:
        count = len(self._values())
        height = min(count, self.max_rows) if self.max_rows is not None else count
        width = constraints.max_width
        return Measurement(
            width=width,
            height=min(
                height + 3,
                constraints.max_height if constraints.max_height is not None else height + 3,
            ),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        self._start = None
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        if self.disabled:
            return False
        count = len(self._values())
        target = max(0, min(index, count - 1)) if count else None
        return self.model.selected.set(self.model.id_at(target) if target is not None else None)

    def select_id(self, row_id: str) -> bool:
        return (
            not self.disabled
            and self.model.index_of(row_id) is not None
            and self.model.selected.set(row_id)
        )

    def move(self, delta: int) -> bool:
        index = self.model.index_of(self.model.selected.get()) or 0
        return self.select(index + delta)

    def toggle_marked(self) -> bool:
        row_id = self.model.selected.get()
        if self.disabled or row_id is None:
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
        if self.disabled or row is None:
            return False
        if self.on_activate:
            self.on_activate(row)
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
            return self.select(len(self._values()) - 1)
        if event.key == "space":
            return self.toggle_marked()
        if event.key == "enter":
            return self.activate()
        return False

    def on_click(self, pos: Pos) -> bool:
        if self.disabled or self._rect.width < 3 or self._rect.height < 3:
            return False
        if pos.y == 1:
            if pos.x < 1:
                return False
            widths = self._column_widths(self._rect.width - 2)
            x = pos.x - 1
            for column, width in enumerate(widths):
                if x < 0:
                    return False
                if x < width:
                    if self.columns[column].sort_key is None:
                        return False
                    if self.model.sort_column != column:
                        self.model.sort_by(column, self.columns)
                    elif not self.model.sort_reverse:
                        self.model.sort_by(column, self.columns, reverse=True)
                    else:
                        self.model.clear_sort()
                    self.node.mark_dirty()
                    return True
                x -= width + 1
            return False
        if pos.y < 2 or pos.y >= self._rect.height - 1:
            return False
        y = pos.y - 2
        _start, rows = self._visible_rows(self._rect)
        for index, offset, row_height in rows:
            if offset <= y < offset + row_height:
                changed = self.select(index)
                self.hovered = index
                return changed
        return False

    def on_hover(self, pos: Pos) -> bool:
        hovered = None
        if pos.y >= 2 and pos.y < self._rect.height - 1:
            y = pos.y - 2
            _start, rows = self._visible_rows(self._rect)
            for index, offset, row_height in rows:
                if offset <= y < offset + row_height:
                    hovered = index
                    break
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def _column_widths(self, total: int) -> list[int]:
        count = len(self.columns)
        if total <= count - 1:
            return [0] * count
        available = total - count + 1
        widths = [self._natural_column_width(spec) for spec in self.columns]
        for index, spec in enumerate(self.columns):
            if spec.max_width is not None:
                widths[index] = min(widths[index], spec.max_width)
            widths[index] = max(spec.min_width, widths[index])
        flexible = [i for i, spec in enumerate(self.columns) if spec.width is None]
        if not flexible:
            flexible = list(range(count))
        while sum(widths) > available and any(width > 1 for width in widths):
            for index in flexible:
                if sum(widths) <= available:
                    break
                if widths[index] > 1:
                    widths[index] -= 1
        remaining = max(0, available - sum(widths))
        for index in flexible:
            if remaining <= 0:
                break
            cap = self.columns[index].max_width or available
            extra = min(remaining, max(0, cap - widths[index]))
            widths[index] += extra
            remaining -= extra
        return widths

    def _header(self, spec: ColumnSpec[T], index: int, width: int) -> str:
        title = spec.title
        if self.model.sort_column == index:
            title += self.glyphs.more_down if self.model.sort_reverse else self.glyphs.more_up
        return self._fit(title, width, spec.align)

    @staticmethod
    def _fit(text: str, width: int, align: str, overflow: str = "clip") -> str:
        if width <= 0:
            return ""
        clipped = (
            text
            if overflow == "overflow"
            else ellipsize_tail(text, width)
            if overflow == "ellipsis"
            else fit_text(text, width)
        )
        padding = max(0, width - visible_width(clipped))
        if align == "right":
            return " " * padding + clipped
        if align == "center":
            left = padding // 2
            return " " * left + clipped + " " * (padding - left)
        return clipped + " " * padding

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        rect = box.rect
        self._rect = rect
        if rect.width < 3 or rect.height < 3:
            return
        border = self.glyphs.grid
        style = self.theme.borders.grid
        top = border.top_left + border.top * (rect.width - 2) + border.top_right
        bottom = border.bottom_left + border.bottom * (rect.width - 2) + border.bottom_right
        canvas.write(Pos(x=rect.x, y=rect.y), top, style)
        canvas.write(Pos(x=rect.x, y=rect.bottom - 1), bottom, style)

        inner_width = max(0, rect.width - 2)
        widths = self._column_widths(inner_width)
        header = (
            border.left
            + border.left.join(
                self._header(spec, index, width)
                for index, (spec, width) in enumerate(zip(self.columns, widths, strict=True))
            )
            + border.right
        )
        canvas.write(Pos(x=rect.x, y=rect.y + 1), header, self.theme.text.muted)

        start, rows = self._visible_rows(rect)
        self._start = start
        selected_id = self.model.selected.get()
        painted_rows = 0
        for index, offset, row_height in rows:
            y = rect.y + 2 + offset
            columns = self._row_texts(index, widths)
            row_style = self.theme.text.base.merge(
                self.theme.rows.band(
                    active=self.model.id_at(index) == selected_id and self.focused,
                    selected=self.model.id_at(index) == selected_id,
                    hovered=index == self.hovered,
                    marked=self.model.id_at(index) in self.model.marked.get(),
                )
            )
            for line in range(min(row_height, self._inner_height(rect) - offset)):
                cells = [
                    self._fit(
                        lines[line] if line < len(lines) else "",
                        width,
                        spec.align,
                        spec.overflow,
                    )
                    for spec, lines, width in zip(self.columns, columns, widths, strict=True)
                ]
                text = border.left + border.left.join(cells) + border.right
                canvas.write(Pos(x=rect.x, y=y + line), text, row_style)
                painted_rows += 1
        for row in range(painted_rows, self._inner_height(rect)):
            y = rect.y + 2 + row
            canvas.write(Pos(x=rect.x, y=y), border.left, style)
            canvas.write(
                Pos(x=rect.x + 1, y=y),
                " " * max(0, rect.width - 2),
                self.theme.text.base,
            )
            canvas.write(Pos(x=rect.right - 1, y=y), border.right, style)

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
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        if columns is None:
            labels = tuple(headers) if headers is not None else ("value",)
            columns = tuple(ColumnSpec(label) for label in labels)
        super().__init__(
            TableModel(rows),
            columns,
            max_rows=max_rows,
            on_activate=on_activate,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
