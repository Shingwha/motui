"""Action and value controls for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable

from ..core import (
    DEFAULT_THEME,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Checkbox", "Link", "Radio", "Slider", "Toggle"]


class Toggle:
    """A boolean toggle with a typed change callback."""

    focusable = True
    activatable = True

    def __init__(
        self,
        label: str,
        state: State[bool] | None = None,
        *,
        on_change: Callable[[bool], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
    ) -> None:
        self.label = label
        self.state = state or State(False)
        self.on_change = on_change
        self.disabled = disabled
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(constraints.max_width, visible_width(self.label) + 4),
            height=1,
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def toggle(self) -> bool:
        if self.disabled:
            return False
        value = not self.state.get()
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.key in ("enter", "space") and self.toggle()

    def on_click(self, pos: Pos) -> bool:
        return self.toggle()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        mark = "[x]" if self.state.get() else "[ ]"
        style = self.theme.text.base.merge(
            self.theme.controls.overlay(focused=self.focused, disabled=self.disabled)
        )
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        canvas.write(box.rect.origin, f"{mark} {self.label}"[: box.rect.width], style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Checkbox(Toggle):
    """A standalone checkbox; same boolean model as :class:`Toggle`."""


class Radio(Toggle):
    """A standalone radio option that can only be selected."""

    def toggle(self) -> bool:
        if self.disabled or self.state.get():
            return False
        if self.state.set(True) and self.on_change:
            self.on_change(True)
        return True

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        mark = "(*)" if self.state.get() else "( )"
        style = self.theme.text.base.merge(
            self.theme.controls.overlay(focused=self.focused, disabled=self.disabled)
        )
        canvas.write(box.rect.origin, f"{mark} {self.label}"[: box.rect.width], style)


class Slider:
    """A stepped scalar value control."""

    focusable = True

    def __init__(
        self,
        state: State[float] | None = None,
        *,
        minimum: float = 0.0,
        maximum: float = 10.0,
        step: float = 1.0,
        width: int = 20,
        on_change: Callable[[float], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        if maximum <= minimum:
            raise ValueError("slider maximum must be greater than minimum")
        if step <= 0:
            raise ValueError("slider step must be positive")
        self.state = state or State(minimum)
        self.minimum = minimum
        self.maximum = maximum
        self.step = step
        self.width = max(1, width)
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(self.width, constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def move(self, delta: int) -> bool:
        value = max(self.minimum, min(self.maximum, self.state.get() + delta * self.step))
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key in ("left", "down"):
            return self.move(-1)
        if event.key in ("right", "up"):
            return self.move(1)
        if event.key == "home":
            return self.move(-int((self.state.get() - self.minimum) / self.step))
        if event.key == "end":
            return self.move(int((self.maximum - self.state.get()) / self.step))
        return False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        width = max(1, box.rect.width)
        fraction = (self.state.get() - self.minimum) / (self.maximum - self.minimum)
        position = round(fraction * (width - 1))
        track = ["-"] * width
        track[position] = "o"
        style = self.theme.content.accent.merge(self.theme.controls.overlay(focused=self.focused))
        canvas.write(box.rect.origin, "".join(track), style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Link:
    """An action-bearing text link with an optional OSC 8 target."""

    focusable = True
    activatable = True

    def __init__(
        self,
        text: str,
        *,
        on_activate: Callable[[], None] | None = None,
        target: str | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
    ) -> None:
        self.text = text
        self.on_activate = on_activate
        self.target = target
        self.disabled = disabled
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(width=min(visible_width(self.text), constraints.max_width), height=1)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def activate(self) -> bool:
        if self.disabled:
            return False
        if self.on_activate:
            self.on_activate()
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.key in ("enter", "space") and self.activate()

    def on_click(self, pos: Pos) -> bool:
        return self.activate()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.content.link.merge(
            self.theme.controls.overlay(focused=self.focused, disabled=self.disabled)
        )
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        canvas.write(box.rect.origin, self.text[: box.rect.width], style, link=self.target)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
