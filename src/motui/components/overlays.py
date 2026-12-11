"""Modal overlays: dialogs, command palette, and find bar."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    Border,
    Constraints,
    Event,
    KeyEvent,
    Pos,
    Rect,
    Theme,
)
from ..interaction import Command, CommandRegistry
from ..scene import Component, PaintTarget, Scene
from ..state import State
from .basic import Button
from .containers import Panel
from .layout import Column, Row

__all__ = ["ButtonSpec", "CommandPalette", "Dialog", "FindBar", "ToastStack", "Tooltip"]


@dataclass(frozen=True, slots=True)
class ButtonSpec:
    """One dialog button declaration."""

    label: str
    value: object = None
    disabled: bool = False


class Dialog:
    """A centered modal panel with typed close results."""

    def __init__(
        self,
        body: Component,
        *,
        title: str = "",
        buttons: Sequence[ButtonSpec] = (),
        on_close: Callable[[object | None], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.body = body
        self.title = title
        self.on_close = on_close
        self.theme = theme or DEFAULT_THEME
        self.is_open = False
        self.index = State(0)
        self.buttons = [
            Button(
                spec.label,
                on_activate=lambda spec=spec: self.close(spec.value),
                disabled=spec.disabled,
                theme=self.theme,
            )
            for spec in buttons
        ]
        children: list[Component] = [body]
        if self.buttons:
            children.append(Row(self.buttons, gap=1))
        self.panel = Panel(Column(children, gap=1), title=title, theme=self.theme)
        self._sync_focus()

    def _sync_focus(self) -> None:
        for index, button in enumerate(self.buttons):
            button.focused = index == self.index.get()

    def open(self) -> None:
        self.is_open = True
        self.index.set(0)
        self._sync_focus()

    def close(self, value: object | None = None) -> None:
        if not self.is_open:
            return
        self.is_open = False
        if self.on_close is not None:
            self.on_close(value)

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if isinstance(event, KeyEvent):
            if event.key == "escape":
                self.close(None)
                return True
            if event.key in ("left", "s-tab"):
                if self.buttons:
                    self.index.set((self.index.get() - 1) % len(self.buttons))
                    self._sync_focus()
                return True
            if event.key in ("right", "tab"):
                if self.buttons:
                    self.index.set((self.index.get() + 1) % len(self.buttons))
                    self._sync_focus()
                return True
            if event.key in ("enter", "space") and self.buttons:
                self.buttons[self.index.get()].activate()
                return True
            hook = getattr(self.body, "on_key", None)
            if hook and hook(event):
                return True
        return True

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        canvas.fill(rect, self.theme.overlays.scrim)
        max_width = max(1, min(72, rect.width - 4))
        max_height = max(1, rect.height - 4)
        measured = self.panel.measure(Constraints(max_width=max_width, max_height=max_height))
        width = min(rect.width, measured.width)
        height = min(rect.height, measured.height)
        left = rect.x + max(0, (rect.width - width) // 2)
        top = rect.y + max(0, (rect.height - height) // 2)
        panel_rect = Rect(x=left, y=top, width=width, height=height)
        box = self.panel.arrange(
            panel_rect,
            Constraints(max_width=panel_rect.width, max_height=panel_rect.height),
        )
        self.panel.paint(box, canvas.clip(panel_rect))


class CommandPalette:
    """A bottom-anchored command query overlay."""

    def __init__(
        self,
        commands: CommandRegistry,
        *,
        on_close: Callable[[], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.commands = tuple(commands)
        self.on_close = on_close
        self.theme = theme or DEFAULT_THEME
        self.is_open = False
        self.query = State("")
        self.selected = State(0)

    def _filtered(self) -> tuple[Command, ...]:
        query = self.query.get().strip().lower()
        if not query:
            return self.commands
        return tuple(
            command
            for command in self.commands
            if query in command.id.lower() or query in command.title.lower()
        )

    def open(self) -> None:
        self.is_open = True
        self.query.set("")
        self.selected.set(0)

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        if self.on_close is not None:
            self.on_close()

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if not isinstance(event, KeyEvent):
            return True
        filtered = self._filtered()
        if event.key == "escape":
            self.close()
        elif event.key == "up":
            if filtered:
                self.selected.set((self.selected.get() - 1) % len(filtered))
        elif event.key == "down":
            if filtered:
                self.selected.set((self.selected.get() + 1) % len(filtered))
        elif event.key == "enter":
            if filtered:
                command = filtered[self.selected.get()]
                if command.enabled():
                    command.handler()
                self.close()
        elif event.key == "backspace":
            self.query.set(self.query.get()[:-1])
            self.selected.set(0)
        elif event.char:
            self.query.set(self.query.get() + event.char)
            self.selected.set(0)
        return True

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        width = min(72, rect.width)
        height = min(10, rect.height)
        left = rect.x
        top = rect.bottom - height
        panel = Rect(x=left, y=top, width=width, height=height)
        border = Border.square()
        style = self.theme.borders.base
        canvas.write(Pos(x=panel.x, y=panel.y), border.top_left, style)
        canvas.write(Pos(x=panel.x + 1, y=panel.y), border.top * max(0, width - 2), style)
        canvas.write(Pos(x=panel.right - 1, y=panel.y), border.top_right, style)
        canvas.write(Pos(x=panel.x, y=panel.bottom - 1), border.bottom_left, style)
        canvas.write(
            Pos(x=panel.x + 1, y=panel.bottom - 1), border.bottom * max(0, width - 2), style
        )
        canvas.write(Pos(x=panel.right - 1, y=panel.bottom - 1), border.bottom_right, style)
        for y in range(panel.y + 1, panel.bottom - 1):
            canvas.write(Pos(x=panel.x, y=y), border.left, style)
            canvas.write(Pos(x=panel.right - 1, y=y), border.right, style)
        canvas.write(
            Pos(x=panel.x + 2, y=panel.y + 1),
            f"> {self.query.get()}"[: max(0, width - 4)],
            self.theme.text.base,
        )
        filtered = self._filtered()
        for row, command in enumerate(filtered[: max(0, height - 3)]):
            marker = ">" if row == self.selected.get() else " "
            style = (
                self.theme.content.accent if row == self.selected.get() else self.theme.text.base
            )
            canvas.write(
                Pos(x=panel.x + 2, y=panel.y + 2 + row),
                f"{marker} {command.title}"[: max(0, width - 4)],
                style,
            )


class FindBar:
    """A bottom-anchored search query overlay."""

    def __init__(
        self,
        on_search: Callable[[str], None],
        *,
        on_close: Callable[[], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.on_search = on_search
        self.on_close = on_close
        self.theme = theme or DEFAULT_THEME
        self.is_open = False
        self.query = State("")

    def open(self) -> None:
        self.is_open = True
        self.query.set("")

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        if self.on_close is not None:
            self.on_close()

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if not isinstance(event, KeyEvent):
            return True
        if event.key == "escape":
            self.close()
        elif event.key == "enter":
            self.on_search(self.query.get())
            self.close()
        elif event.key == "backspace":
            self.query.set(self.query.get()[:-1])
        elif event.char:
            self.query.set(self.query.get() + event.char)
        return True

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        width = min(72, rect.width)
        y = rect.bottom - 1
        canvas.fill(Rect(x=rect.x, y=y, width=width, height=1), self.theme.overlays.toast)
        canvas.write(
            Pos(x=rect.x + 1, y=y),
            f"find: {self.query.get()}"[: max(0, width - 2)],
            self.theme.text.base,
        )


@dataclass(slots=True)
class _Toast:
    message: str
    remaining: float
    level: str = "info"


class ToastStack:
    """A deterministic stack of timed notifications.

    The host advances time with :meth:`tick`; the overlay never reads a clock.
    """

    def __init__(self, *, theme: Theme | None = None, max_items: int = 4) -> None:
        self.theme = theme or DEFAULT_THEME
        self.max_items = max(1, max_items)
        self._items: list[_Toast] = []

    @property
    def is_open(self) -> bool:
        return bool(self._items)

    def open(self) -> None:
        return None

    def close(self) -> None:
        self._items.clear()

    def add(self, message: str, *, duration: float = 2.0, level: str = "info") -> None:
        if level not in {"info", "success", "warning", "danger"}:
            raise ValueError(f"unknown toast level: {level!r}")
        self._items.append(_Toast(message, max(0.0, duration), level))
        del self._items[: -self.max_items]

    def tick(self, dt: float) -> None:
        if dt <= 0:
            return
        for item in self._items:
            item.remaining -= dt
        self._items = [item for item in self._items if item.remaining > 0]

    def handle_event(self, event: Event) -> bool:
        if isinstance(event, KeyEvent) and event.key == "escape" and self._items:
            self.close()
            return True
        return False

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self._items:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        width = min(72, rect.width)
        styles = {
            "info": self.theme.status.info,
            "success": self.theme.status.success,
            "warning": self.theme.status.warning,
            "danger": self.theme.status.danger,
        }
        for row, item in enumerate(reversed(self._items)):
            y = rect.bottom - 1 - row
            if y < rect.y:
                break
            canvas.fill(Rect(x=rect.x, y=y, width=width, height=1), self.theme.overlays.toast)
            canvas.write(
                Pos(x=rect.x + 1, y=y),
                item.message[: max(0, width - 2)],
                styles[item.level],
            )


class Tooltip:
    """A small hover tooltip advanced by explicit host time."""

    def __init__(
        self,
        text: str,
        *,
        delay: float = 0.5,
        theme: Theme | None = None,
    ) -> None:
        self.text = text
        self.delay = max(0.0, delay)
        self.theme = theme or DEFAULT_THEME
        self._remaining = 0.0
        self._pos: Pos | None = None

    @property
    def is_open(self) -> bool:
        return self._pos is not None and self._remaining <= 0

    def open(self) -> None:
        if self._pos is None:
            self._pos = Pos()
        self._remaining = self.delay

    def close(self) -> None:
        self._pos = None
        self._remaining = 0.0

    def show(self, pos: Pos) -> None:
        self._pos = pos
        self._remaining = self.delay

    def tick(self, dt: float) -> None:
        if self._pos is not None and dt > 0:
            self._remaining = max(0.0, self._remaining - dt)

    def handle_event(self, event: Event) -> bool:
        return False

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open or self._pos is None:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        width = min(max(4, len(self.text) + 2), max(4, rect.width - 2))
        x = max(rect.x, min(self._pos.x, rect.right - width))
        y = max(rect.y, self._pos.y + 1)
        if y >= rect.bottom:
            y = max(rect.y, self._pos.y - 1)
        panel = Rect(x=x, y=y, width=width, height=1)
        canvas.fill(panel, self.theme.overlays.tooltip)
        canvas.write(Pos(x=x + 1, y=y), self.text[: max(0, width - 2)], self.theme.text.base)
