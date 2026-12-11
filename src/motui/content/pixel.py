"""Optional sub-cell braille drawing component."""

from __future__ import annotations

from ..core import Constraints, Measurement, Pos, Rect, Style, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["PixelCanvas"]

_BITS = ((0x01, 0x08), (0x02, 0x10), (0x04, 0x20), (0x40, 0x80))


class PixelCanvas:
    """A fixed-size 2x4 sub-cell canvas quantized to braille glyphs."""

    def __init__(
        self,
        *,
        width: int = 0,
        height: int = 0,
        style: Style | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.width = max(0, width)
        self.height = max(0, height)
        self.style = style
        self.theme = theme
        self.node = Node()
        self._dots: set[tuple[int, int]] = set()

    def resize(self, width: int, height: int) -> None:
        width, height = max(0, width), max(0, height)
        if (width, height) != (self.width, self.height):
            self.width, self.height = width, height
            self._dots.clear()
            self.node.mark_dirty()

    def plot(self, x: int, y: int) -> None:
        if 0 <= x < self.width * 2 and 0 <= y < self.height * 4:
            self._dots.add((x, y))
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def line(self, x0: int, y0: int, x1: int, y1: int) -> None:
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.plot(x0, y0)
            if x0 == x1 and y0 == y1:
                break
            step = 2 * err
            if step >= dy:
                err += dy
                x0 += sx
            if step <= dx:
                err += dx
                y0 += sy

    def clear(self) -> None:
        self._dots.clear()
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width, constraints.max_width),
            height=min(self.height, constraints.max_height or self.height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self.theme is None:
            from ..core import DEFAULT_THEME

            theme = DEFAULT_THEME
        else:
            theme = self.theme
        style = self.style or theme.content.accent
        for cy in range(min(self.height, box.rect.height)):
            for cx in range(min(self.width, box.rect.width)):
                bits = 0
                for row, (left, right) in enumerate(_BITS):
                    if (cx * 2, cy * 4 + row) in self._dots:
                        bits |= left
                    if (cx * 2 + 1, cy * 4 + row) in self._dots:
                        bits |= right
                if bits:
                    canvas.write(
                        Pos(x=box.rect.x + cx, y=box.rect.y + cy),
                        chr(0x2800 + bits),
                        style,
                    )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
