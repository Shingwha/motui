"""Panel and scroll containers for MotUI 3."""

from __future__ import annotations

from ..core import (
    DEFAULT_THEME,
    Border,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Theme,
)
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Panel", "ScrollView"]


class Panel:
    """A one-cell bordered container with an optional title."""

    def __init__(
        self,
        child: Component,
        *,
        title: str = "",
        border: Border | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.child = child
        self.title = title
        self.border = border or Border.square()
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        child = self.child.measure(
            Constraints(
                max_width=max(0, constraints.max_width - 2),
                max_height=None
                if constraints.max_height is None
                else max(0, constraints.max_height - 2),
            )
        )
        return Measurement(width=child.width + 2, height=child.height + 2)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        inner = Rect(
            x=rect.x + 1,
            y=rect.y + 1,
            width=max(0, rect.width - 2),
            height=max(0, rect.height - 2),
        )
        child = self.child.arrange(
            inner, Constraints(max_width=inner.width, max_height=inner.height)
        )
        return LayoutBox(self, rect, inner, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        rect = box.rect
        if rect.width < 2 or rect.height < 2:
            return
        style = self.theme.borders.base
        canvas.write(Pos(x=rect.x, y=rect.y), self.border.top_left, style)
        canvas.write(
            Pos(x=rect.x + 1, y=rect.y),
            self.border.top * max(0, rect.width - 2),
            style,
        )
        canvas.write(Pos(x=rect.right - 1, y=rect.y), self.border.top_right, style)
        for y in range(rect.y + 1, rect.bottom - 1):
            canvas.write(Pos(x=rect.x, y=y), self.border.left, style)
            canvas.write(Pos(x=rect.right - 1, y=y), self.border.right, style)
        canvas.write(Pos(x=rect.x, y=rect.bottom - 1), self.border.bottom_left, style)
        canvas.write(
            Pos(x=rect.x + 1, y=rect.bottom - 1),
            self.border.bottom * max(0, rect.width - 2),
            style,
        )
        canvas.write(
            Pos(x=rect.right - 1, y=rect.bottom - 1),
            self.border.bottom_right,
            style,
        )
        if self.title and rect.width > 4:
            canvas.write(
                Pos(x=rect.x + 2, y=rect.y),
                f" {self.title[: rect.width - 4]} ",
                self.theme.text.base,
            )
        self.child.paint(box.children[0], canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return self.child.hit_test(box.children[0], pos) if box.children else None


class ScrollView:
    """A vertical clipped window over one child."""

    focusable = True

    def __init__(
        self,
        child: Component,
        *,
        height: int | None = None,
        offset: State[int] | None = None,
    ) -> None:
        self.child = child
        self.height = height
        self.offset = offset or State(0)
        self.node = Node()
        self.offset.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        child = self.child.measure(constraints)
        height = self.height if self.height is not None else child.height
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=constraints.max_width, height=height)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child_height = self.child.measure(Constraints(max_width=rect.width)).height
        max_offset = max(0, child_height - rect.height)
        self.offset.set(max(0, min(self.offset.get(), max_offset)))
        child_rect = Rect(
            x=rect.x,
            y=rect.y - self.offset.get(),
            width=rect.width,
            height=child_height,
        )
        child = self.child.arrange(
            child_rect, Constraints(max_width=rect.width, max_height=child_height)
        )
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self.child.paint(box.children[0], canvas.clip(box.clip_rect))

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        local = Pos(x=pos.x, y=pos.y + self.offset.get())
        return self.child.hit_test(box.children[0], local) if box.children else None

    def scroll_by_rows(self, delta: int) -> bool:
        return self.scroll_to_row(self.offset.get() + delta)

    def scroll_to_row(self, row: int) -> bool:
        return self.offset.set(max(0, row))
