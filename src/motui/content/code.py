"""Plain and syntax-tinted code blocks."""

from __future__ import annotations

from ..core import Constraints, Measurement, Pos, Rect, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Code"]


class Code:
    """A plain code block with optional line numbers."""

    def __init__(
        self,
        text: str,
        *,
        language: str = "",
        line_numbers: bool = True,
        theme: Theme | None = None,
    ) -> None:
        self.text = text
        self.language = language
        self.line_numbers = line_numbers
        self.theme = theme
        self.node = Node()

    def _lines(self) -> list[str]:
        return self.text.splitlines() or [""]

    def measure(self, constraints: Constraints) -> Measurement:
        lines = self._lines()
        prefix = len(str(len(lines))) + 2 if self.line_numbers else 0
        width = max((len(line) for line in lines), default=0) + prefix
        return Measurement(width=min(width, constraints.max_width), height=len(lines))

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        theme = self.theme
        if theme is None:
            from ..core import DEFAULT_THEME

            theme = DEFAULT_THEME
        for row, line in enumerate(self._lines()[: box.rect.height]):
            prefix = f"{row + 1:>2} " if self.line_numbers else ""
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), prefix + line, theme.content.code)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
