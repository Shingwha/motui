"""Quiet status, validation, notice, and shortcut components."""

from __future__ import annotations

from collections.abc import Sequence

from ..core import DEFAULT_THEME, Constraints, Measurement, Pos, Rect, Style, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Notice", "ShortcutBar", "StatusLine", "ValidationMessage"]


def _display_component(
    node: Node,
    rect: Rect,
    text: str,
    style: Style,
    canvas: PaintTarget,
) -> None:
    canvas.write(Pos(x=rect.x, y=rect.y), text[: rect.width], style)


class ValidationMessage:
    """One validation error or hint line."""

    def __init__(self, text: str = "", *, theme: Theme | None = None) -> None:
        self.text = text
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(len(self.text), constraints.max_width),
            height=1 if self.text else 0,
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        _display_component(self.node, box.rect, self.text, self.theme.status.danger, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class StatusLine:
    """A two-sided status row; the right side is right-aligned when it fits."""

    def __init__(
        self,
        *,
        left: Sequence[str] = (),
        right: Sequence[str] = (),
        theme: Theme | None = None,
    ) -> None:
        self.left = tuple(left)
        self.right = tuple(right)
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=constraints.max_width, height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        left = " ".join(self.left)
        right = " ".join(self.right)
        if right and box.rect.width > len(left) + len(right) + 1:
            canvas.write(box.rect.origin, left, self.theme.text.muted)
            canvas.write(
                Pos(x=box.rect.right - len(right), y=box.rect.y),
                right,
                self.theme.text.muted,
            )
        else:
            text = left + ("  " + right if right else "")
            canvas.write(box.rect.origin, text[: box.rect.width], self.theme.text.muted)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class Notice:
    """A quiet inline message with a semantic level."""

    def __init__(
        self,
        text: str,
        *,
        level: str = "info",
        theme: Theme | None = None,
    ) -> None:
        if level not in {"info", "success", "warning", "danger"}:
            raise ValueError(f"unknown notice level: {level!r}")
        self.text = text
        self.level = level
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(len(self.text) + 2, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        styles = {
            "info": self.theme.status.info,
            "success": self.theme.status.success,
            "warning": self.theme.status.warning,
            "danger": self.theme.status.danger,
        }
        mark = {"info": "i", "success": "✓", "warning": "!", "danger": "x"}[self.level]
        canvas.write(box.rect.origin, f"{mark} {self.text}"[: box.rect.width], styles[self.level])

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class ShortcutBar:
    """A compact row of key/label hints."""

    def __init__(
        self,
        items: Sequence[tuple[str, str]],
        *,
        theme: Theme | None = None,
    ) -> None:
        self.items = tuple(items)
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width = sum(len(key) + len(label) + 4 for key, label in self.items)
        return Measurement(width=min(width, constraints.max_width), height=1 if self.items else 0)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        x = box.rect.x
        for key, label in self.items:
            text = f" {key} {label} "
            if x >= box.rect.right:
                break
            canvas.write(Pos(x=x, y=box.rect.y), text[: box.rect.right - x], self.theme.text.muted)
            x += len(text) + 1

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
