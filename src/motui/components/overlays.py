"""Modal overlays: dialogs, command palette, and find bar."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Protocol, cast

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Event,
    Glyphs,
    KeyEvent,
    MouseEvent,
    PasteEvent,
    Pos,
    Rect,
    Styles,
    Theme,
    fit_text,
    visible_width,
)
from ..interaction import Command, CommandRegistry, FocusManager, FocusScope
from ..render import Renderer
from ..scene import Component, LayoutBox, Node, PaintTarget, Scene
from ..state import State
from .basic import Button, Input
from .containers import Panel
from .editing import grapheme_boundaries
from .layout import Column, Row

__all__ = [
    "ButtonSpec",
    "CommandPalette",
    "Dialog",
    "FindBar",
    "ToastStack",
    "Tooltip",
    "confirm_dialog",
    "prompt_dialog",
]


def _backspace(text: str) -> str:
    boundaries = grapheme_boundaries(text)
    return text[: boundaries[-2]] if len(boundaries) > 1 else ""


class _FocusedComponent(Protocol):
    focused: bool


@dataclass(frozen=True, slots=True)
class ButtonSpec:
    """One dialog button declaration."""

    label: str
    value: object = None
    disabled: bool = False


class Dialog:
    """A centered modal panel with a focus trap and typed close results."""

    def __init__(
        self,
        body: Component,
        *,
        title: str = "",
        buttons: Sequence[ButtonSpec] = (),
        on_close: Callable[[object | None], None] | None = None,
        on_open: Callable[[], None] | None = None,
        on_invalidate: Callable[[], None] | None = None,
        focus_manager: FocusManager | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.body = body
        self.title = title
        self.on_close = on_close
        self.on_open = on_open
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.is_open = False
        self.index = State(0)
        self.node = Node(on_invalidate=on_invalidate)
        self._host_focus = focus_manager
        self._scope: FocusScope | None = None
        self._panel_rect = Rect()
        self._frame_box: LayoutBox | None = None
        self._panel_box: LayoutBox | None = None
        self._pointer_target: Component | None = None
        self._pointer_box: LayoutBox | None = None
        self._pointer_pos: Pos | None = None
        self._pointer_moved = False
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
        self.panel = Panel(
            Column(children, gap=1),
            title=title,
            theme=self.theme,
            glyphs=self.glyphs,
        )
        self._sync_focus()

    def _body_targets(self) -> tuple[Component, ...]:
        targets = getattr(self.body, "focus_targets", None)
        if targets is not None:
            value = targets() if callable(targets) else targets
            return tuple(cast(Iterable[Component], value))
        found: list[Component] = []

        def walk(component: Component) -> None:
            if getattr(component, "focusable", False) and not getattr(component, "disabled", False):
                found.append(component)
                return
            children = getattr(component, "children", ())
            for child in children:
                walk(child)
            child = getattr(component, "child", None)
            if child is not None:
                walk(child)

        walk(self.body)
        return tuple(found)

    def _targets(self) -> tuple[Component, ...]:
        return self._body_targets() + tuple(
            button for button in self.buttons if getattr(button, "focusable", False)
        )

    def _sync_focus(self) -> None:
        focused = self._scope.focused if self._scope is not None else None
        for target in self._targets():
            if hasattr(target, "focused"):
                cast(_FocusedComponent, target).focused = target is focused
        for button in self.buttons:
            button.focused = button is focused
        if self._scope is not None:
            self.node.mark_dirty(paint=True)

    def _focus_button(self, index: int) -> None:
        enabled = [original for original, button in enumerate(self.buttons) if not button.disabled]
        if not enabled or self._scope is None:
            return
        target = enabled[index % len(enabled)]
        self.index.set(target)
        self._scope.focus(self.buttons[target])
        self._sync_focus()

    def open(self) -> None:
        if self.is_open:
            return
        self.is_open = True
        self._pointer_target = None
        self._pointer_box = None
        self._pointer_pos = None
        self._pointer_moved = False
        self._scope = FocusScope(self._targets())
        if self._scope.targets:
            self._scope.focus(self._scope.targets[0])
        if self._host_focus is not None:
            self._host_focus.push(self._scope)
        self._sync_focus()
        self.node.mark_dirty()
        if self.on_open is not None:
            self.on_open()

    def close(self, value: object | None = None) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self._pointer_target = None
        self._pointer_box = None
        self._pointer_pos = None
        self._pointer_moved = False
        if self._host_focus is not None and self._scope is not None:
            with suppress(IndexError):
                self._host_focus.pop()
        self._scope = None
        self._sync_focus()
        self.node.mark_dirty()
        if self.on_close is not None:
            self.on_close(value)

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if isinstance(event, KeyEvent):
            if event.key == "escape":
                self.close(None)
                return True
            backward = event.key == "s-tab" or (
                event.key == "tab" and "shift" in event.modifiers
            )
            if backward or event.key == "tab":
                if self._scope is not None and self._scope.next(-1 if backward else 1):
                    self._sync_focus()
                return True
            target = self._scope.focused if self._scope is not None else None
            if event.key in ("left", "right"):
                body_target = target if target in self._body_targets() else None
                hook = getattr(body_target, "on_key", None)
                if hook and hook(event):
                    return True
                if self.buttons:
                    self._focus_button(self.index.get() + (-1 if event.key == "left" else 1))
                return True
            hook = getattr(target or self.body, "on_key", None)
            if hook and hook(event):
                return True
            if event.key in ("enter", "space") and self.buttons:
                target_index = self.index.get()
                if target in self._body_targets():
                    enabled = [i for i, button in enumerate(self.buttons) if not button.disabled]
                    if enabled:
                        target_index = enabled[-1]
                self._focus_button(target_index)
                self.buttons[self.index.get()].activate()
                return True
            return True
        if isinstance(event, PasteEvent):
            target = self._scope.focused if self._scope is not None else self.body
            hook = getattr(target or self.body, "on_paste", None)
            if hook:
                hook(event)
            return True
        if isinstance(event, MouseEvent):
            if self._pointer_target is not None and self._pointer_box is not None:
                local = Pos(
                    x=event.x - self._pointer_box.rect.x,
                    y=event.y - self._pointer_box.rect.y,
                )
                if event.kind == "motion":
                    if self._pointer_pos != Pos(x=event.x, y=event.y):
                        self._pointer_moved = True
                    hook = getattr(self._pointer_target, "on_drag", None)
                    if hook:
                        hook(local, "motion")
                    return True
                if event.kind == "release":
                    hook = getattr(self._pointer_target, "on_drag", None)
                    if hook:
                        hook(local, "release")
                    stationary = (
                        not self._pointer_moved
                        and self._pointer_pos == Pos(x=event.x, y=event.y)
                        and self._pointer_box.rect.contains(Pos(x=event.x, y=event.y))
                        and event.button in ("none", "left")
                    )
                    release = getattr(self._pointer_target, "on_release", None)
                    if release:
                        release(local)
                    if stationary:
                        click = getattr(self._pointer_target, "on_click", None)
                        if click:
                            click(local)
                    self._pointer_target = None
                    self._pointer_box = None
                    self._pointer_pos = None
                    self._pointer_moved = False
                    return True
            if not self._panel_rect.contains(Pos(x=event.x, y=event.y)):
                return True
            if event.kind == "motion":
                for index in range(len(self.buttons)):
                    box = self._button_box(index)
                    if box is not None and box.rect.contains(Pos(x=event.x, y=event.y)):
                        self._focus_button(index)
                        return True
                return True
            if event.kind != "press" or event.button != "left":
                return True
            for index, button in enumerate(self.buttons):
                box = self._button_box(index)
                if box is not None and box.rect.contains(Pos(x=event.x, y=event.y)):
                    if button.disabled:
                        return True
                    self._focus_button(index)
                    self._pointer_target = button
                    self._pointer_box = box
                    self._pointer_pos = Pos(x=event.x, y=event.y)
                    self._pointer_moved = False
                    press = getattr(button, "on_press", None)
                    if press:
                        press(Pos(x=event.x - box.rect.x, y=event.y - box.rect.y))
                    return True
            hit = (
                self.panel.hit_test(self._frame_box, Pos(x=event.x, y=event.y))
                if self._frame_box is not None
                else None
            )
            if hit is not None:
                target = hit.node
                if getattr(target, "focusable", False) and self._scope is not None:
                    if not self._scope.focus(target):
                        for member in self._body_targets():
                            if self._scope.focus(member):
                                break
                    self._sync_focus()
                child_pos = Pos(x=event.x - hit.box.rect.x, y=event.y - hit.box.rect.y)
                self._pointer_target = target
                self._pointer_box = hit.box
                self._pointer_pos = Pos(x=event.x, y=event.y)
                self._pointer_moved = False
                press = getattr(target, "on_press", None)
                if press:
                    press(child_pos)
                drag = getattr(target, "on_drag", None)
                if drag:
                    drag(child_pos, "press")
                return True
            return True
        return True

    def _button_box(self, index: int) -> LayoutBox | None:
        if not 0 <= index < len(self.buttons) or self._panel_box is None:
            return None
        stack = [self._panel_box]
        while stack:
            box = stack.pop()
            if box.node is self.buttons[index]:
                return box
            stack.extend(box.children)
        return None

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
        self._panel_rect = panel_rect
        box = self.panel.arrange(
            panel_rect,
            Constraints(max_width=panel_rect.width, max_height=panel_rect.height),
        )
        self._frame_box = box
        # Retain the content box as the dialog's panel root: its direct
        # children are the body and button row, which makes body/button hit
        # testing independent of the surrounding frame implementation.
        self._panel_box = box.children[0] if box.children else box
        Renderer().paint_tree(box, canvas.clip(panel_rect))


def confirm_dialog(
    message: str,
    *,
    title: str = "Confirm",
    on_result: Callable[[bool | None], None] | None = None,
    on_close: Callable[[object | None], None] | None = None,
    on_open: Callable[[], None] | None = None,
    on_invalidate: Callable[[], None] | None = None,
    focus_manager: FocusManager | None = None,
    theme: Theme | None = None,
    glyphs: Glyphs | None = None,
    styles: Styles | None = None,
) -> Dialog:
    """Create a Yes/No/Cancel dialog; ``None`` means dismissal."""

    def closed(value: object | None) -> None:
        if on_close is not None:
            on_close(value)
        if on_result is not None:
            on_result(value if isinstance(value, bool) else None)

    from .basic import Text

    return Dialog(
        Text(message, theme=theme),
        title=title,
        buttons=(ButtonSpec("Yes", True), ButtonSpec("No", False), ButtonSpec("Cancel")),
        on_close=closed,
        on_open=on_open,
        on_invalidate=on_invalidate,
        focus_manager=focus_manager,
        theme=theme,
        glyphs=glyphs,
        styles=styles,
    )


def prompt_dialog(
    message: str,
    *,
    title: str = "Prompt",
    initial: str = "",
    on_result: Callable[[str | None], None] | None = None,
    on_open: Callable[[], None] | None = None,
    on_invalidate: Callable[[], None] | None = None,
    focus_manager: FocusManager | None = None,
    theme: Theme | None = None,
    glyphs: Glyphs | None = None,
    styles: Styles | None = None,
) -> Dialog:
    """Create a text prompt returning the input or ``None`` on dismissal."""
    from .basic import Text

    value = State(initial)

    def closed(result: object | None) -> None:
        if on_result is not None:
            on_result(value.get() if result is True else None)

    return Dialog(
        Column((Text(message, theme=theme), Input(value, theme=theme)), gap=1),
        title=title,
        buttons=(ButtonSpec("Cancel"), ButtonSpec("OK", True)),
        on_close=closed,
        on_open=on_open,
        on_invalidate=on_invalidate,
        focus_manager=focus_manager,
        theme=theme,
        glyphs=glyphs,
        styles=styles,
    )


class CommandPalette:
    """A bottom-anchored command query overlay."""

    def __init__(
        self,
        commands: CommandRegistry,
        *,
        on_close: Callable[[], None] | None = None,
        on_open: Callable[[], None] | None = None,
        on_invalidate: Callable[[], None] | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.commands = commands
        self.on_close = on_close
        self.on_open = on_open
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.is_open = False
        self.query = State("")
        self.selected = State(0)
        self.node = Node(on_invalidate=on_invalidate)
        self.query.subscribe(lambda _value: self.node.mark_dirty())
        self.selected.subscribe(lambda _value: self.node.mark_dirty(paint=True))

    def _filtered(self) -> tuple[Command, ...]:
        query = self.query.get().strip().casefold()
        if not query:
            return tuple(self.commands)
        return tuple(
            command
            for command in self.commands
            if query in command.id.casefold() or query in command.title.casefold()
        )

    def open(self) -> None:
        if self.is_open:
            return
        self.is_open = True
        self.query.set("")
        self.selected.set(0)
        self.node.mark_dirty()
        if self.on_open is not None:
            self.on_open()

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self.node.mark_dirty()
        if self.on_close is not None:
            self.on_close()

    def _insert(self, text: str) -> None:
        self.query.set(self.query.get() + text.replace("\r", "").replace("\n", ""))
        self.selected.set(0)

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if isinstance(event, PasteEvent):
            self._insert(event.text)
            return True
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
                index = min(self.selected.get(), len(filtered) - 1)
                command = filtered[index]
                if command.enabled():
                    command.handler()
                self.close()
        elif event.key == "backspace":
            self.query.set(_backspace(self.query.get()))
            self.selected.set(0)
        elif event.char:
            self._insert(event.char)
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
        border = self.glyphs.box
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
            fit_text(f"{self.glyphs.prompt} {self.query.get()}", max(0, width - 4)),
            self.theme.text.base,
        )
        filtered = self._filtered()
        for row, command in enumerate(filtered[: max(0, height - 3)]):
            marker = self.glyphs.prompt if row == self.selected.get() else " "
            row_style = self.theme.text.base.merge(
                self.theme.rows.band(selected=row == self.selected.get())
            )
            canvas.write(
                Pos(x=panel.x + 2, y=panel.y + 2 + row),
                fit_text(f"{marker} {command.title}", max(0, width - 4)),
                row_style,
            )


class FindBar:
    """A bottom-anchored search query overlay."""

    def __init__(
        self,
        on_search: Callable[[str], None],
        *,
        on_close: Callable[[], None] | None = None,
        on_open: Callable[[], None] | None = None,
        on_invalidate: Callable[[], None] | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.on_search = on_search
        self.on_close = on_close
        self.on_open = on_open
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.is_open = False
        self.query = State("")
        self.node = Node(on_invalidate=on_invalidate)
        self.query.subscribe(lambda _value: self.node.mark_dirty(paint=True))

    def open(self) -> None:
        if self.is_open:
            return
        self.is_open = True
        self.query.set("")
        self.node.mark_dirty()
        if self.on_open is not None:
            self.on_open()

    def close(self) -> None:
        if not self.is_open:
            return
        self.is_open = False
        self.node.mark_dirty()
        if self.on_close is not None:
            self.on_close()

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if isinstance(event, PasteEvent):
            self.query.set(self.query.get() + event.text.replace("\r", "").replace("\n", ""))
            return True
        if not isinstance(event, KeyEvent):
            return True
        if event.key == "escape":
            self.close()
        elif event.key == "enter":
            self.on_search(self.query.get())
            self.close()
        elif event.key == "backspace":
            self.query.set(_backspace(self.query.get()))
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
            fit_text(f"find: {self.query.get()}", max(0, width - 2)),
            self.theme.text.base,
        )


@dataclass(slots=True)
class _Toast:
    message: str
    remaining: float
    level: str = "info"


class ToastStack:
    """A deterministic stack of timed notifications advanced by :meth:`tick`."""

    def __init__(
        self,
        *,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
        max_items: int = 4,
    ) -> None:
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.max_items = max(1, max_items)
        self._items: list[_Toast] = []
        self.node = Node()

    @property
    def is_open(self) -> bool:
        return bool(self._items)

    def open(self) -> None:
        return None

    def close(self) -> None:
        self._items.clear()
        self.node.mark_dirty()

    def add(self, message: str, *, duration: float = 2.0, level: str = "info") -> None:
        if level not in {"info", "success", "warning", "danger"}:
            raise ValueError(f"unknown toast level: {level!r}")
        self._items.append(_Toast(message, max(0.0, duration), level))
        del self._items[: -self.max_items]
        self.node.mark_dirty()

    def tick(self, dt: float) -> None:
        if dt <= 0:
            return
        for item in self._items:
            item.remaining -= dt
        self._items = [item for item in self._items if item.remaining > 0]
        self.node.mark_dirty()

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
        marks = {
            "info": self.glyphs.notice_info,
            "success": self.glyphs.notice_success,
            "warning": self.glyphs.notice_warn,
            "danger": self.glyphs.notice_error,
        }
        for row, item in enumerate(reversed(self._items)):
            y = rect.bottom - 1 - row
            if y < rect.y:
                break
            band = self.theme.overlays.toast
            canvas.fill(Rect(x=rect.x, y=y, width=width, height=1), band)
            mark = marks[item.level]
            canvas.write(
                Pos(x=rect.x + 1, y=y),
                mark,
                band.merge(styles[item.level]),
            )
            canvas.write(
                Pos(x=rect.x + 2 + visible_width(mark), y=y),
                fit_text(item.message, max(0, width - 3 - visible_width(mark))),
                band.merge(self.theme.text.base),
            )


class Tooltip:
    """A small hover tooltip advanced by explicit host time."""

    def __init__(
        self,
        text: str,
        *,
        delay: float = 0.5,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.text = text
        self.delay = max(0.0, delay)
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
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
        width = min(max(4, visible_width(self.text) + 2), max(4, rect.width - 2))
        x = max(rect.x, min(self._pos.x, rect.right - width))
        y = max(rect.y, self._pos.y + 1)
        if y >= rect.bottom:
            y = max(rect.y, self._pos.y - 1)
        panel = Rect(x=x, y=y, width=width, height=1)
        band = self.theme.overlays.tooltip
        canvas.fill(panel, band)
        canvas.write(
            Pos(x=x + 1, y=y),
            fit_text(self.text, max(0, width - 2)),
            band.merge(self.theme.text.base),
        )
