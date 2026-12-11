"""Thin presets over the MotUI 3 component primitives."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import Enum
from typing import Protocol, overload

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

__all__ = [
    "Autocomplete",
    "CheckboxGroup",
    "ComboBox",
    "ContextMenu",
    "MenuBar",
    "MultiSelect",
    "NavList",
    "Option",
    "RadioGroup",
    "Select",
    "SelectionMode",
    "Tabs",
]

class _OptionLabelFactory(Protocol):
    def __call__(self, text: str, description: str = "") -> Option: ...


class _LabelDescriptor:
    @overload
    def __get__(self, instance: None, owner: type[Option]) -> _OptionLabelFactory: ...

    @overload
    def __get__(self, instance: Option, owner: type[Option]) -> str: ...

    def __get__(
        self, instance: Option | None, owner: type[Option]
    ) -> str | _OptionLabelFactory:
        if instance is None:
            def from_label(text: str, description: str = "") -> Option:
                return owner(text, text, description)

            return from_label
        return object.__getattribute__(instance, "_label")


class Option:
    """One selectable label/value pair with an explicit value.

    ``None`` is a valid value. Use :meth:`label` when the label itself is the
    value; constructing ``Option(text)`` without a value is intentionally an
    error.
    """

    __slots__ = ("_label", "description", "value")
    label = _LabelDescriptor()

    def __init__(self, label: str, value: object, description: str = "") -> None:
        self._label = label
        self.value = value
        self.description = description

    @property
    def resolved_value(self) -> object:
        return self.value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Option):
            return NotImplemented
        return (
            self.label,
            self.value,
            self.description,
        ) == (
            other.label,
            other.value,
            other.description,
        )

    def __hash__(self) -> int:
        return hash((self.label, self.value, self.description))

    def __repr__(self) -> str:
        return (
            f"Option(label={self.label!r}, value={self.value!r}, "
            f"description={self.description!r})"
        )


class SelectionMode(Enum):
    """Selection behavior shared by option views."""

    SINGLE = "single"
    MULTIPLE = "multiple"
    TOGGLE = "toggle"


def _options(values: Sequence[str | Option]) -> tuple[Option, ...]:
    return tuple(
        value if isinstance(value, Option) else Option.label(str(value)) for value in values
    )


class Select:
    """A compact vertical single-selection view."""

    focusable = True
    activatable = True

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        max_rows: int | None = 8,
        on_change: Callable[[object], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.options = _options(options)
        self.state = state or State(0)
        self.max_rows = max_rows
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    @property
    def selected(self) -> Option | None:
        index = self.state.get()
        return self.options[index] if 0 <= index < len(self.options) else None

    def measure(self, constraints: Constraints) -> Measurement:
        width = max((visible_width(option.label) for option in self.options), default=0) + 2
        height = (
            len(self.options) if self.max_rows is None else min(len(self.options), self.max_rows)
        )
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(height, constraints.max_height or height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        target = max(0, min(index, len(self.options) - 1)) if self.options else 0
        changed = self.state.set(target)
        if changed and self.on_change and self.selected is not None:
            self.on_change(self.selected.resolved_value)
        return changed

    def move(self, delta: int) -> bool:
        return self.select(self.state.get() + delta)

    def activate(self) -> bool:
        option = self.selected
        if option is None:
            return False
        if self.on_change:
            self.on_change(option.resolved_value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "up":
            return self.move(-1)
        if event.key == "down":
            return self.move(1)
        if event.key == "home":
            return self.select(0)
        if event.key == "end":
            return self.select(len(self.options) - 1)
        if event.key in ("enter", "space"):
            return self.activate()
        return False

    def _marker(self, index: int) -> str:
        return ">" if index == self.state.get() else " "

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        start = max(
            0, min(self.state.get() - box.rect.height + 1, len(self.options) - box.rect.height)
        )
        for row, index in enumerate(range(start, min(len(self.options), start + box.rect.height))):
            option = self.options[index]
            style = self.theme.text.base
            if index == self.state.get():
                style = style.merge(self.theme.rows.active)
            text = f"{self._marker(index)} {option.label}"
            if option.description:
                text += f"  {option.description}"
            canvas.write(Pos(x=box.rect.x, y=box.rect.y + row), text[: box.rect.width], style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class MultiSelect(Select):
    """A multiple-selection option view."""

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        marked: State[frozenset[int]] | None = None,
        max_rows: int | None = 8,
        on_change: Callable[[list[object]], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        super().__init__(options, state, max_rows=max_rows, theme=theme)
        self.marked = marked or State(frozenset())
        self.on_change = on_change
        self.marked.subscribe(lambda _value: self.node.mark_dirty())

    @property
    def values(self) -> list[object]:
        return [
            option.resolved_value
            for index, option in enumerate(self.options)
            if index in self.marked.get()
        ]

    def toggle(self) -> bool:
        if not self.options:
            return False
        marked = set(self.marked.get())
        index = self.state.get()
        if index in marked:
            marked.remove(index)
        else:
            marked.add(index)
        self.marked.set(frozenset(marked))
        if self.on_change:
            self.on_change(self.values)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "space":
            return self.toggle()
        return super().on_key(event)

    def _marker(self, index: int) -> str:
        mark = "[x]" if index in self.marked.get() else "[ ]"
        cursor = ">" if index == self.state.get() else " "
        return f"{cursor} {mark}"


class RadioGroup(Select):
    """A single-selection preset with radio markers."""

    def _marker(self, index: int) -> str:
        mark = "(*)" if index == self.state.get() else "( )"
        cursor = ">" if index == self.state.get() else " "
        return f"{cursor} {mark}"


class CheckboxGroup(MultiSelect):
    """A multiple-selection preset with checkbox markers."""


class ComboBox:
    """An editable filter with a selectable popup list."""

    focusable = True

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        on_change: Callable[[object], None] | None = None,
        max_rows: int = 6,
        theme: Theme | None = None,
    ) -> None:
        self.options = _options(options)
        self.state = state or State(0)
        self.query = State("")
        self.is_open = State(False)
        self.on_change = on_change
        self.max_rows = max_rows
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())
        self.query.subscribe(lambda _value: self.node.mark_dirty())
        self.is_open.subscribe(lambda _value: self.node.mark_dirty())

    def _filtered(self) -> tuple[Option, ...]:
        query = self.query.get().strip().lower()
        if not query:
            return self.options
        return tuple(option for option in self.options if query in option.label.lower())

    def measure(self, constraints: Constraints) -> Measurement:
        width = max((visible_width(option.label) for option in self.options), default=0) + 2
        height = 1
        if self.is_open.get():
            height += min(len(self._filtered()), self.max_rows)
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(height, constraints.max_height or height),
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def on_key(self, event: KeyEvent) -> bool:
        filtered = self._filtered()
        if event.key == "down":
            if not self.is_open.get():
                self.is_open.set(True)
            elif filtered:
                self.state.set((self.state.get() + 1) % len(filtered))
            return True
        if event.key == "up" and self.is_open.get() and filtered:
            self.state.set((self.state.get() - 1) % len(filtered))
            return True
        if event.key == "escape":
            self.is_open.set(False)
            return True
        if event.key == "enter":
            if self.is_open.get() and filtered:
                option = filtered[self.state.get()]
                self.query.set(option.label)
                if self.on_change:
                    self.on_change(option.resolved_value)
                self.is_open.set(False)
            return True
        if event.key == "backspace":
            self.query.set(self.query.get()[:-1])
            self.is_open.set(True)
            return True
        if event.char:
            self.query.set(self.query.get() + event.char)
            self.is_open.set(True)
            self.state.set(0)
            return True
        return False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        style = self.theme.text.base.merge(self.theme.controls.overlay(focused=self.focused))
        canvas.write(
            Pos(x=box.rect.x, y=box.rect.y), f"> {self.query.get()}"[: box.rect.width], style
        )
        if not self.is_open.get():
            return
        filtered = self._filtered()
        for row, option in enumerate(filtered[: self.max_rows]):
            marker = ">" if row == self.state.get() else " "
            row_style = (
                self.theme.content.accent if row == self.state.get() else self.theme.text.base
            )
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + 1 + row),
                f"{marker} {option.label}"[: box.rect.width],
                row_style,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Autocomplete(ComboBox):
    """A combo box preset for suggestion providers."""


class Tabs:
    """A horizontal single-selection strip."""

    focusable = True

    def __init__(
        self,
        items: Sequence[str],
        state: State[int] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self.items = tuple(items)
        self.state = state or State(0)
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        width = sum(visible_width(item) + 3 for item in self.items)
        return Measurement(width=min(width, constraints.max_width), height=1 if self.items else 0)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        target = max(0, min(index, len(self.items) - 1)) if self.items else 0
        changed = self.state.set(target)
        if changed and self.on_change and self.items:
            self.on_change(self.items[target])
        return changed

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "left":
            return self.select(self.state.get() - 1)
        if event.key == "right":
            return self.select(self.state.get() + 1)
        if event.key == "enter":
            return self.select(self.state.get())
        return False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        x = box.rect.x
        for index, item in enumerate(self.items):
            selected = index == self.state.get()
            text = f"[{item}]" if selected else f" {item} "
            style = self.theme.content.accent if selected else self.theme.text.base
            canvas.write(Pos(x=x, y=box.rect.y), text, style)
            x += visible_width(text) + 1

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class NavList(Tabs):
    """A vertical navigation-list preset."""

    def measure(self, constraints: Constraints) -> Measurement:
        width = max((visible_width(item) for item in self.items), default=0) + 2
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(len(self.items), constraints.max_height or len(self.items)),
        )

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "up":
            return self.select(self.state.get() - 1)
        if event.key == "down":
            return self.select(self.state.get() + 1)
        return super().on_key(event)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for index, item in enumerate(self.items[: box.rect.height]):
            selected = index == self.state.get()
            style = self.theme.content.accent if selected else self.theme.text.base
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + index),
                f"{'>' if selected else ' '} {item}"[: box.rect.width],
                style,
            )


class MenuBar(Tabs):
    """A horizontal command-menu preset."""


class ContextMenu(Select):
    """A compact context-menu preset."""
