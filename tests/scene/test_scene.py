"""Retained layout and hit-tree contracts."""

from __future__ import annotations

from motui.core import Constraints, Measurement, Pos, Rect
from motui.scene import Component, Hit, LayoutBox, Node, Scene


class Box(Component):
    def __init__(self, id: str, width: int, height: int) -> None:
        self.node = Node(id)
        self.width = width
        self.height = height

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=min(self.height, constraints.max_height or self.height),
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
