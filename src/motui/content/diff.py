"""Model-backed plain-text diff views."""

from __future__ import annotations

import difflib

from ..core import Constraints, Measurement, Pos, Rect, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Diff"]


class Diff:
    """A compact line diff with added, removed, and unchanged rows."""

    def __init__(
        self,
        before: str,
        after: str,
        *,
        context: int = 3,
        theme: Theme | None = None,
    ) -> None:
        self.before = before
        self.after = after
        self.context = max(0, context)
        self.theme = theme
        self.node = Node()
        self._lines = tuple(
            difflib.ndiff(before.splitlines(), after.splitlines())
        )

    def measure(self, constraints: Constraints) -> Measurement:
        width = max((len(line) for line in self._lines), default=0)
        return Measurement(width=min(width, constraints.max_width), height=len(self._lines))

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self.theme is None:
            from ..core import DEFAULT_THEME

            theme = DEFAULT_THEME
        else:
            theme = self.theme
        for row, line in enumerate(self._lines[: box.rect.height]):
            if line.startswith("+ "):
                style = theme.status.success
            elif line.startswith("- "):
                style = theme.status.danger
            else:
                style = theme.text.base
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), line, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
