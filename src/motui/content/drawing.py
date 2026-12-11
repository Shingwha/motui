"""Explicit-size cell drawing surfaces."""

from __future__ import annotations

from ..core import Constraints, Measurement, Pos, Rect, Style, Theme
from ..render import Canvas
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["DrawingCanvas"]


class DrawingCanvas:
    """A fixed-size mutable cell drawing component."""

    def __init__(
        self,
        *,
        width: int = 0,
        height: int = 0,
        theme: Theme | None = None,
    ) -> None:
        self.width = max(0, width)
        self.height = max(0, height)
        self.theme = theme
        self.node = Node()
        self._canvas = Canvas(self.width, self.height)

    def _reset(self) -> None:
        self._canvas = Canvas(self.width, self.height)
        self.node.mark_dirty()

    def resize(self, width: int, height: int) -> None:
        width, height = max(0, width), max(0, height)
        if (width, height) != (self.width, self.height):
            self.width, self.height = width, height
            self._reset()

    def text(self, x: int, y: int, text: str, style: Style | None = None) -> None:
        self._canvas.write(Pos(x=x, y=y), text, style)
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def fill(self, rect: Rect, style: Style | None = None) -> None:
        self._canvas.fill(rect, style)
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def clear(self) -> None:
        self._reset()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=min(self.height, constraints.max_height or self.height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        surface = self._canvas.surface()
        for y, row in enumerate(surface.rows[: box.rect.height]):
            x = box.rect.x
            for segment in row.segments:
                canvas.write(
                    Pos(x=x, y=box.rect.y + y),
                    segment.text,
                    segment.style,
                    link=segment.link,
                    action=segment.action,
                )
                x += segment.width

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
