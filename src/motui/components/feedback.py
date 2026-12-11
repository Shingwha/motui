"""Quiet status, validation, notice, and shortcut components."""

from __future__ import annotations

from collections.abc import Sequence

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    Measurement,
    Pos,
    Rect,
    Style,
    Styles,
    Theme,
    fit_text,
    seat,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Notice", "ShortcutBar", "StatusLine", "ValidationMessage"]


def _display_component(
    node: Node,
    rect: Rect,
    text: str,
    style: Style,
    canvas: PaintTarget,
) -> None:
    canvas.write(Pos(x=rect.x, y=rect.y), fit_text(text, max(0, rect.width)), style)


class ValidationMessage:
    """One validation error or hint line."""

    def __init__(
        self,
        text: str = "",
        *,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.text = text
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    def _display(self) -> str:
        return seat(self.glyphs.notice_error) + self.text if self.text else ""

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(visible_width(self._display()), constraints.max_width),
            height=0 if constraints.max_height == 0 else (1 if self.text else 0),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        _display_component(self.node, box.rect, self._display(), self.theme.status.danger, canvas)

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
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.left = tuple(left)
        self.right = tuple(right)
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        left = self.glyphs.separator.join(self.left)
        right = self.glyphs.separator.join(self.right)
        left_width = visible_width(left)
        right_width = visible_width(right)
        if right and box.rect.width > left_width + right_width + 1:
            _display_component(self.node, box.rect, left, self.theme.text.muted, canvas)
            canvas.write(
                Pos(x=box.rect.right - right_width, y=box.rect.y),
                fit_text(right, right_width),
                self.theme.text.muted,
            )
        else:
            text = left + ("  " + right if right else "")
            _display_component(self.node, box.rect, text, self.theme.text.muted, canvas)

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
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        if level not in {"info", "success", "warning", "danger"}:
            raise ValueError(f"unknown notice level: {level!r}")
        self.text = text
        self.level = level
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    def _mark(self) -> str:
        return {
            "info": self.glyphs.notice_info,
            "success": self.glyphs.notice_success,
            "warning": self.glyphs.notice_warn,
            "danger": self.glyphs.notice_error,
        }[self.level]

    def _display(self) -> str:
        return seat(self._mark()) + self.text

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(visible_width(self._display()), constraints.max_width),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        styles = {
            "info": self.theme.status.info,
            "success": self.theme.status.success,
            "warning": self.theme.status.warning,
            "danger": self.theme.status.danger,
        }
        _display_component(self.node, box.rect, self._display(), styles[self.level], canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class ShortcutBar:
    """A compact row of key/label hints."""

    def __init__(
        self,
        items: Sequence[tuple[str, str]],
        *,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.items = tuple(items)
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width = sum(visible_width(key) + visible_width(label) + 3 for key, label in self.items)
        width += max(0, len(self.items) - 1)
        return Measurement(
            width=min(width, constraints.max_width),
            height=0 if constraints.max_height == 0 else (1 if self.items else 0),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        x = box.rect.x
        for key, label in self.items:
            text = f" {key} {label} "
            if x >= box.rect.right:
                break
            canvas.write(
                Pos(x=x, y=box.rect.y),
                fit_text(text, box.rect.right - x),
                self.theme.text.muted,
            )
            x += visible_width(text) + 1

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
