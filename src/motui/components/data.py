"""Basic data and feedback components for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..core import (
    DEFAULT_THEME,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["List", "ProgressBar", "Spinner"]


class List[T]:
    """A vertical single-selection list with optional windowing."""

    focusable = True
    activatable = True

    def __init__(
        self,
        items: Sequence[T] | State[Sequence[T]],
        state: State[int] | None = None,
        *,
        max_rows: int | None = 8,
        on_activate: Callable[[T], None] | None = None,
        on_change: Callable[[int], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.items = items if isinstance(items, State) else State(items)
        self.state = state or State(0)
        self.max_rows = max_rows
        self.on_activate = on_activate
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.items.subscribe(lambda _value: self.node.mark_dirty())
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def _values(self) -> Sequence[T]:
        return self.items.get()

    def measure(self, constraints: Constraints) -> Measurement:
        values = self._values()
        width = max((visible_width(str(item)) for item in values), default=0) + 2
        height = len(values) if self.max_rows is None else min(len(values), self.max_rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=min(width, constraints.max_width), height=height)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        count = len(self._values())
        target = max(0, min(index, count - 1)) if count else 0
        if self.state.set(target) and self.on_change:
            self.on_change(target)
        return True

    def move(self, delta: int) -> bool:
        return self.select(self.state.get() + delta)

    def activate(self) -> bool:
        values = self._values()
        index = self.state.get()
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
        if event.key in ("enter", "space"):
            return self.activate()
        return False

    def on_click(self, pos: Pos) -> bool:
        self.select(pos.y)
        return self.activate()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        values = self._values()
        if not values:
            return
        start = max(0, min(self.state.get() - box.rect.height + 1, len(values) - box.rect.height))
        for row, index in enumerate(range(start, min(len(values), start + box.rect.height))):
            marker = ">" if index == self.state.get() else " "
            style = self.theme.text.base
            if index == self.state.get():
                style = style.merge(self.theme.rows.active)
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + row),
                f"{marker} {values[index]}"[: box.rect.width],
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
    ) -> None:
        if maximum <= 0:
            raise ValueError("progress maximum must be positive")
        self.state = state or State(0.0)
        self.maximum = maximum
        self.width = max(1, width)
        self.label = label
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(self.width, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        fraction = max(0.0, min(1.0, self.state.get() / self.maximum))
        filled = round(fraction * box.rect.width)
        text = "#" * filled + "-" * (box.rect.width - filled)
        if self.label:
            text = f"{self.label} {text}"[: box.rect.width]
        canvas.write(box.rect.origin, text, self.theme.content.accent)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class Spinner:
    """A deterministic frame spinner advanced by the host."""

    def __init__(
        self,
        text: str = "",
        *,
        frames: Sequence[str] = ("-", "\\", "|", "/"),
        theme: Theme | None = None,
    ) -> None:
        if not frames:
            raise ValueError("spinner needs at least one frame")
        self.text = text
        self.frames = tuple(frames)
        self.index = State(0)
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.index.subscribe(lambda _value: self.node.mark_dirty())

    def advance(self) -> None:
        self.index.set((self.index.get() + 1) % len(self.frames))

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(constraints.max_width, visible_width(self.text) + 2), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        canvas.write(
            box.rect.origin,
            f"{self.frames[self.index.get()]} {self.text}"[: box.rect.width],
            self.theme.content.accent,
        )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
