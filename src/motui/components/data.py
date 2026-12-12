"""Basic data and feedback components for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable, Sequence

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
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["List", "ListModel", "ProgressBar", "Spinner"]


def _item_id(item: object) -> str:
    value = getattr(item, "id", None)
    return str(value) if value is not None else str(item)


class ListModel[T]:
    """A row snapshot with stable selection ids, independent of row order."""

    def __init__(
        self,
        items: Sequence[T] | State[Sequence[T]],
        *,
        id_key: Callable[[T], str] | None = None,
        selected: State[str | None] | None = None,
    ) -> None:
        self.items = items if isinstance(items, State) else State(items)
        self.id_key = id_key or _item_id
        self.selected = selected or State(None)
        self._ids: tuple[str, ...] = ()
        self.items.subscribe(self._sync_ids)
        self._sync_ids(self.items.get())

    def _sync_ids(self, _value: object) -> None:
        # Lists may legitimately repeat labels or values.  Preserve every row
        # and disambiguate repeated ids by occurrence so selection remains
        # stable without rejecting otherwise valid list data.
        counts: dict[str, int] = {}
        bases = [self.id_key(item) for item in self.items.get()]
        reserved = set(bases)
        used: set[str] = set()
        ids: list[str] = []
        for base in bases:
            occurrence = counts.get(base, 0) + 1
            counts[base] = occurrence
            candidate = base if occurrence == 1 else f"{base}#{occurrence}"
            while candidate in used or (occurrence > 1 and candidate in reserved):
                candidate += "#"
            used.add(candidate)
            ids.append(candidate)
        self._ids = tuple(ids)
        if self.selected.get() not in self._ids:
            self.selected.set(self._ids[0] if self._ids else None)

    def id_at(self, index: int) -> str | None:
        return self._ids[index] if 0 <= index < len(self._ids) else None

    def index_of(self, item_id: str | None) -> int | None:
        if item_id is None:
            return None
        try:
            return self._ids.index(item_id)
        except ValueError:
            return None


class List[T]:
    """A vertical single-selection list with stable, virtualized selection."""

    focusable = True
    activatable = True

    def __init__(
        self,
        items: Sequence[T] | State[Sequence[T]] | None = None,
        state: State[int] | None = None,
        *,
        max_rows: int | None = 8,
        on_activate: Callable[[T], None] | None = None,
        on_change: Callable[[int], None] | None = None,
        model: ListModel[T] | None = None,
        id_key: Callable[[T], str] | None = None,
        on_select: Callable[[T], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        if model is None and items is None:
            raise ValueError("list needs items or a model")
        self.model = model or ListModel(items if items is not None else (), id_key=id_key)
        self.state = state or State(self.model.index_of(self.model.selected.get()) or 0)
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.on_change = on_change
        self.on_select = on_select
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._start: int | None = None
        self._rect = Rect(width=1, height=0)
        self.model.items.subscribe(self._items_changed)
        self.model.selected.subscribe(self._selection_changed)
        self.state.subscribe(self._index_changed)

    def _items_changed(self, _value: object) -> None:
        index = self.model.index_of(self.model.selected.get())
        self.state.set(index if index is not None else 0)
        self._start = None
        self.node.mark_dirty()

    def _values(self) -> Sequence[T]:
        return self.model.items.get()

    def _selection_changed(self, item_id: str | None) -> None:
        index = self.model.index_of(item_id)
        if index is not None and self.state.get() != index:
            self.state.set(index)
        self.node.mark_dirty()
        if index is not None and self.on_select:
            self.on_select(self._values()[index])

    def _index_changed(self, index: int) -> None:
        row_id = self.model.id_at(index)
        if row_id != self.model.selected.get():
            self.model.selected.set(row_id)

    def _visible_range(self, rect: Rect) -> tuple[int, int]:
        count = len(self._values())
        height = max(0, rect.height)
        if count <= height:
            return 0, count
        if self._start is not None:
            start = max(0, min(self._start, max(0, count - height)))
            selected = self.model.index_of(self.model.selected.get())
            if selected is not None and not start <= selected < start + height:
                start = max(0, min(selected - height // 2, max(0, count - height)))
            return start, start + height
        index = self.model.index_of(self.model.selected.get()) or 0
        start = max(0, min(index - height // 2, count - height))
        return start, start + height

    def measure(self, constraints: Constraints) -> Measurement:
        values = self._values()
        width = max((visible_width(str(item)) for item in values), default=0) + 2
        height = len(values) if self.max_rows is None else min(len(values), self.max_rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=min(width, constraints.max_width), height=height).constrain(
            constraints
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        self._start = None
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        if self.disabled:
            return False
        count = len(self._values())
        target = max(0, min(index, count - 1)) if count else None
        changed = self.model.selected.set(self.model.id_at(target) if target is not None else None)
        if changed and target is not None and self.on_change:
            self.on_change(target)
        return changed

    def move(self, delta: int) -> bool:
        return self.select((self.model.index_of(self.model.selected.get()) or 0) + delta)

    def activate(self) -> bool:
        if self.disabled:
            return False
        values = self._values()
        index = self.model.index_of(self.model.selected.get())
        if index is None:
            return False
        if self.on_activate:
            self.on_activate(values[index])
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
        if event.key in ("enter", "space"):
            return self.activate()
        return False

    def on_click(self, pos: Pos) -> bool:
        if self.disabled or not self._values():
            return False
        start, stop = self._visible_range(self._rect)
        index = start + pos.y
        if not start <= index < stop or not 0 <= index < len(self._values()):
            return False
        self.select(index)
        return self.activate()

    def on_hover(self, pos: Pos) -> bool:
        start, stop = self._visible_range(self._rect)
        hovered = start + pos.y if start <= start + pos.y < stop else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        values = self._values()
        if not values:
            return
        start, stop = self._visible_range(box.rect)
        self._start = start
        selected = self.model.index_of(self.model.selected.get())
        for row, index in enumerate(range(start, stop)):
            marker = self.glyphs.prompt if index == selected else " "
            style = self.theme.text.base.merge(
                self.theme.rows.band(
                    active=index == selected and self.focused,
                    selected=index == selected,
                    hovered=index == self.hovered,
                )
            )
            if self.disabled:
                style = style.merge(self.theme.text.disabled)
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + row),
                fit_text(f"{marker} {values[index]}", box.rect.width),
                style,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class ProgressBar:
    """A compact determinate progress bar."""

    def __init__(
        self,
        state: State[float] | None = None,
        *,
        maximum: float = 1.0,
        width: int = 20,
        label: str = "",
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        if maximum <= 0:
            raise ValueError("progress maximum must be positive")
        self.state = state or State(0.0)
        self.maximum = maximum
        self.width = max(1, width)
        self.label = label
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width <= 0:
            return
        fraction = max(0.0, min(1.0, self.state.get() / self.maximum))
        label = fit_text(f"{self.label} " if self.label else "", box.rect.width)
        label_width = visible_width(label)
        bar_width = box.rect.width - label_width
        filled = round(fraction * bar_width)
        if label:
            canvas.write(box.rect.origin, label, self.theme.text.base)
        if bar_width <= 0:
            return
        x = box.rect.x + label_width
        if filled:
            canvas.write(
                Pos(x=x, y=box.rect.y),
                self.glyphs.bar_full * filled,
                self.theme.status.success,
            )
        empty = bar_width - filled
        if empty:
            canvas.write(
                Pos(x=x + filled, y=box.rect.y),
                self.glyphs.bar_empty * empty,
                self.theme.text.faint,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class Spinner:
    """A deterministic frame spinner advanced by the host."""

    def __init__(
        self,
        text: str = "",
        *,
        frames: Sequence[str] | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.text = text
        self.glyphs = glyphs or GLYPHS
        self.frames = tuple(frames) if frames is not None else self.glyphs.spinner
        if not self.frames:
            raise ValueError("spinner needs at least one frame")
        self.index = State(0)
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.node = Node()
        self.index.subscribe(lambda _value: self.node.mark_dirty())

    def advance(self) -> None:
        self.index.set((self.index.get() + 1) % len(self.frames))

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(constraints.max_width, visible_width(self.text) + 2),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        canvas.write(
            box.rect.origin,
            fit_text(f"{self.frames[self.index.get()]} {self.text}", box.rect.width),
            self.theme.content.accent,
        )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
