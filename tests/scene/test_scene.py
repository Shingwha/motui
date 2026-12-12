"""Retained layout and hit-tree contracts."""

from __future__ import annotations

from motui.core import Constraints, Measurement, Pos, Rect
from motui.scene import Component, Hit, LayoutBox, Node, Scene
from motui.state import State


class Box(Component):
    def __init__(self, id: str, width: int, height: int) -> None:
        self.node = Node(id)
        self.width = width
        self.height = height

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=(
                self.height
                if constraints.max_height is None
                else min(self.height, constraints.max_height)
            ),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


def test_scene_retains_layout_and_hits_before_paint() -> None:
    scene = Scene(Box("root", 10, 5))
    tree = scene.layout(Rect(width=10, height=5))
    assert tree.generation == 1
    assert tree.root.rect == Rect(width=10, height=5)
    hit = scene.hit_test(Pos(x=2, y=1))
    assert hit is not None and hit.node is scene.root
    assert scene.hit_test(Pos(x=10, y=1)) is None


def test_scene_requires_a_layout_before_hit_testing() -> None:
    scene = Scene(Box("root", 10, 5))
    assert scene.hit_test(Pos(x=0, y=0)) is None


def test_node_dirty_propagation_reaches_ancestors() -> None:
    parent = Node("parent")
    child = Node("child")
    parent.add(child)
    parent.mark_dirty()
    child.mark_dirty(measure=False, arrange=False, paint=True)
    assert child.version == 1
    assert parent.version == 3
    assert child.dirty.paint is True


class ParentBox(Box):
    def __init__(self, child: Box | None) -> None:
        super().__init__("parent", 10, 5)
        self.child = child

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        children = () if self.child is None else (self.child.arrange(rect, constraints),)
        return LayoutBox(self, rect, rect, rect, children, version=self.node.version)


def test_hit_ancestors_run_from_root_to_direct_parent() -> None:
    leaf = Box("leaf", 10, 5)
    parent = ParentBox(leaf)
    root = ParentBox(parent)
    scene = Scene(root)
    scene.layout(Rect(width=10, height=5))
    hit = scene.hit_test(Pos(x=1, y=1))
    assert hit is not None and hit.node is leaf
    assert hit.ancestors == (root, parent)
    parent.child = None
    parent.node.mark_dirty()
    scene.layout(Rect(width=10, height=5))
    hit = scene.hit_test(Pos(x=1, y=1))
    assert hit is not None and hit.node is parent
    assert hit.ancestors == (root,)


def test_scene_layout_binds_node_invalidation_and_set_root_detaches_it() -> None:
    root = Box("root", 10, 5)
    scene = Scene(root)
    invalidations: list[None] = []
    scene.on_invalidate = lambda: invalidations.append(None)
    scene.layout(Rect(width=10, height=5))
    root.node.mark_dirty()
    assert invalidations == [None]
    replacement = Box("replacement", 10, 5)
    scene.set_root(replacement)
    root.node.mark_dirty()
    assert invalidations == [None]
    scene.layout(Rect(width=10, height=5))
    replacement.node.mark_dirty()
    assert invalidations == [None, None]


def test_node_accepts_a_constructor_invalidation_callback() -> None:
    calls: list[None] = []
    node = Node(on_invalidate=lambda: calls.append(None))
    node.mark_dirty()
    node.bind_invalidate(None)
    node.mark_dirty()
    assert calls == [None]


def test_node_bind_returns_subscription_and_marks_requested_flags() -> None:
    state = State(0)
    node = Node()
    node.dirty.clear()
    subscription = node.bind(state, measure=False, arrange=False)
    state.set(1)
    assert node.dirty.paint is True
    assert node.dirty.measure is False
    assert node.dirty.arrange is False
    version = node.version
    subscription.cancel()
    state.set(2)
    assert node.version == version


def test_scene_detaches_removed_nodes_and_binds_replacements() -> None:
    original = Box("original", 1, 1)
    parent = ParentBox(original)
    scene = Scene(parent)
    invalidations: list[None] = []
    scene.on_invalidate = lambda: invalidations.append(None)
    scene.layout(Rect(width=10, height=5))
    parent.child = None
    scene.layout(Rect(width=10, height=5))
    original.node.mark_dirty()
    assert invalidations == []
    replacement = Box("replacement", 1, 1)
    parent.child = replacement
    scene.layout(Rect(width=10, height=5))
    replacement.node.mark_dirty()
    assert invalidations == [None]
