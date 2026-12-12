"""Retained layout trees, scene nodes, and hit testing."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol, TypeVar, runtime_checkable

from ..core import Constraints, Measurement, Pos, Rect, Style
from ..state import State, Subscription

__all__ = [
    "Component",
    "DirtyFlags",
    "Hit",
    "LayoutBox",
    "LayoutTree",
    "Node",
    "PaintTarget",
    "Scene",
]

T = TypeVar("T")


class DirtyFlags:
    """Independent invalidation flags for one node."""

    __slots__ = ("arrange", "measure", "paint")

    def __init__(self) -> None:
        self.measure = True
        self.arrange = True
        self.paint = True

    def clear(self) -> None:
        self.measure = self.arrange = self.paint = False


@runtime_checkable
class PaintTarget(Protocol):
    """Narrow clipped drawing interface used by components."""

    def write(
        self,
        pos: Pos,
        text: str,
        style: Style | None = None,
        *,
        link: str | None = None,
        action: str | None = None,
    ) -> None: ...

    def fill(self, rect: Rect, style: Style | None = None) -> None: ...

    def clip(self, rect: Rect) -> PaintTarget: ...


class Component(Protocol):
    """A component that measures, arranges, paints, and hit tests itself."""

    def measure(self, constraints: Constraints) -> Measurement: ...

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox: ...

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None: ...

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None: ...


class Node:
    """Concrete convenience base for identity, children, and dirty state."""

    def __init__(self, id: str = "", *, on_invalidate: Callable[[], None] | None = None) -> None:
        self.id = id
        self.children: list[Component] = []
        self.parent: Node | None = None
        self.version = 0
        self.dirty = DirtyFlags()
        self._on_invalidate = on_invalidate

    def add(self, child: Component) -> Component:
        self.children.append(child)
        if isinstance(child, Node):
            child.parent = self
        self.mark_dirty()
        return child

    def mark_dirty(self, *, measure: bool = True, arrange: bool = True, paint: bool = True) -> None:
        self.version += 1
        self.dirty.measure |= measure
        self.dirty.arrange |= arrange
        self.dirty.paint |= paint
        if self.parent is not None:
            self.parent.mark_dirty(measure=measure, arrange=arrange, paint=paint)
        if self._on_invalidate is not None:
            self._on_invalidate()

    def bind_invalidate(self, callback: Callable[[], None] | None) -> None:
        """Set the narrow invalidation sink called whenever this node is dirtied."""
        self._on_invalidate = callback

    def bind(
        self,
        state: State[T],
        *,
        measure: bool = True,
        arrange: bool = True,
        paint: bool = True,
    ) -> Subscription:
        """Mark this node when ``state`` changes and return the subscription."""
        return state.subscribe(
            lambda _value: self.mark_dirty(measure=measure, arrange=arrange, paint=paint)
        )


@dataclass(frozen=True, slots=True)
class LayoutBox:
    """One retained arrangement result."""

    node: Component
    rect: Rect
    content_rect: Rect
    clip_rect: Rect
    children: tuple[LayoutBox, ...] = ()
    version: int = 0


@dataclass(frozen=True, slots=True)
class Hit:
    """The deepest node and local position owning a cell."""

    node: Component
    box: LayoutBox
    pos: Pos
    #: Components from the root through the direct parent, excluding ``node``.
    ancestors: tuple[Component, ...] = ()


@dataclass(frozen=True, slots=True)
class LayoutTree:
    """A retained root box and its generation."""

    root: LayoutBox
    generation: int = 0

    def box(self, node_id: str) -> LayoutBox | None:
        """Find a box by node id in the retained tree."""
        stack = [self.root]
        while stack:
            box = stack.pop()
            if getattr(box.node, "id", None) == node_id:
                return box
            stack.extend(box.children)
        return None


class Scene:
    """Owns a root component and its current retained layout tree."""

    def __init__(self, root: Component) -> None:
        self.root = root
        self.tree: LayoutTree | None = None
        self.generation = 0
        self._bound_nodes: dict[int, Node] = {}
        self._bound_callback: Callable[[], None] | None = None

    def layout(self, rect: Rect, constraints: Constraints | None = None) -> LayoutTree:
        """Measure and arrange the root at ``rect``."""
        c = constraints or Constraints(
            min_width=0,
            max_width=rect.width,
            min_height=0,
            max_height=rect.height,
        )
        measurement = self.root.measure(c)
        if not measurement.fits(c):
            raise ValueError("root measurement does not fit its constraints")
        granted = rect
        root = self.root.arrange(granted, c)
        self.generation += 1
        self.tree = LayoutTree(root=root, generation=self.generation)
        self._bind_invalidation(root, self.on_invalidate)
        return self.tree

    def on_invalidate(self) -> None:
        """Narrow hook for hosts (the application requests a repaint here)."""

    def set_root(self, root: Component) -> None:
        """Replace the root and detach invalidation sinks from the old tree."""
        for node in self._bound_nodes.values():
            node.bind_invalidate(None)
        self._bound_nodes.clear()
        self._bound_callback = None
        self.root = root
        self.tree = None

    def _bind_invalidation(self, box: LayoutBox, callback: Callable[[], None] | None) -> None:
        bound: dict[int, Node] = {}
        stack = [box]
        while stack:
            current = stack.pop()
            node = (
                current.node
                if isinstance(current.node, Node)
                else getattr(current.node, "node", None)
            )
            if isinstance(node, Node):
                key = id(node)
                bound[key] = node
                if (
                    self._bound_callback != callback
                    or self._bound_nodes.get(key) is not node
                ):
                    node.bind_invalidate(callback)
            stack.extend(current.children)
        for key, node in self._bound_nodes.items():
            if key not in bound:
                node.bind_invalidate(None)
        self._bound_nodes = bound
        self._bound_callback = callback

    def hit_test(self, pos: Pos) -> Hit | None:
        """Hit test against the retained layout tree."""
        if self.tree is None:
            return None

        def walk(box: LayoutBox, ancestors: tuple[Component, ...]) -> Hit | None:
            if not box.clip_rect.contains(pos):
                return None
            for child in reversed(box.children):
                if child.clip_rect.contains(pos):
                    hit = walk(child, (*ancestors, box.node))
                    if hit is not None:
                        return hit
            hit = box.node.hit_test(box, pos)
            return replace(hit, ancestors=ancestors) if hit is not None else None

        return walk(self.tree.root, ())
