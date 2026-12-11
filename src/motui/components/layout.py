"""Basic layout components for MotUI 3."""

from __future__ import annotations

from ..core import Constraints, Insets, Measurement, Pos, Rect
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget

__all__ = ["Column", "Padding", "Row"]


class Row:
    """Place children horizontally with a fixed gap."""

    def __init__(self, children: list[Component], *, gap: int = 1) -> None:
        self.children = list(children)
        self.gap = max(0, gap)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0)
        measured = [
            child.measure(Constraints(max_width=constraints.max_width)) for child in self.children
        ]
        width = sum(item.width for item in measured) + self.gap * (len(measured) - 1)
        return Measurement(
            width=min(width, constraints.max_width), height=max(item.height for item in measured)
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        boxes: list[LayoutBox] = []
        x = rect.x
        for child in self.children:
            child_rect = Rect(
                x=x, y=rect.y, width=max(0, rect.width // len(self.children)), height=rect.height
            )
            boxes.append(
                child.arrange(
                    child_rect,
                    Constraints(max_width=child_rect.width, max_height=child_rect.height),
                )
            )
            x += child_rect.width + self.gap
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for child in box.children:
            child.node.paint(child, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None


class Column:
    """Place children vertically with a fixed gap."""

    def __init__(self, children: list[Component], *, gap: int = 0) -> None:
        self.children = list(children)
        self.gap = max(0, gap)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0)
        measured = [
            child.measure(Constraints(max_width=constraints.max_width)) for child in self.children
        ]
        height = sum(item.height for item in measured) + self.gap * (len(measured) - 1)
        return Measurement(
            width=max(item.width for item in measured),
            height=min(height, constraints.max_height or height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        boxes: list[LayoutBox] = []
        y = rect.y
        for child in self.children:
            measured = child.measure(
                Constraints(max_width=rect.width, max_height=max(0, rect.bottom - y))
            )
            child_rect = Rect(x=rect.x, y=y, width=rect.width, height=measured.height)
            boxes.append(
                child.arrange(
                    child_rect, Constraints(max_width=rect.width, max_height=child_rect.height)
                )
            )
            y += child_rect.height + self.gap
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for child in box.children:
            child.node.paint(child, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None


class Padding:
    """Inset one child component."""

    def __init__(self, child: Component, *, insets: Insets | None = None) -> None:
        self.child = child
        self.insets = insets or Insets()
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        child = self.child.measure(constraints)
        return Measurement(
            width=child.width + self.insets.left + self.insets.right,
            height=child.height + self.insets.top + self.insets.bottom,
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        inner = Rect(
            x=rect.x + self.insets.left,
            y=rect.y + self.insets.top,
            width=max(0, rect.width - self.insets.left - self.insets.right),
            height=max(0, rect.height - self.insets.top - self.insets.bottom),
        )
        child = self.child.arrange(
            inner, Constraints(max_width=inner.width, max_height=inner.height)
        )
        return LayoutBox(self, rect, inner, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self.child.paint(box.children[0], canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return self.child.hit_test(box.children[0], pos) if box.children else None
