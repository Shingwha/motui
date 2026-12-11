"""Core MotUI 3 components staged beside the 2.x tree during migration."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum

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
    WrapMode,
    cell_spans,
    ellipsize_tail,
    fit_text,
    seat,
    visible_width,
    wrap_text,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State
from .editing import TextEditor

__all__ = ["Button", "ButtonKind", "Input", "Text"]


def _hard_wrap(line: str, width: int) -> list[str]:
    if width <= 0 or not line:
        return [""]
    rows: list[str] = []
    start = 0
    used = 0
    for cell_start, cell_end, cell_width in cell_spans(line):
        if used and used + cell_width > width:
            rows.append(line[start:cell_start])
            start = cell_start
            used = 0
        if cell_width > width and used:
            rows.append(line[start:cell_start])
            start = cell_start
            used = 0
        used += cell_width
        if cell_width > width:
            rows.append(line[start:cell_end])
            start = cell_end
            used = 0
    if start < len(line):
        rows.append(line[start:])
    return rows or [""]


def _text_lines(text: str, width: int, wrap: WrapMode) -> list[str]:
    logical = text.split("\n")
    if wrap in (WrapMode.ELLIPSIS, WrapMode.CLIP, WrapMode.OVERFLOW):
        return logical
    rows: list[str] = []
    for line in logical:
        if wrap is WrapMode.CHAR:
            rows.extend(_hard_wrap(line, width))
        else:
            rows.extend(wrap_text(line, width))
    return rows


class Text:
    """A display-width-aware text component, word-wrapped by default."""

    def __init__(
        self,
        text: str | State[str],
        *,
        style: Style | None = None,
        theme: Theme | None = None,
        wrap: WrapMode = WrapMode.WORD,
    ) -> None:
        self.text = text if isinstance(text, State) else State(text)
        self.style = style
        self.theme = theme or DEFAULT_THEME
        self.wrap = wrap
        self.node = Node()
        self.text.subscribe(lambda _value: self.node.mark_dirty())

    @property
    def natural_width(self) -> int:
        """Unwrapped display width, useful to horizontal scroll containers."""
        return max((visible_width(line) for line in self.text.get().split("\n")), default=0)

    def _lines(self, width: int) -> list[str]:
        rows = _text_lines(self.text.get(), width, self.wrap)
        if self.wrap is WrapMode.CLIP:
            return [fit_text(line, width) for line in rows]
        if self.wrap is WrapMode.ELLIPSIS:
            return [ellipsize_tail(line, width) for line in rows]
        return rows

    def measure(self, constraints: Constraints) -> Measurement:
        rows = self._lines(constraints.max_width)
        width = min(constraints.max_width, max((visible_width(line) for line in rows), default=0))
        height = len(rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.style or self.theme.text.base
        for row, line in enumerate(self._lines(box.rect.width)):
            if row >= box.rect.height:
                break
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), line, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class ButtonKind(Enum):
    """Semantic button emphasis."""

    NEUTRAL = "neutral"
    PRIMARY = "primary"
    GHOST = "ghost"
    DANGER = "danger"


class Button:
    """A focusable action button with typed callbacks and pointer states."""

    focusable = True
    activatable = True

    def __init__(
        self,
        label: str,
        *,
        on_activate: Callable[[], None],
        disabled: bool = False,
        theme: Theme | None = None,
        kind: ButtonKind | str = ButtonKind.NEUTRAL,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.label = label
        self.on_activate = on_activate
        self.disabled = disabled
        self.focused = False
        self.hovered = False
        self.pressed = False
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.kind = kind if isinstance(kind, ButtonKind) else ButtonKind(kind)
        self.glyphs = glyphs or GLYPHS
        self.styles = styles
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=min(constraints.max_width, visible_width(self.label) + 2),
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def activate(self) -> bool:
        if self.disabled:
            return False
        self.pressed = False
        self.on_activate()
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.kind != "release" and event.key in ("enter", "space") and self.activate()

    def on_hover(self, pos: Pos) -> bool:
        if self.disabled or self.hovered:
            return False
        self.hovered = True
        self.node.mark_dirty()
        return True

    def on_hover_leave(self, pos: Pos) -> bool:
        if not self.hovered:
            return False
        self.hovered = False
        self.node.mark_dirty()
        return True

    def on_press(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        self.pressed = True
        self.node.mark_dirty()
        return True

    def on_release(self, pos: Pos) -> bool:
        if not self.pressed:
            return False
        self.pressed = False
        self.node.mark_dirty()
        return True

    def on_click(self, pos: Pos) -> bool:
        self.pressed = False
        return self.activate()

    def _base_style(self) -> Style:
        theme = self.theme
        if self.kind is ButtonKind.PRIMARY:
            base = theme.surfaces.accent.merge(theme.text.inverse)
        elif self.kind is ButtonKind.DANGER:
            base = theme.surfaces.danger.merge(theme.text.inverse)
        elif self.kind is ButtonKind.GHOST:
            base = theme.content.accent
        else:
            base = theme.surfaces.control.merge(theme.text.base)
        if self.disabled and self.kind in (ButtonKind.PRIMARY, ButtonKind.DANGER):
            base = theme.surfaces.inactive.merge(theme.text.disabled)
        return base

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        theme = self.theme
        style = self._base_style().merge(
            theme.controls.overlay(
                hovered=self.hovered,
                focused=self.focused,
                pressed=self.pressed,
                disabled=self.disabled,
            )
        )
        if self.disabled:
            style = style.merge(theme.text.disabled)
        label = fit_text(f" {self.label} ", box.rect.width)
        padding = " " * max(0, box.rect.width - visible_width(label))
        canvas.write(box.rect.origin, label + padding, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Input(TextEditor):
    """A single-line, grapheme-aware editor backed by explicit state."""

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        prompt: str | None = None,
        secret: bool = False,
        read_only: bool = False,
        placeholder: str = "",
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        selected_glyphs = glyphs or GLYPHS
        super().__init__(
            state,
            on_change=on_change,
            prompt=seat(selected_glyphs.prompt) if prompt is None else prompt,
            secret=secret,
            read_only=read_only,
            placeholder=placeholder,
            theme=theme,
            glyphs=selected_glyphs,
            styles=styles,
        )
        self._multiline = False

    def _normalize(self, value: str) -> str:
        return value.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
