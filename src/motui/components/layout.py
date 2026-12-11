"""Basic layout components for MotUI 3."""

from __future__ import annotations

from collections.abc import Sequence

from ..core import (
    Axis,
    Constraints,
    HorizontalAlign,
    Insets,
    Measurement,
    Pos,
    Rect,
    VerticalAlign,
)
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget

__all__ = ["Align", "Column", "Grid", "Padding", "Row", "Spacer", "Stack"]


class Row:
    """Place children horizontally with a fixed gap."""

    def __init__(self, children: Sequence[Component], *, gap: int = 1) -> None:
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

    def __init__(self, children: Sequence[Component], *, gap: int = 0) -> None:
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


class Flow(Column):
    """Vertical document flow with natural child heights."""


class Split:
    """Two children divided along one axis with explicit weights."""

    def __init__(
        self,
        first: Component,
        second: Component,
        *,
        axis: Axis = Axis.X,
        weights: tuple[float, float] = (1.0, 1.0),
        gap: int = 0,
    ) -> None:
        if len(weights) != 2 or sum(weights) <= 0 or any(weight < 0 for weight in weights):
            raise ValueError("split needs two non-negative weights with a positive sum")
        self.first = first
        self.second = second
        self.axis = axis
        self.weights = weights
        self.gap = max(0, gap)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        first = self.first.measure(Constraints(max_width=constraints.max_width))
        second = self.second.measure(Constraints(max_width=constraints.max_width))
        if self.axis is Axis.X:
            width = first.width + second.width + self.gap
            height = max(first.height, second.height)
        else:
            width = max(first.width, second.width)
            height = first.height + second.height + self.gap
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(height, constraints.max_height or height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        if self.gap:
            if self.axis is Axis.X:
                first_width = max(0, (rect.width - self.gap) // 2)
                first_rect = Rect(
                    x=rect.x, y=rect.y, width=first_width, height=rect.height
                )
                second_rect = Rect(
                    x=first_rect.right + self.gap,
                    y=rect.y,
                    width=max(0, rect.width - first_width - self.gap),
                    height=rect.height,
                )
            else:
                first_height = max(0, (rect.height - self.gap) // 2)
                first_rect = Rect(
                    x=rect.x, y=rect.y, width=rect.width, height=first_height
                )
                second_rect = Rect(
                    x=rect.x,
                    y=first_rect.bottom + self.gap,
                    width=rect.width,
                    height=max(0, rect.height - first_height - self.gap),
                )
        else:
            first_rect, second_rect = rect.split(self.axis, self.weights)
        first = self.first.arrange(
            first_rect,
            Constraints(max_width=first_rect.width, max_height=first_rect.height),
        )
        second = self.second.arrange(
            second_rect,
            Constraints(max_width=second_rect.width, max_height=second_rect.height),
        )
        return LayoutBox(self, rect, rect, rect, (first, second), self.node.version)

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


class Spacer:
    """Empty space with an explicit size."""

    def __init__(self, *, width: int = 0, height: int = 1) -> None:
        self.width = max(0, width)
        self.height = max(0, height)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=min(self.height, constraints.max_height or self.height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class Stack:
    """Overlay children bottom to top."""

    def __init__(self, children: Sequence[Component]) -> None:
        self.children = list(children)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0)
        measured = [
            child.measure(
                Constraints(
                    max_width=constraints.max_width,
                    max_height=constraints.max_height,
                )
            )
            for child in self.children
        ]
        return Measurement(
            width=max(item.width for item in measured),
            height=max(item.height for item in measured),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        boxes = tuple(
            child.arrange(
                rect,
                Constraints(max_width=rect.width, max_height=rect.height),
            )
            for child in self.children
        )
        return LayoutBox(self, rect, rect, rect, boxes, self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for child in box.children:
            child.node.paint(child, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                hit = child.node.hit_test(child, pos)
                if hit is not None:
                    return hit
        return None


class Align:
    """Anchor one child inside the granted rectangle."""

    def __init__(
        self,
        child: Component,
        *,
        horizontal: HorizontalAlign = HorizontalAlign.CENTER,
        vertical: VerticalAlign = VerticalAlign.MIDDLE,
    ) -> None:
        self.child = child
        self.horizontal = horizontal
        self.vertical = vertical
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return self.child.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        measured = self.child.measure(Constraints(max_width=rect.width, max_height=rect.height))
        if self.horizontal is HorizontalAlign.LEFT:
            x = rect.x
        elif self.horizontal is HorizontalAlign.RIGHT:
            x = rect.right - measured.width
        else:
            x = rect.x + (rect.width - measured.width) // 2
        if self.vertical is VerticalAlign.TOP:
            y = rect.y
        elif self.vertical is VerticalAlign.BOTTOM:
            y = rect.bottom - measured.height
        else:
            y = rect.y + (rect.height - measured.height) // 2
        child_rect = Rect(x=x, y=y, width=measured.width, height=measured.height)
        child = self.child.arrange(
            child_rect,
            Constraints(max_width=child_rect.width, max_height=child_rect.height),
        )
        return LayoutBox(self, rect, child_rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self.child.paint(box.children[0], canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return self.child.hit_test(box.children[0], pos) if box.children else None


class Grid:
    """Arrange children in a fixed number of columns."""

    def __init__(self, children: Sequence[Component], *, columns: int = 2, gap: int = 1) -> None:
        if columns <= 0:
            raise ValueError("grid columns must be positive")
        self.children = list(children)
        self.columns = columns
        self.gap = max(0, gap)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0)
        measured = [
            child.measure(Constraints(max_width=constraints.max_width)) for child in self.children
        ]
        cell_width = max(item.width for item in measured)
        cell_height = max(item.height for item in measured)
        rows = (len(measured) + self.columns - 1) // self.columns
        width = cell_width * self.columns + self.gap * (self.columns - 1)
        height = cell_height * rows + self.gap * (rows - 1)
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(height, constraints.max_height or height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        if not self.children:
            return LayoutBox(self, rect, rect, rect, version=self.node.version)
        cell_width = max(0, (rect.width - self.gap * (self.columns - 1)) // self.columns)
        boxes: list[LayoutBox] = []
        for index, child in enumerate(self.children):
            row, column = divmod(index, self.columns)
            child_rect = Rect(
                x=rect.x + column * (cell_width + self.gap),
                y=rect.y + row * (cell_width + self.gap),
                width=cell_width,
                height=cell_width,
            )
            boxes.append(
                child.arrange(
                    child_rect,
                    Constraints(max_width=cell_width, max_height=cell_width),
                )
            )
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for child in box.children:
            child.node.paint(child, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None
