"""Action and value controls for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    Styles,
    Theme,
    fit_text,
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
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.label = label
        self.state = state or State(False)
        self.on_change = on_change
        self.disabled = disabled
        self.focused = False
        self.hovered = False
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(constraints.max_width, visible_width(self.label) + 4),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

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

    def on_hover(self, pos: Pos) -> bool:
        hovered = not self.disabled
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered

    def _style(self) -> Style:
        style = self.theme.text.base.merge(
            self.theme.controls.overlay(
                hovered=self.hovered, focused=self.focused, disabled=self.disabled
            )
        )
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        return style

    def _paint_option(self, mark: str, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width <= 0:
            return
        mark_text = fit_text(mark, box.rect.width)
        if mark and not mark_text:
            return
        if mark_text:
            canvas.write(box.rect.origin, mark_text, self._style().merge(self.theme.content.accent))
        separator_x = box.rect.x + visible_width(mark_text)
        if separator_x >= box.rect.right:
            return
        style = self._style()
        canvas.write(Pos(x=separator_x, y=box.rect.y), " ", style)
        label_x = separator_x + 1
        if label_x < box.rect.right:
            canvas.write(
                Pos(x=label_x, y=box.rect.y),
                fit_text(self.label, box.rect.right - label_x),
                style,
            )

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        mark = self.glyphs.check_on if self.state.get() else self.glyphs.check_off
        self._paint_option(mark, box, canvas)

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
        mark = self.glyphs.radio_on if self.state.get() else self.glyphs.radio_off
        self._paint_option(mark, box, canvas)


class Slider:
    """A stepped scalar value control with pointer-to-value mapping."""

    focusable = True
    activatable = True

    def __init__(
        self,
        state: State[float] | None = None,
        *,
        minimum: float = 0.0,
        maximum: float = 10.0,
        step: float = 1.0,
        width: int = 20,
        on_change: Callable[[float], None] | None = None,
        disabled: bool = False,
        show_value: bool = True,
        value_text: Callable[[float], str] | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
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
        self._rect = Rect(width=self.width, height=1)
        self.on_change = on_change
        self.disabled = disabled
        self.show_value = show_value
        self.value_text: Callable[[float], str] = value_text or (lambda value: f"{value:g}")
        self.focused = False
        self.hovered = False
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def _snap(self, value: float) -> float:
        value = max(self.minimum, min(self.maximum, value))
        steps = round((value - self.minimum) / self.step)
        return max(self.minimum, min(self.maximum, self.minimum + steps * self.step))

    def _suffix(self) -> str:
        return f" {self.value_text(self.state.get())}" if self.show_value else ""

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(self.width + visible_width(self._suffix()), constraints.max_width),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def set_value(self, value: float) -> bool:
        if self.disabled:
            return False
        value = self._snap(value)
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def move(self, delta: int) -> bool:
        if self.disabled:
            return False
        value = max(self.minimum, min(self.maximum, self.state.get() + delta * self.step))
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
        if event.key in ("left", "down"):
            return self.move(-1)
        if event.key in ("right", "up"):
            return self.move(1)
        if event.key == "home":
            return self.set_value(self.minimum)
        if event.key == "end":
            return self.set_value(self.maximum)
        return False

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        track_width = max(1, self._rect.width - visible_width(self._suffix()))
        fraction = min(1.0, max(0.0, pos.x / max(1, track_width - 1)))
        return self.set_value(self.minimum + fraction * (self.maximum - self.minimum))

    def on_hover(self, pos: Pos) -> bool:
        hovered = not self.disabled
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        suffix = self._suffix()
        width = max(1, box.rect.width - visible_width(suffix))
        fraction = (self._snap(self.state.get()) - self.minimum) / (self.maximum - self.minimum)
        position = round(fraction * (width - 1))
        track = [self.glyphs.slider_track] * width
        track[position] = self.glyphs.slider_thumb
        style = self.theme.content.accent.merge(
            self.theme.controls.overlay(
                hovered=self.hovered, focused=self.focused, disabled=self.disabled
            )
        )
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        canvas.write(box.rect.origin, "".join(track) + suffix, style)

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
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.text = text
        self.on_activate = on_activate
        self.target = target
        self.disabled = disabled
        self.focused = False
        self.hovered = False
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(visible_width(self.text), constraints.max_width),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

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

    def on_hover(self, pos: Pos) -> bool:
        hovered = not self.disabled
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.content.link.merge(
            self.theme.controls.overlay(
                hovered=self.hovered, focused=self.focused, disabled=self.disabled
            )
        )
        if self.disabled:
            style = style.merge(self.theme.text.disabled)
        canvas.write(box.rect.origin, fit_text(self.text, box.rect.width), style, link=self.target)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
