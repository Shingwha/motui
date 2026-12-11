"""Compact data plots."""

from __future__ import annotations

from collections.abc import Sequence

from ..core import Constraints, Measurement, Pos, Rect, Style, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Sparkline"]

_MARKERS = "▁▂▃▄▅▆▇█"


class Sparkline:
    """A one-row plot over a numeric sequence."""

    def __init__(
        self,
        values: Sequence[float],
        *,
        width: int | None = None,
        style: Style | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.values = tuple(values)
        self.width = width
        self.style = style
        self.theme = theme
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width = self.width if self.width is not None else len(self.values)
        return Measurement(
            width=min(max(0, width), constraints.max_width),
            height=1 if self.values else 0,
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if not self.values:
            return
        if self.theme is None:
            from ..core import DEFAULT_THEME

            theme = DEFAULT_THEME
        else:
            theme = self.theme
        style = self.style or theme.content.accent
        low, high = min(self.values), max(self.values)
        span = high - low or 1.0
        for x in range(box.rect.width):
            index = min(len(self.values) - 1, x * len(self.values) // max(1, box.rect.width))
            level = round((self.values[index] - low) / span * (len(_MARKERS) - 1))
            canvas.write(Pos(x=box.rect.x + x, y=box.rect.y), _MARKERS[level], style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
