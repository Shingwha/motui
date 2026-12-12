"""Small decorative components built from theme roles and shared glyphs."""

from __future__ import annotations

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    Measurement,
    Pos,
    Rect,
    Theme,
    ellipsize_tail,
    fit_text,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Divider"]


class Divider:
    """A one-cell horizontal rule with an optional centered label.

    ``char`` overrides ``glyphs.horizontal_rule``.  ``max_width`` caps the
    preferred width; otherwise the divider fills the offered width.  The rule
    uses ``theme.chrome.divider`` and the label uses ``theme.text.muted``.
    """

    def __init__(
        self,
        label: str = "",
        char: str | None = None,
        max_width: int | None = None,
        *,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
    ) -> None:
        if max_width is not None and max_width < 0:
            raise ValueError("divider max_width must be non-negative")
        self.label = label
        self.char = char
        self.max_width = max_width
        self.theme = theme or DEFAULT_THEME
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    @property
    def rule(self) -> str:
        """The configured rule glyph, falling back to the shared vocabulary."""
        return self.glyphs.horizontal_rule if self.char is None else self.char

    def _width(self, constraints: Constraints) -> int:
        preferred = constraints.max_width
        if self.max_width is not None:
            preferred = min(preferred, self.max_width)
        return max(constraints.min_width, preferred)

    def measure(self, constraints: Constraints) -> Measurement:
        width = self._width(constraints)
        height = 1 if width > 0 and constraints.max_height != 0 else 0
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=width, height=max(constraints.min_height, height))

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        width = min(rect.width, self.max_width) if self.max_width is not None else rect.width
        content = Rect(x=rect.x, y=rect.y, width=width, height=min(1, rect.height))
        return LayoutBox(self, rect, content, rect, version=self.node.version)

    def _rule(self, width: int) -> str:
        if width <= 0 or not self.rule:
            return ""
        return fit_text(self.rule * width, width)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        width = box.content_rect.width
        if width <= 0 or box.content_rect.height <= 0:
            return
        if not self.label:
            canvas.write(box.content_rect.origin, self._rule(width), self.theme.chrome.divider)
            return
        label = ellipsize_tail(f" {self.label} ", width)
        label_width = visible_width(label)
        left = max(0, (width - label_width) // 2)
        right = width - left - label_width
        if left:
            canvas.write(box.content_rect.origin, self._rule(left), self.theme.chrome.divider)
        canvas.write(
            Pos(x=box.content_rect.x + left, y=box.content_rect.y),
            label,
            self.theme.text.muted,
        )
        if right:
            canvas.write(
                Pos(x=box.content_rect.x + left + label_width, y=box.content_rect.y),
                self._rule(right),
                self.theme.chrome.divider,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.content_rect.contains(pos) else None
