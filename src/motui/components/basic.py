"""Core MotUI 3 components staged beside the 2.x tree during migration."""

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
    Style,
    Theme,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Button", "Input", "Text"]


class Text:
    """A plain wrapped text component."""

    def __init__(
        self, text: str | State[str], *, style: Style | None = None, theme: Theme | None = None
    ) -> None:
        self.text = text if isinstance(text, State) else State(text)
        self.style = style
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        lines = self.text.get().splitlines() or [""]
        return Measurement(
            width=min(constraints.max_width, max(visible_width(line) for line in lines)),
            height=min(constraints.max_height or len(lines), len(lines)),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.style or self.theme.text.base
        for row, line in enumerate(self.text.get().splitlines()):
            if row >= box.rect.height:
                break
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), line, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class Button:
    """A focusable action button with a typed callback."""

    focusable = True
    activatable = True

    def __init__(
        self,
        label: str,
        *,
        on_activate: Callable[[], None],
        disabled: bool = False,
        theme: Theme | None = None,
    ) -> None:
        self.label = label
        self.on_activate = on_activate
        self.disabled = disabled
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(constraints.max_width, visible_width(self.label) + 2), height=1
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def activate(self) -> bool:
        if self.disabled:
            return False
        self.on_activate()
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.key in ("enter", "space") and self.activate()

    def on_click(self, pos: Pos) -> bool:
        return self.activate()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.controls.overlay(focused=self.focused, disabled=self.disabled)
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        canvas.write(
            box.rect.origin, f" {self.label} ".ljust(box.rect.width)[: box.rect.width], style
        )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Input:
    """A single-line text input backed by explicit state."""

    focusable = True

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        prompt: str = "> ",
        secret: bool = False,
        theme: Theme | None = None,
    ) -> None:
        self.text = state or State("")
        self.on_change = on_change
        self.prompt = prompt
        self.secret = secret
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.text.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=constraints.max_width, height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "backspace":
            self._set(self.text.get()[:-1])
            return True
        if event.char:
            self._set(self.text.get() + event.char)
            return True
        return False

    def on_paste(self, event: PasteEvent) -> bool:
        self._set(self.text.get() + event.text)
        return True

    def _set(self, value: str) -> None:
        if self.text.set(value) and self.on_change:
            self.on_change(value)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.text.base.merge(self.theme.controls.overlay(focused=self.focused))
        value = "*" * len(self.text.get()) if self.secret else self.text.get()
        canvas.write(
            box.rect.origin,
            (self.prompt + value).ljust(box.rect.width)[: box.rect.width],
            style,
        )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
