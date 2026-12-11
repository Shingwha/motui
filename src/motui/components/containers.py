"""Panel and scroll containers for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable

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
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget
from ..state import State
from .scroll import ScrollModel

__all__ = ["Collapsible", "Panel", "ScrollView"]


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


class Collapsible:
    """A titled section whose body can be folded."""

    focusable = True
    activatable = True

    def __init__(
        self,
        body: Component,
        *,
        title: str = "",
        state: State[bool] | None = None,
        on_change: Callable[[bool], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.body = body
        self.title = title
        self.state = state or State(True)
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        header = 1 if self.title else 0
        if not self.state.get():
            return Measurement(width=constraints.max_width, height=header)
        child = self.body.measure(
            Constraints(
                max_width=constraints.max_width,
                max_height=None
                if constraints.max_height is None
                else max(0, constraints.max_height - header),
            )
        )
        return Measurement(width=child.width, height=child.height + header)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        header = 1 if self.title else 0
        if not self.state.get() or header >= rect.height:
            return LayoutBox(self, rect, rect, rect, version=self.node.version)
        body_rect = Rect(x=rect.x, y=rect.y + header, width=rect.width, height=rect.height - header)
        child = self.body.arrange(
            body_rect,
            Constraints(max_width=body_rect.width, max_height=body_rect.height),
        )
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def toggle(self) -> bool:
        value = not self.state.get()
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.key in ("enter", "space") and self.toggle()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self.title:
            marker = "v" if self.state.get() else ">"
            style = self.theme.text.base.merge(self.theme.controls.overlay(focused=self.focused))
            canvas.write(box.rect.origin, f"{marker} {self.title}"[: box.rect.width], style)
        if box.children:
            self.body.paint(box.children[0], canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if self.title and pos.y == box.rect.y:
            return Hit(self, box, pos)
        return self.body.hit_test(box.children[0], pos) if box.children else None


class ScrollView:
    """A vertical clipped window over one child."""

    focusable = True

    def __init__(
        self,
        child: Component,
        *,
        height: int | None = None,
        offset: State[int] | None = None,
        model: ScrollModel | None = None,
    ) -> None:
        self.child = child
        self.height = height
        self.model = model or ScrollModel(offset)
        self.offset = self.model.offset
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
        self.model.extent.set(child_height)
        self.model.viewport.set(rect.height)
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
        return self.model.scroll_by(delta)

    def scroll_to_row(self, row: int) -> bool:
        return self.model.scroll_to(row)
