"""Multi-line text input for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable

from ..core import (
    DEFAULT_THEME,
    Constraints,
    KeyEvent,
    Measurement,
    PasteEvent,
    Pos,
    Rect,
    Theme,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["TextArea"]


class TextArea:
    """A multi-line, state-backed text area with typed change callbacks."""

    focusable = True

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        prompt: str = "",
        secret: bool = False,
        read_only: bool = False,
        max_rows: int | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.text = state or State("")
        self.on_change = on_change
        self.prompt = prompt
        self.secret = secret
        self.read_only = read_only
        self.max_rows = max_rows
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.text.subscribe(lambda _value: self.node.mark_dirty())

    def _lines(self) -> list[str]:
        return self.text.get().split("\n")

    def _set(self, value: str) -> None:
        if not self.read_only and self.text.set(value) and self.on_change:
            self.on_change(value)

    def insert(self, value: str) -> bool:
        self._set(self.text.get() + value)
        return not self.read_only

    def delete_backward(self) -> bool:
        if self.read_only or not self.text.get():
            return False
        self._set(self.text.get()[:-1])
        return True

    def measure(self, constraints: Constraints) -> Measurement:
        lines = self._lines()
        width = max((len(line) for line in lines), default=0) + len(self.prompt)
        height = len(lines)
        if self.max_rows is not None:
            height = min(height, self.max_rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=min(width, constraints.max_width), height=height)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "backspace":
            return self.delete_backward()
        if event.key == "enter":
            return self.insert("\n")
        if event.char:
            return self.insert(event.char)
        return False

    def on_paste(self, event: PasteEvent) -> bool:
        return self.insert(event.text)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.text.base.merge(self.theme.controls.overlay(focused=self.focused))
        if self.read_only:
            style = style.merge(self.theme.text.disabled)
        for row, line in enumerate(self._lines()[: box.rect.height]):
            if self.secret:
                line = "*" * len(line)
            prefix = self.prompt if row == 0 else ""
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), prefix + line, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
