"""Styled text components built on the shared row model."""

from __future__ import annotations

from collections.abc import Sequence

from ..core import Constraints, Measurement, Pos, Rect, Theme, visible_width
from ..render import Segment
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["RichText"]


class RichText:
    """One line of styled segments with optional links and actions."""

    def __init__(
        self,
        spans: Sequence[Segment],
        *,
        theme: Theme | None = None,
    ) -> None:
        self.spans = tuple(spans)
        self.theme = theme
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width = min(constraints.max_width, sum(visible_width(span.text) for span in self.spans))
        return Measurement(
            width=width,
            height=0 if constraints.max_height == 0 else (1 if self.spans else 0),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        x = box.rect.x
        for span in self.spans:
            if x >= box.rect.right:
                break
            canvas.write(
                Pos(x=x, y=box.rect.y),
                span.text,
                span.style,
                link=span.link,
                action=span.action,
            )
            x += visible_width(span.text)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
