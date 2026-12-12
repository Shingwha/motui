"""Model-backed, virtualized table components with stable row ids."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, cast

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


def _positional_cell(row: object, index: int) -> object:
    """Read a convenience-constructor cell without changing explicit accessors."""
    if isinstance(row, (tuple, list)):
        cells = cast(Sequence[object], row)
        return cells[index] if index < len(cells) else ""
    return row if index == 0 else ""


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
        self._wrap_columns = self.columns
        self._has_wrap = any(spec.wrap for spec in self.columns)
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._start: int | None = None
        self._selection_armed = False
        self._rect = Rect(width=3, height=3)
        self._width_version = -1
        self._width_cache: dict[int, int] = {}
        self.node.bind(self.model.rows)
        self.node.bind(self.model.selected, measure=False, arrange=False)
        self.node.bind(self.model.marked, measure=False, arrange=False)

    def _values(self) -> Sequence[T]:
        return self.model.rows.get()

    def _wrap_enabled(self) -> bool:
        if self._wrap_columns is not self.columns:
            self._wrap_columns = self.columns
            self._has_wrap = any(spec.wrap for spec in self.columns)
        return self._has_wrap

    @property
    def selected(self) -> T | None:
        index = self.model.index_of(self.model.selected.get())
        return self.model.row_at(index) if index is not None else None

    @property
    def content_width(self) -> int:
        """The currently arranged inner width, including padding and separators."""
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
        """Width needed by headers and cells, including padding and grid rules."""
        return (
            sum(self._natural_column_width(spec) + 2 for spec in self.columns)
            + len(self.columns)
            + 1
        )

    @property
    def natural_height(self) -> int:
        """Preferred grid height at natural widths, capped by ``max_rows``."""
        return self._height_for_widths([self._natural_column_width(spec) for spec in self.columns])

    def _height_for_widths(self, widths: Sequence[int], *, stop_at: int | None = None) -> int:
        count = len(self._values())
        if count:
            count = min(count, self.max_rows) if self.max_rows is not None else count
        if stop_at is not None and stop_at <= 0:
            return 0
        if not count:
            return 4
        if not self._wrap_enabled():
            return 2 * count + 3
        height = 3
        for index in range(count):
            height += self._row_height(index, widths) + 1
            if stop_at is not None and height >= stop_at:
                break
        return height

    def _inner_height(self, rect: Rect) -> int:
        """Data lines available before the bottom rule."""
        return max(0, rect.height - 4)

    def _visible_range(self, rect: Rect) -> tuple[int, int]:
        start, rows = self._visible_rows(rect)
        return start, rows[-1][0] + 1 if rows else start

    def _row_texts(
        self,
        index: int,
        widths: Sequence[int],
        wrapped_cache: dict[int, tuple[int, dict[int, list[str]]]] | None = None,
    ) -> list[list[str]]:
        row = self._values()[index]
        cached = wrapped_cache.get(index) if wrapped_cache is not None else None
        wrapped = cached[1] if cached is not None else {}
        columns: list[list[str]] = []
        for column, (spec, width) in enumerate(zip(self.columns, widths, strict=True)):
            lines = wrapped.get(column)
            if lines is None:
                text = self._text(spec, row)
                lines = wrap_text(text, width) if spec.wrap and width > 0 else [text]
            columns.append(lines)
        return columns

    def _row_height(
        self,
        index: int,
        widths: Sequence[int],
        wrapped_cache: dict[int, tuple[int, dict[int, list[str]]]] | None = None,
    ) -> int:
        if not self._wrap_enabled():
            return 1
        if wrapped_cache is not None:
            cached = wrapped_cache.get(index)
            if cached is not None:
                return cached[0]
        row = self._values()[index]
        height = 1
        wrapped: dict[int, list[str]] = {}
        for column, (spec, width) in enumerate(zip(self.columns, widths, strict=True)):
            if spec.wrap and width > 0:
                lines = wrap_text(self._text(spec, row), width)
                wrapped[column] = lines
                height = max(height, len(lines))
        if wrapped_cache is not None:
            wrapped_cache[index] = (height, wrapped)
        return height

    def _collect_visible_rows(
        self,
        start: int,
        widths: Sequence[int],
        height: int,
        wrapped_cache: dict[int, tuple[int, dict[int, list[str]]]] | None = None,
    ) -> list[tuple[int, int, int]]:
        rows: list[tuple[int, int, int]] = []
        offset = 0
        for index in range(start, len(self._values())):
            if offset >= height:
                break
            row_height = self._row_height(index, widths, wrapped_cache)
            rows.append((index, offset, row_height))
            offset += row_height + 1
        return rows

    def _visible_rows(
        self,
        rect: Rect,
        widths: Sequence[int] | None = None,
        wrapped_cache: dict[int, tuple[int, dict[int, list[str]]]] | None = None,
    ) -> tuple[int, list[tuple[int, int, int]]]:
        """Return the retained start and ``(index, offset, row_height)`` entries.

        Offsets start at the first data line (``y=3``); the rule after each
        record consumes one line but is not part of its hit area.
        """
        if widths is None:
            widths = self._column_widths(max(0, rect.width - 2))
        height = self._inner_height(rect)
        count = len(self._values())
        if height <= 0 or count == 0:
            return 0, []
        selected = self.model.index_of(self.model.selected.get())
        capacity = max(1, (height + 1) // 2)
        if self._start is not None:
            start = max(0, min(self._start, count - 1))
        else:
            start = max(0, min((selected or 0) - capacity // 2, max(0, count - capacity)))
        rows = self._collect_visible_rows(start, widths, height, wrapped_cache)
        if selected is not None and not any(index == selected for index, _offset, _height in rows):
            start = max(0, selected - capacity // 2)
            rows = self._collect_visible_rows(start, widths, height, wrapped_cache)
            if not any(index == selected for index, _offset, _height in rows):
                start = selected
                rows = self._collect_visible_rows(start, widths, height, wrapped_cache)
        return start, rows

    def measure(self, constraints: Constraints) -> Measurement:
        widths = self._column_widths(max(0, constraints.max_width - 2))
        height = self._height_for_widths(widths, stop_at=constraints.max_height)
        return Measurement(
            width=constraints.max_width,
            height=min(
                height,
                constraints.max_height if constraints.max_height is not None else height,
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
        self._selection_armed = target is not None
        return self.model.selected.set(self.model.id_at(target) if target is not None else None)

    def select_id(self, row_id: str) -> bool:
        if self.disabled or self.model.index_of(row_id) is None:
            return False
        self._selection_armed = True
        return self.model.selected.set(row_id)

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
            column = self._column_at(pos.x)
            if column is None or self.columns[column].sort_key is None:
                return False
            if self.model.sort_column != column:
                self.model.sort_by(column, self.columns)
            elif not self.model.sort_reverse:
                self.model.sort_by(column, self.columns, reverse=True)
            else:
                self.model.clear_sort()
            self.node.mark_dirty()
            return True
        if pos.y < 3:
            return False
        y = pos.y - 3
        if y >= self._inner_height(self._rect):
            return False
        _start, rows = self._visible_rows(self._rect)
        for index, offset, row_height in rows:
            if offset <= y < offset + row_height:
                self.select(index)
                self.hovered = index
                return True
        return False

    def on_hover(self, pos: Pos) -> bool:
        hovered = None
        if pos.y >= 3:
            y = pos.y - 3
            if y < self._inner_height(self._rect):
                _start, rows = self._visible_rows(self._rect)
                for index, offset, row_height in rows:
                    if offset <= y < offset + row_height:
                        hovered = index
                        break
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def _column_at(self, x: int) -> int | None:
        position = 1
        for index, width in enumerate(self._column_widths(max(0, self._rect.width - 2))):
            cell_width = width + 2
            if position <= x < position + cell_width:
                return index
            position += cell_width + 1
        return None

    def _column_widths(self, total: int) -> list[int]:
        count = len(self.columns)
        widths = [self._natural_column_width(spec) for spec in self.columns]
        available = max(0, total - 3 * count + 1)
        if sum(widths) <= available:
            return widths
        floors = [max(0, spec.min_width) for spec in self.columns]
        if sum(floors) >= available:
            return floors
        natural_total = sum(widths)
        widths = [
            max(floor, width * available // natural_total)
            for width, floor in zip(widths, floors, strict=True)
        ]
        excess = sum(widths) - available
        while excess > 0:
            candidates = [index for index, width in enumerate(widths) if width > floors[index]]
            if not candidates:
                break
            widest = max(candidates, key=widths.__getitem__)
            widths[widest] -= 1
            excess -= 1
        return widths

    def _header(self, spec: ColumnSpec[T], index: int, width: int) -> str:
        title = spec.title
        if self.model.sort_column == index:
            title += self.glyphs.more_down if self.model.sort_reverse else self.glyphs.more_up
        return self._fit(title, width, spec.align)

    @staticmethod
    def _rule(widths: Sequence[int], left: str, tee: str, right: str, line: str) -> str:
        return left + tee.join(line * (width + 2) for width in widths) + right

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
        widths = self._column_widths(max(0, rect.width - 2))
        grid_width = sum(width + 2 for width in widths) + len(widths) + 1
        top = self._rule(widths, border.top_left, border.top_tee, border.top_right, border.top)
        header_rule = self._rule(
            widths, border.middle_left, border.cross, border.middle_right, border.middle
        )
        canvas.write(Pos(x=rect.x, y=rect.y), top, style)
        canvas.write(Pos(x=rect.x, y=rect.y + 2), header_rule, style)

        header_y = rect.y + 1
        header_base = self.theme.rows.base
        header_style = header_base.merge(self.theme.text.muted)
        canvas.fill(Rect(x=rect.x, y=header_y, width=grid_width, height=1), header_base)
        canvas.write(Pos(x=rect.x, y=header_y), border.left, style)
        x = rect.x + 1
        for index, (spec, width) in enumerate(zip(self.columns, widths, strict=True)):
            canvas.write(
                Pos(x=x, y=header_y), " " + self._header(spec, index, width) + " ", header_style
            )
            x += width + 2
            canvas.write(
                Pos(x=x, y=header_y),
                border.right if index == len(widths) - 1 else border.left,
                style,
            )
            x += 1

        wrapped_cache: dict[int, tuple[int, dict[int, list[str]]]] = {}
        start, rows = self._visible_rows(rect, widths, wrapped_cache)
        self._start = start
        selected_id = self.model.selected.get()
        marked = self.model.marked.get()
        data_height = self._inner_height(rect)
        count = len(self._values())
        for index, offset, row_height in rows:
            columns = self._row_texts(index, widths, wrapped_cache)
            row_id = self.model.id_at(index)
            band = self.theme.rows.band(
                active=row_id == selected_id and self.focused,
                selected=row_id == selected_id and self._selection_armed,
                hovered=index == self.hovered,
                marked=row_id in marked,
            )
            row_style = band.merge(self.theme.text.base)
            for line in range(min(row_height, data_height - offset)):
                y = rect.y + 3 + offset + line
                canvas.fill(Rect(x=rect.x, y=y, width=grid_width, height=1), band)
                canvas.write(Pos(x=rect.x, y=y), border.left, style)
                x = rect.x + 1
                for column, (spec, lines, width) in enumerate(
                    zip(self.columns, columns, widths, strict=True)
                ):
                    text = self._fit(
                        lines[line] if line < len(lines) else "",
                        width,
                        spec.align,
                        spec.overflow,
                    )
                    canvas.write(Pos(x=x, y=y), " " + text + " ", row_style)
                    x += width + 2
                    canvas.write(
                        Pos(x=x, y=y),
                        border.right if column == len(widths) - 1 else border.left,
                        style,
                    )
                    x += 1
            rule_y = rect.y + 3 + offset + row_height
            if index < count - 1 and rule_y < rect.bottom - 1:
                canvas.write(Pos(x=rect.x, y=rule_y), header_rule, style)
        if rect.height >= 4:
            bottom_y = rect.bottom - 1
            if rows:
                last_index, last_offset, last_height = rows[-1]
                if last_index == count - 1 and last_offset + last_height <= data_height:
                    bottom_y = rect.y + 3 + last_offset + last_height
            elif count == 0:
                bottom_y = rect.y + 3
            bottom = self._rule(
                widths, border.bottom_left, border.bottom_tee, border.bottom_right, border.bottom
            )
            canvas.write(Pos(x=rect.x, y=bottom_y), bottom, style)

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
            columns = tuple(
                ColumnSpec(label, accessor=lambda row, index=index: _positional_cell(row, index))
                for index, label in enumerate(labels)
            )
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
