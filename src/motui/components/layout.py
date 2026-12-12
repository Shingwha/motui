"""Basic layout components for MotUI 3."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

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

__all__ = [
    "Align",
    "Column",
    "Grid",
    "Padding",
    "Row",
    "Sized",
    "Spacer",
    "Split",
    "Stack",
    "TrackSpec",
]

TrackKind = Literal["fixed", "intrinsic", "flex"]


@dataclass(frozen=True, slots=True)
class TrackSpec:
    """One main-axis track for :class:`Row` or :class:`Column`.

    ``fixed`` reserves ``value`` cells, ``intrinsic`` uses the child's measured
    size, and ``flex`` shares leftover cells by ``value`` after fixed and
    intrinsic tracks are placed.  Flex tracks have a zero allocation base.
    If the non-flex bases cannot fit, they shrink proportionally; gaps are
    reduced first, so children never overlap or receive negative space.
    """

    kind: TrackKind
    value: int | float = 1

    def __post_init__(self) -> None:
        if self.kind not in ("fixed", "intrinsic", "flex"):
            raise ValueError(f"unknown track kind: {self.kind!r}")
        value: object = self.value
        if type(value) not in (int, float):
            raise TypeError("track value must be a number")
        if not math.isfinite(self.value) or self.value < 0:
            raise ValueError("track value must be finite and non-negative")
        if self.kind == "fixed" and int(self.value) != self.value:
            raise ValueError("fixed track value must be a whole number of cells")

    @property
    def cells(self) -> int:
        """The whole-cell fixed size, or zero for non-fixed tracks."""
        return int(self.value) if self.kind == "fixed" else 0


def _effective_gap(gap: int, span: int, intervals: int) -> int:
    """Reserve gaps before tracks, shrinking them evenly when space is tight."""
    return min(gap, span // intervals) if intervals > 0 else 0


def _tracks_for(
    tracks: Sequence[TrackSpec] | None, count: int
) -> tuple[TrackSpec, ...]:
    if tracks is None:
        return tuple(TrackSpec("intrinsic") for _ in range(count))
    if len(tracks) != count:
        raise ValueError("tracks must have one entry per child")
    for candidate in tracks:
        track: object = candidate
        if type(track) is not TrackSpec:
            raise TypeError("tracks must contain TrackSpec values")
    return tuple(tracks)


def _shrink_bases(bases: Sequence[int], span: int) -> list[int]:
    """Fit non-negative bases into ``span`` without overlap or negative sizes."""
    total = sum(bases)
    if total <= span:
        return list(bases)
    if total == 0:
        return [0] * len(bases)
    sizes = [span * base // total for base in bases]
    remainder = span - sum(sizes)
    for index in range(len(sizes) - 1, -1, -1):
        if remainder == 0:
            break
        if bases[index] > 0:
            sizes[index] += 1
            remainder -= 1
    return sizes


def _allocate_tracks(
    bases: Sequence[int], tracks: Sequence[TrackSpec], span: int
) -> list[int]:
    """Allocate a main-axis span after gaps have already been removed."""
    span = max(0, span)
    sizes = _shrink_bases(bases, span)
    leftover = span - sum(sizes)
    flex = [index for index, track in enumerate(tracks) if track.kind == "flex"]
    weight = sum(float(tracks[index].value) for index in flex)
    if leftover <= 0 or weight <= 0:
        return sizes
    for index in flex:
        sizes[index] += int(leftover * float(tracks[index].value) / weight)
    remainder = span - sum(sizes)
    for index in reversed(flex):
        if remainder == 0:
            break
        if tracks[index].value > 0:
            sizes[index] += 1
            remainder -= 1
    return sizes


class _LinearLayout:
    """Shared track measurement and allocation for Row and Column."""

    axis: Axis

    def __init__(
        self, children: Sequence[Component], *, gap: int, tracks: Sequence[TrackSpec] | None
    ) -> None:
        self.children = list(children)
        self.gap = max(0, gap)
        self.tracks = tuple(tracks) if tracks is not None else None
        _tracks_for(self.tracks, len(self.children))
        self.node = Node()

    def _main_span(self, constraints: Constraints) -> int:
        return constraints.max_width if self.axis is Axis.X else (
            constraints.max_height if constraints.max_height is not None else 0
        )

    def _cross_measurements(
        self, constraints: Constraints, main_span: int
    ) -> list[Measurement]:
        specs = _tracks_for(self.tracks, len(self.children))
        measured: list[Measurement] = []
        for child, spec in zip(self.children, specs, strict=True):
            if self.axis is Axis.X:
                limit = min(main_span, spec.cells) if spec.kind == "fixed" else main_span
                child_constraints = Constraints(
                    max_width=limit, max_height=constraints.max_height
                )
            else:
                limit = spec.cells if spec.kind == "fixed" else main_span
                child_constraints = Constraints(
                    max_width=constraints.max_width,
                    max_height=min(limit, main_span),
                )
            measured.append(child.measure(child_constraints))
        return measured

    def _measure_at_sizes(
        self, sizes: Sequence[int], constraints: Constraints
    ) -> list[Measurement]:
        """Measure cross-axis extents at the exact main-axis track sizes."""
        measured: list[Measurement] = []
        for child, size in zip(self.children, sizes, strict=True):
            if self.axis is Axis.X:
                child_constraints = Constraints(
                    max_width=size, max_height=constraints.max_height
                )
            else:
                child_constraints = Constraints(
                    max_width=constraints.max_width, max_height=size
                )
            measured.append(child.measure(child_constraints))
        return measured

    @staticmethod
    def _base_size(measured: Measurement, spec: TrackSpec, axis: Axis) -> int:
        if spec.kind == "fixed":
            return spec.cells
        if spec.kind == "flex":
            return 0
        return measured.width if axis is Axis.X else measured.height

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0).constrain(constraints)
        intervals = len(self.children) - 1
        if self.axis is Axis.Y and constraints.max_height is None:
            specs = _tracks_for(self.tracks, len(self.children))
            measured = [
                child.measure(
                    Constraints(
                        max_width=constraints.max_width,
                        max_height=spec.cells if spec.kind == "fixed" else None,
                    )
                )
                for child, spec in zip(self.children, specs, strict=True)
            ]
            bases = [
                self._base_size(item, spec, self.axis)
                for item, spec in zip(measured, specs, strict=True)
            ]
            main = sum(bases) + self.gap * intervals
            cross = max((item.width for item in measured), default=0)
            return Measurement(width=cross, height=main).constrain(constraints)
        preferred_span = self._main_span(constraints)
        gap = _effective_gap(self.gap, preferred_span, intervals)
        main_span = max(0, preferred_span - gap * intervals)
        measured = self._cross_measurements(constraints, main_span)
        specs = _tracks_for(self.tracks, len(self.children))
        bases = [
            self._base_size(item, spec, self.axis)
            for item, spec in zip(measured, specs, strict=True)
        ]
        sizes = _allocate_tracks(bases, specs, main_span)
        if self.axis is Axis.X:
            measured = self._measure_at_sizes(sizes, constraints)
            cross = max((item.height for item in measured), default=0)
        else:
            # Column children receive the full cross-axis width in both
            # measure and arrange; their measured widths are already final.
            cross = max((item.width for item in measured), default=0)
        main = sum(sizes) + gap * intervals
        if self.axis is Axis.X:
            return Measurement(width=main, height=cross).constrain(constraints)
        return Measurement(width=cross, height=main).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        if not self.children:
            return LayoutBox(self, rect, rect, rect, version=self.node.version)
        intervals = len(self.children) - 1
        span = rect.width if self.axis is Axis.X else rect.height
        gap = _effective_gap(self.gap, span, intervals)
        main_span = max(0, span - gap * intervals)
        if self.axis is Axis.X:
            measure_constraints = Constraints(max_width=main_span, max_height=rect.height)
        else:
            measure_constraints = Constraints(max_width=rect.width, max_height=main_span)
        measured = self._cross_measurements(measure_constraints, main_span)
        specs = _tracks_for(self.tracks, len(self.children))
        bases = [
            self._base_size(item, spec, self.axis)
            for item, spec in zip(measured, specs, strict=True)
        ]
        sizes = _allocate_tracks(bases, specs, main_span)
        cross_measurements = (
            self._measure_at_sizes(sizes, measure_constraints)
            if self.axis is Axis.X
            else measured
        )
        boxes: list[LayoutBox] = []
        at = rect.x if self.axis is Axis.X else rect.y
        for child, size, cross in zip(self.children, sizes, cross_measurements, strict=True):
            if self.axis is Axis.X:
                height = max(0, min(cross.height, rect.height))
                child_rect = Rect(x=at, y=rect.y, width=size, height=height)
            else:
                child_rect = Rect(x=rect.x, y=at, width=rect.width, height=size)
            boxes.append(
                child.arrange(
                    child_rect,
                    Constraints(max_width=child_rect.width, max_height=child_rect.height),
                )
            )
            at += size + gap
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None


class Row(_LinearLayout):
    """Place children horizontally, reserving gaps before allocating tracks.

    With no ``tracks`` every child is an equal-weight flex track.  Children
    keep their natural heights and align at the top; unused cross-axis space
    remains part of the Row.  Supply explicit ``intrinsic`` tracks for natural
    widths and unused trailing space.
    """

    axis = Axis.X

    def __init__(
        self,
        children: Sequence[Component],
        *,
        gap: int = 1,
        tracks: Sequence[TrackSpec] | None = None,
    ) -> None:
        if tracks is None:
            tracks = tuple(TrackSpec("flex") for _ in children)
        super().__init__(children, gap=gap, tracks=tracks)


class Column(_LinearLayout):
    """Place children vertically, reserving gaps before allocating tracks.

    With no ``tracks`` every child is intrinsic.  Children stretch to the
    column's width; unused height remains at the end.  ``max_height=0`` is a
    real zero-height constraint, not an unbounded one.
    """

    axis = Axis.Y

    def __init__(
        self,
        children: Sequence[Component],
        *,
        gap: int = 0,
        tracks: Sequence[TrackSpec] | None = None,
    ) -> None:
        super().__init__(children, gap=gap, tracks=tracks)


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
        if (
            len(weights) != 2
            or any(not math.isfinite(weight) for weight in weights)
            or sum(weights) <= 0
            or any(weight < 0 for weight in weights)
        ):
            raise ValueError("split needs two non-negative weights with a positive sum")
        self.first = first
        self.second = second
        self.axis = axis
        self.weights = weights
        self.gap = max(0, gap)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        total_weight = sum(self.weights)
        if self.axis is Axis.X:
            main_span = max(0, constraints.max_width - self.gap)
            first_limit = int(main_span * self.weights[0] // total_weight)
            second_limit = main_span - first_limit
            first = self.first.measure(
                Constraints(max_width=first_limit, max_height=constraints.max_height)
            )
            second = self.second.measure(
                Constraints(max_width=second_limit, max_height=constraints.max_height)
            )
            width = first.width + second.width + self.gap
            height = max(first.height, second.height)
        else:
            main_span = (
                None
                if constraints.max_height is None
                else max(0, constraints.max_height - self.gap)
            )
            if main_span is None:
                first_limit = None
                second_limit = None
            else:
                first_limit = int(main_span * self.weights[0] // total_weight)
                second_limit = main_span - first_limit
            first = self.first.measure(
                Constraints(max_width=constraints.max_width, max_height=first_limit)
            )
            second = self.second.measure(
                Constraints(max_width=constraints.max_width, max_height=second_limit)
            )
            width = max(first.width, second.width)
            height = first.height + second.height + self.gap
        return Measurement(width=width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        span = rect.width if self.axis is Axis.X else rect.height
        gap = _effective_gap(self.gap, span, 1)
        if self.axis is Axis.X:
            available = Rect(x=rect.x, y=rect.y, width=max(0, span - gap), height=rect.height)
        else:
            available = Rect(x=rect.x, y=rect.y, width=rect.width, height=max(0, span - gap))
        first_rect, second_rect = available.split(self.axis, self.weights)
        if self.axis is Axis.X:
            second_rect = Rect(
                x=second_rect.x + gap,
                y=second_rect.y,
                width=second_rect.width,
                height=second_rect.height,
            )
        elif gap:
            second_rect = Rect(
                x=second_rect.x,
                y=second_rect.y + gap,
                width=second_rect.width,
                height=second_rect.height,
            )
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
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None


class Padding:
    """Inset one child component, subtracting insets before measurement."""

    def __init__(self, child: Component, *, insets: Insets | None = None) -> None:
        self.child = child
        self.insets = insets or Insets()
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        horizontal = self.insets.left + self.insets.right
        vertical = self.insets.top + self.insets.bottom
        child = self.child.measure(
            Constraints(
                min_width=max(0, constraints.min_width - horizontal),
                max_width=max(0, constraints.max_width - horizontal),
                min_height=max(0, constraints.min_height - vertical),
                max_height=None
                if constraints.max_height is None
                else max(0, constraints.max_height - vertical),
            )
        )
        return Measurement(
            width=child.width + horizontal, height=child.height + vertical
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        horizontal = self.insets.left + self.insets.right
        vertical = self.insets.top + self.insets.bottom
        inner = Rect(
            x=rect.x + min(self.insets.left, rect.width),
            y=rect.y + min(self.insets.top, rect.height),
            width=max(0, rect.width - horizontal),
            height=max(0, rect.height - vertical),
        )
        child = self.child.arrange(
            inner, Constraints(max_width=inner.width, max_height=inner.height)
        )
        return LayoutBox(self, rect, inner, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.content_rect.contains(pos):
            return None
        return self.child.hit_test(box.children[0], pos)


class Sized:
    """Give one child an exact width and/or height, subject to parent bounds."""

    def __init__(
        self, child: Component, *, width: int | None = None, height: int | None = None
    ) -> None:
        if width is not None and width < 0:
            raise ValueError("sized width must be non-negative")
        if height is not None and height < 0:
            raise ValueError("sized height must be non-negative")
        self.child = child
        self.width = width
        self.height = height
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width_limit = (
            constraints.max_width
            if self.width is None
            else min(self.width, constraints.max_width)
        )
        height_limit = (
            constraints.max_height
            if self.height is None
            else min(self.height, constraints.max_height)
            if constraints.max_height is not None
            else self.height
        )
        child = self.child.measure(
            Constraints(max_width=width_limit, max_height=height_limit)
        )
        width = child.width if self.width is None else self.width
        height = child.height if self.height is None else self.height
        return Measurement(width=width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        measure_width = rect.width if self.width is None else min(self.width, rect.width)
        measured = self.child.measure(
            Constraints(max_width=measure_width, max_height=rect.height)
        )
        width = measure_width if self.width is not None else min(measured.width, rect.width)
        height = (
            min(measured.height, rect.height)
            if self.height is None
            else min(self.height, rect.height)
        )
        inner = Rect(x=rect.x, y=rect.y, width=width, height=height)
        child = self.child.arrange(
            inner, Constraints(max_width=inner.width, max_height=inner.height)
        )
        return LayoutBox(self, rect, inner, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.content_rect.contains(pos):
            return None
        return self.child.hit_test(box.children[0], pos)


class Spacer:
    """Empty space with an explicit size."""

    def __init__(self, *, width: int = 0, height: int = 1) -> None:
        self.width = max(0, width)
        self.height = max(0, height)
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=self.width, height=self.height).constrain(constraints)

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
            return Measurement(width=0, height=0).constrain(constraints)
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
        ).constrain(constraints)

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
        return None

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
        measured = self.child.measure(constraints)
        return Measurement(width=measured.width, height=measured.height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        measured = self.child.measure(Constraints(max_width=rect.width, max_height=rect.height))
        width = min(measured.width, rect.width)
        height = min(measured.height, rect.height)
        if self.horizontal is HorizontalAlign.LEFT:
            x = rect.x
        elif self.horizontal is HorizontalAlign.RIGHT:
            x = rect.right - width
        else:
            x = rect.x + (rect.width - width) // 2
        if self.vertical is VerticalAlign.TOP:
            y = rect.y
        elif self.vertical is VerticalAlign.BOTTOM:
            y = rect.bottom - height
        else:
            y = rect.y + (rect.height - height) // 2
        child_rect = Rect(x=x, y=y, width=width, height=height)
        child = self.child.arrange(
            child_rect,
            Constraints(max_width=child_rect.width, max_height=child_rect.height),
        )
        return LayoutBox(self, rect, child_rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.content_rect.contains(pos):
            return None
        return self.child.hit_test(box.children[0], pos)


class Grid:
    """Arrange children in a fixed number of columns.

    Measurement uses natural cell sizes.  Arrangement divides the granted
    rectangle into uniform cells after reserving gaps, using independent cell
    width and height.  Gaps shrink before cells when the rectangle is tiny.
    """

    def __init__(self, children: Sequence[Component], *, columns: int = 2, gap: int = 1) -> None:
        if columns <= 0:
            raise ValueError("grid columns must be positive")
        self.children = list(children)
        self.columns = columns
        self.gap = max(0, gap)
        self.node = Node()

    def _cell_width(self, span: int) -> int:
        gap = _effective_gap(self.gap, span, self.columns - 1)
        return max(0, (span - gap * (self.columns - 1)) // self.columns)

    def measure(self, constraints: Constraints) -> Measurement:
        if not self.children:
            return Measurement(width=0, height=0).constrain(constraints)
        cell_width = self._cell_width(constraints.max_width)
        measured = [
            child.measure(
                Constraints(max_width=cell_width, max_height=constraints.max_height)
            )
            for child in self.children
        ]
        natural_width = max(item.width for item in measured)
        natural_height = max(item.height for item in measured)
        rows = (len(measured) + self.columns - 1) // self.columns
        gap = _effective_gap(self.gap, constraints.max_width, self.columns - 1)
        width = natural_width * self.columns + gap * (self.columns - 1)
        height = natural_height * rows + self.gap * (rows - 1)
        return Measurement(width=width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        if not self.children:
            return LayoutBox(self, rect, rect, rect, version=self.node.version)
        rows = (len(self.children) + self.columns - 1) // self.columns
        cell_width = self._cell_width(rect.width)
        column_gap = _effective_gap(self.gap, rect.width, self.columns - 1)
        row_gap = _effective_gap(self.gap, rect.height, rows - 1)
        cell_height = max(0, (rect.height - row_gap * (rows - 1)) // rows)
        boxes: list[LayoutBox] = []
        for index, child in enumerate(self.children):
            row, column = divmod(index, self.columns)
            child_rect = Rect(
                x=rect.x + column * (cell_width + column_gap),
                y=rect.y + row * (cell_height + row_gap),
                width=cell_width,
                height=cell_height,
            )
            boxes.append(
                child.arrange(
                    child_rect,
                    Constraints(max_width=cell_width, max_height=cell_height),
                )
            )
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for child in reversed(box.children):
            if child.rect.contains(pos):
                return child.node.hit_test(child, pos)
        return None
