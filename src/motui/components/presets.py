"""Thin presets over the MotUI 3 component primitives."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol, overload

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    KeyEvent,
    Measurement,
    PasteEvent,
    Pos,
    Rect,
    Style,
    Styles,
    Theme,
    fit_text,
    visible_width,
)
from ..interaction import Command
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = [
    "Autocomplete",
    "CheckboxGroup",
    "ComboBox",
    "ContextMenu",
    "MenuBar",
    "MenuItem",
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

    def __get__(self, instance: Option | None, owner: type[Option]) -> str | _OptionLabelFactory:
        if instance is None:

            def from_label(text: str, description: str = "") -> Option:
                return owner(text, text, description)

            return from_label
        return object.__getattribute__(instance, "_label")


class Option:
    """One selectable label/value pair; ``None`` is a valid value."""

    __slots__ = ("_label", "description", "disabled", "value")
    label = _LabelDescriptor()

    def __init__(
        self, label: str, value: object, description: str = "", *, disabled: bool = False
    ) -> None:
        self._label = label
        self.value = value
        self.description = description
        self.disabled = disabled

    @property
    def resolved_value(self) -> object:
        return self.value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Option):
            return NotImplemented
        return (self.label, self.value, self.description, self.disabled) == (
            other.label,
            other.value,
            other.description,
            other.disabled,
        )

    def __hash__(self) -> int:
        return hash((self.label, self.value, self.description, self.disabled))

    def __repr__(self) -> str:
        return (
            f"Option(label={self.label!r}, value={self.value!r}, "
            f"description={self.description!r}, disabled={self.disabled!r})"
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
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.options = _options(options)
        self.state = state or State(0)
        self.max_rows = max_rows
        self.on_change = on_change
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._rect = Rect(width=1, height=0)
        self._start = 0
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
        return (
            Measurement(
                width=min(width, constraints.max_width),
                height=min(
                    height,
                    (constraints.max_height if constraints.max_height is not None else height),
                ),
            )
            .constrain(constraints)
            .constrain(constraints)
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def _range(self) -> tuple[int, int]:
        height = max(0, self._rect.height)
        if height == 0:
            return 0, 0
        start = max(0, min(self._start, len(self.options) - height))
        return start, min(len(self.options), start + height)

    def select(self, index: int) -> bool:
        if self.disabled:
            return False
        target = max(0, min(index, len(self.options) - 1)) if self.options else 0
        if target < len(self.options) and self.options[target].disabled:
            return False
        changed = self.state.set(target)
        if changed and self.on_change and self.selected is not None:
            self.on_change(self.selected.resolved_value)
        return changed

    def move(self, delta: int) -> bool:
        if delta == 0:
            return False
        current = self.state.get()
        target = current
        step = 1 if delta > 0 else -1
        for _ in range(abs(delta)):
            candidate = target + step
            while 0 <= candidate < len(self.options) and self.options[candidate].disabled:
                candidate += step
            if not 0 <= candidate < len(self.options):
                break
            target = candidate
        return self.select(target) if target != current else False

    def activate(self) -> bool:
        option = self.selected
        if self.disabled or option is None or option.disabled:
            return False
        if self.on_change:
            self.on_change(option.resolved_value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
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

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        start, stop = self._range()
        index = start + pos.y
        if not start <= index < stop or self.options[index].disabled:
            return False
        return self.select(index) or self.activate()

    def on_hover(self, pos: Pos) -> bool:
        start, stop = self._range()
        hovered = start + pos.y if start <= start + pos.y < stop else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def _marker(self, index: int) -> str:
        return self.glyphs.prompt if index == self.state.get() else " "

    def _row_style(self, index: int) -> Style:
        return self.theme.text.base.merge(
            self.theme.rows.band(
                active=index == self.state.get() and self.focused,
                selected=index == self.state.get(),
                hovered=index == self.hovered,
                disabled=self.options[index].disabled or self.disabled,
            )
        )

    def _marker_style(self, index: int, row_style: Style) -> Style:
        return row_style

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self._rect = box.rect
        start, stop = self._range()
        self._start = start
        for row, index in enumerate(range(start, stop)):
            option = self.options[index]
            marker = fit_text(self._marker(index), box.rect.width)
            if not marker:
                continue
            text = option.label
            if option.description:
                text += f"  {option.description}"
            row_style = self._row_style(index)
            y = box.rect.y + row
            canvas.write(Pos(x=box.rect.x, y=y), marker, self._marker_style(index, row_style))
            separator_x = box.rect.x + visible_width(marker)
            if separator_x >= box.rect.right:
                continue
            canvas.write(Pos(x=separator_x, y=y), " ", row_style)
            body_x = separator_x + 1
            if body_x < box.rect.right:
                canvas.write(
                    Pos(x=body_x, y=y),
                    fit_text(text, box.rect.right - body_x),
                    row_style,
                )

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
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        super().__init__(
            options,
            state,
            max_rows=max_rows,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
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
        option = self.selected
        if self.disabled or option is None or option.disabled:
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

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        start, stop = self._range()
        index = start + pos.y
        if not start <= index < stop or self.options[index].disabled:
            return False
        self.state.set(index)
        return self.toggle()

    def activate(self) -> bool:
        if self.disabled or not self.options:
            return False
        if self.on_change:
            self.on_change(self.values)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "space":
            return self.toggle()
        return super().on_key(event)

    def _marker(self, index: int) -> str:
        mark = self.glyphs.check_on if index in self.marked.get() else self.glyphs.check_off
        cursor = self.glyphs.prompt if index == self.state.get() else " "
        return f"{cursor} {mark}"


class RadioGroup(Select):
    """A single-selection preset with radio markers."""

    def _marker(self, index: int) -> str:
        return self.glyphs.radio_on if index == self.state.get() else self.glyphs.radio_off

    def _row_style(self, index: int) -> Style:
        selected = index == self.state.get()
        return self.theme.text.base.merge(
            self.theme.rows.band(
                active=selected and self.focused,
                hovered=index == self.hovered,
                disabled=self.options[index].disabled or self.disabled,
            )
        )

    def _marker_style(self, index: int, row_style: Style) -> Style:
        return row_style.merge(self.theme.content.accent)


class CheckboxGroup(MultiSelect):
    """A multiple-selection preset with checkbox markers."""

    def _marker_style(self, index: int, row_style: Style) -> Style:
        return row_style.merge(self.theme.content.accent)


class ComboBox:
    """An editable filter with a selectable popup list."""

    focusable = True
    activatable = True

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        on_change: Callable[[object], None] | None = None,
        max_rows: int = 6,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.options = _options(options)
        self.state = state or State(0)
        self.query = State("")
        self.is_open = State(False)
        self.on_change = on_change
        self.max_rows = max_rows
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self._rect = Rect(width=1, height=1)
        self.state.subscribe(lambda _value: self.node.mark_dirty())
        self.query.subscribe(lambda _value: self.node.mark_dirty())
        self.is_open.subscribe(lambda _value: self.node.mark_dirty())

    def _filtered(self) -> tuple[Option, ...]:
        query = self.query.get().strip().casefold()
        if not query:
            return self.options
        return tuple(option for option in self.options if query in option.label.casefold())

    def measure(self, constraints: Constraints) -> Measurement:
        width = max((visible_width(option.label) for option in self.options), default=0) + 2
        height = 1
        if self.is_open.get():
            height += min(len(self._filtered()), self.max_rows)
        return (
            Measurement(
                width=min(width, constraints.max_width),
                height=min(
                    height,
                    (constraints.max_height if constraints.max_height is not None else height),
                ),
            )
            .constrain(constraints)
            .constrain(constraints)
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._rect = rect
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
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
                if option.disabled:
                    return True
                self.query.set(option.label)
                if self.on_change:
                    self.on_change(option.resolved_value)
                self.is_open.set(False)
            return True
        if event.key == "backspace":
            self.query.set(self.query.get()[:-1])
            self.is_open.set(True)
            self.state.set(0)
            return True
        if event.char:
            self.query.set(self.query.get() + event.char)
            self.is_open.set(True)
            self.state.set(0)
            return True
        return False

    def on_paste(self, event: PasteEvent) -> bool:
        if self.disabled:
            return False
        self.query.set(self.query.get() + event.text.replace("\r", "").replace("\n", ""))
        self.is_open.set(True)
        self.state.set(0)
        return True

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        if pos.y == 0:
            self.is_open.set(not self.is_open.get())
            return True
        filtered = self._filtered()
        index = pos.y - 1
        if self.is_open.get() and 0 <= index < min(len(filtered), self.max_rows):
            option = filtered[index]
            if option.disabled:
                return False
            self.state.set(index)
            self.query.set(option.label)
            if self.on_change:
                self.on_change(option.resolved_value)
            self.is_open.set(False)
            return True
        return False

    def on_hover(self, pos: Pos) -> bool:
        hovered = pos.y - 1 if pos.y > 0 and self.is_open.get() else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self._rect = box.rect
        style = self.theme.text.base.merge(
            self.theme.controls.overlay(focused=self.focused, disabled=self.disabled)
        )
        canvas.write(
            Pos(x=box.rect.x, y=box.rect.y),
            fit_text(f"{self.glyphs.prompt} {self.query.get()}", box.rect.width),
            style,
        )
        if not self.is_open.get():
            return
        filtered = self._filtered()
        for row, option in enumerate(filtered[: self.max_rows]):
            marker = self.glyphs.prompt if row == self.state.get() else " "
            row_style = self.theme.text.base.merge(
                self.theme.rows.band(selected=row == self.state.get(), hovered=row == self.hovered)
            )
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + 1 + row),
                fit_text(f"{marker} {option.label}", box.rect.width),
                row_style,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


class Autocomplete(ComboBox):
    """A combo box with an optional asynchronous-style suggestion provider."""

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        suggestion_provider: Callable[[str], Sequence[str | Option]] | None = None,
        on_change: Callable[[object], None] | None = None,
        max_rows: int = 6,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        super().__init__(
            options,
            state,
            on_change=on_change,
            max_rows=max_rows,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
        self.suggestion_provider = suggestion_provider
        self.query.subscribe(self._refresh_suggestions)

    def _refresh_suggestions(self, query: str) -> None:
        if self.suggestion_provider is None:
            return
        self.options = _options(self.suggestion_provider(query))
        self.state.set(0)
        self.node.mark_dirty(measure=True)

    def _filtered(self) -> tuple[Option, ...]:
        if self.suggestion_provider is not None:
            return self.options
        return super()._filtered()


class Tabs:
    """A horizontal single-selection strip."""

    focusable = True
    activatable = True

    def __init__(
        self,
        items: Sequence[str],
        state: State[int] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.items = tuple(items)
        self.state = state or State(0)
        self.on_change = on_change
        self.disabled = disabled
        self.focused = False
        self.hovered: int | None = None
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    def measure(self, constraints: Constraints) -> Measurement:
        width = sum(visible_width(item) + 3 for item in self.items)
        return Measurement(
            width=min(width, constraints.max_width),
            height=0 if constraints.max_height == 0 else (1 if self.items else 0),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def select(self, index: int) -> bool:
        if self.disabled:
            return False
        target = max(0, min(index, len(self.items) - 1)) if self.items else 0
        changed = self.state.set(target)
        if changed and self.on_change and self.items:
            self.on_change(self.items[target])
        return changed

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
        if event.key == "left":
            return self.select(self.state.get() - 1)
        if event.key == "right":
            return self.select(self.state.get() + 1)
        if event.key == "enter":
            return self.activate()
        return False

    def _index_at(self, x: int) -> int | None:
        for index, item in enumerate(self.items):
            width = visible_width(item) + 3
            if x < width:
                return index
            x -= width
        return None

    def on_click(self, pos: Pos) -> bool:
        if self.disabled or pos.y != 0:
            return False
        index = self._index_at(pos.x)
        if index is None:
            return False
        return self.select(index) or self.activate()

    def activate(self) -> bool:
        if self.disabled or not self.items:
            return False
        index = self.state.get()
        if 0 <= index < len(self.items) and self.on_change:
            self.on_change(self.items[index])
        return True

    def on_hover(self, pos: Pos) -> bool:
        hovered = self._index_at(pos.x) if pos.y == 0 else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def _item_style(self, index: int, *, selected: bool) -> Style:
        if selected:
            return self.theme.content.accent.merge(
                Style(bold=True, underline=True, reverse=True)
            ).merge(self.theme.controls.overlay(disabled=self.disabled))
        return self.theme.text.muted.merge(
            self.theme.controls.overlay(
                hovered=index == self.hovered,
                disabled=self.disabled,
            )
        )

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        x = box.rect.x
        for index, item in enumerate(self.items):
            selected = index == self.state.get()
            text = f"[{item}]" if selected else f" {item} "
            style = self._item_style(index, selected=selected)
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
            height=min(
                len(self.items),
                (constraints.max_height if constraints.max_height is not None else len(self.items)),
            ),
        ).constrain(constraints)

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "up":
            return self.select(self.state.get() - 1)
        if event.key == "down":
            return self.select(self.state.get() + 1)
        return super().on_key(event)

    def on_click(self, pos: Pos) -> bool:
        if self.disabled or not 0 <= pos.y < len(self.items):
            return False
        self.select(pos.y)
        return self.activate()

    def on_hover(self, pos: Pos) -> bool:
        hovered = pos.y if 0 <= pos.y < len(self.items) else None
        if hovered != self.hovered:
            self.hovered = hovered
            self.node.mark_dirty(paint=True)
        return hovered is not None

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for index, item in enumerate(self.items[: box.rect.height]):
            selected = index == self.state.get()
            style = self._item_style(index, selected=selected)
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + index),
                fit_text(f"{self.glyphs.prompt if selected else ' '} {item}", box.rect.width),
                style,
            )


@dataclass(frozen=True, slots=True)
class MenuItem:
    """One menu command or submenu label."""

    label: str
    command: Callable[[], None] | Command | None = None
    enabled: Callable[[], bool] | None = None

    def invoke(self) -> bool:
        if self.enabled is not None and not self.enabled():
            return False
        if isinstance(self.command, Command):
            if not self.command.enabled():
                return False
            self.command.handler()
        elif self.command is not None:
            self.command()
        else:
            return False
        return True


class MenuBar(Tabs):
    """A horizontal menu strip with a real keyboard/click command popup."""

    def __init__(
        self,
        items: Sequence[str | MenuItem],
        state: State[int] | None = None,
        *,
        menus: Sequence[MenuItem] | None = None,
        on_change: Callable[[str], None] | None = None,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.menus = (
            tuple(menus)
            if menus is not None
            else tuple(item if isinstance(item, MenuItem) else MenuItem(item) for item in items)
        )
        super().__init__(
            [item.label for item in self.menus],
            state,
            on_change=on_change,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
        self.menu_open = State(False)
        self.menu_index = State(0)
        self.menu_open.subscribe(lambda _value: self.node.mark_dirty(measure=True))
        self.menu_index.subscribe(lambda _value: self.node.mark_dirty(paint=True))

    def measure(self, constraints: Constraints) -> Measurement:
        measured = super().measure(constraints)
        height = 1 + (len(self.menus) if self.menu_open.get() else 0)
        return Measurement(
            width=measured.width,
            height=min(
                height, (constraints.max_height if constraints.max_height is not None else height)
            ),
        ).constrain(constraints)

    def _invoke(self, index: int) -> bool:
        if self.disabled or not 0 <= index < len(self.menus):
            return False
        self.menu_index.set(index)
        return self.menus[index].invoke()

    def on_key(self, event: KeyEvent) -> bool:
        if self.disabled:
            return False
        if event.key == "down":
            self.menu_open.set(True)
            self.menu_index.set(self.state.get())
            return True
        if event.key == "escape":
            self.menu_open.set(False)
            return True
        if self.menu_open.get():
            if event.key == "up":
                return self.menu_open.set(False)
            if event.key == "right":
                self.menu_index.set((self.menu_index.get() + 1) % max(1, len(self.menus)))
                self.state.set(self.menu_index.get())
                return True
            if event.key == "enter":
                self._invoke(self.menu_index.get())
                self.menu_open.set(False)
                return True
        return super().on_key(event)

    def on_click(self, pos: Pos) -> bool:
        if self.disabled:
            return False
        if pos.y == 0:
            index = self._index_at(pos.x)
            if index is None:
                return False
            self.select(index)
            self.menu_index.set(index)
            self.menu_open.set(True)
            return True
        index = pos.y - 1
        if self.menu_open.get() and 0 <= index < len(self.menus):
            self._invoke(index)
            self.menu_open.set(False)
            return True
        return False

    def on_hover(self, pos: Pos) -> bool:
        if self.menu_open.get() and pos.y > 0:
            index = pos.y - 1
            if 0 <= index < len(self.menus) and index != self.menu_index.get():
                self.menu_index.set(index)
                return True
        return super().on_hover(pos)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        super().paint(box, canvas)
        if not self.menu_open.get():
            return
        for index, item in enumerate(self.menus):
            style = self.theme.text.base.merge(
                self.theme.rows.band(selected=index == self.menu_index.get())
            )
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + 1 + index),
                fit_text(f" {item.label}", box.rect.width),
                style,
            )


class ContextMenu(Select):
    """A popup option menu with command callbacks and mouse/keyboard input."""

    def __init__(
        self,
        options: Sequence[str | Option],
        state: State[int] | None = None,
        *,
        actions: Sequence[MenuItem] | Mapping[str, MenuItem] | None = None,
        on_activate: Callable[[object], None] | None = None,
        max_rows: int | None = 8,
        disabled: bool = False,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        super().__init__(
            options,
            state,
            max_rows=max_rows,
            disabled=disabled,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
        resolved = _options(options)
        if actions is None:
            self.actions = tuple(MenuItem(option.label) for option in resolved)
        elif isinstance(actions, Mapping):
            self.actions = tuple(
                actions.get(option.label, MenuItem(option.label)) for option in resolved
            )
        else:
            self.actions = tuple(actions)
        self.on_activate = on_activate

    def activate(self) -> bool:
        option = self.selected
        if option is None or option.disabled or self.disabled:
            return False
        index = self.state.get()
        action = self.actions[index] if index < len(self.actions) else None
        if action is not None and action.command is not None and not action.invoke():
            return False
        if self.on_activate:
            self.on_activate(option.resolved_value)
        return True
