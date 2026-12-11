"""Explicit field models, validation, and form composition."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Styles,
    Theme,
)
from ..interaction import FocusScope
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget
from ..state import State

__all__ = ["Field", "Form", "FormModel"]


@dataclass(frozen=True, slots=True)
class Field:
    """One named field with an explicit value accessor."""

    name: str
    component: Component
    label: str = ""
    value: Callable[[], object] | None = None
    validate: Callable[[object], str | None] | None = None


class FormModel:
    """Field values, validation errors, and submission."""

    def __init__(self, fields: Sequence[Field]) -> None:
        self.fields = tuple(fields)
        self.index = State(0)
        self.errors: State[dict[str, str]] = State({})

    def value(self, field: Field) -> object:
        if field.value is None:
            raise ValueError(f"field {field.name!r} has no value accessor")
        return field.value()

    def submit(self, on_submit: Callable[[dict[str, object]], None] | None = None) -> bool:
        values: dict[str, object] = {}
        errors: dict[str, str] = {}
        for field in self.fields:
            value = self.value(field)
            values[field.name] = value
            if field.validate is not None:
                error = field.validate(value)
                if error:
                    errors[field.name] = error
        self.errors.set(errors)
        if errors:
            return False
        if on_submit is not None:
            on_submit(values)
        return True


class Form:
    """A vertical field layout with validation and typed submission."""

    focusable = True

    def __init__(
        self,
        fields: Sequence[Field],
        *,
        on_submit: Callable[[dict[str, object]], None] | None = None,
        gap: int = 0,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.model = FormModel(fields)
        self.on_submit = on_submit
        self.gap = max(0, gap)
        self.focused = False
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.model.index.subscribe(lambda _value: self.node.mark_dirty())
        self.model.errors.subscribe(lambda _value: self.node.mark_dirty())

    def _fields(self) -> tuple[Field, ...]:
        return self.model.fields

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        """Enabled focusable children, in visual order."""
        return tuple(
            field.component
            for field in self.model.fields
            if getattr(field.component, "focusable", False)
            and not getattr(field.component, "disabled", False)
        )

    def focus_scope(self) -> FocusScope:
        """Build a scope for a :class:`FocusManager` without owning focus."""
        return FocusScope(self.focus_targets)

    def measure(self, constraints: Constraints) -> Measurement:
        width = 0
        height = 0
        errors = self.model.errors.get()
        for index, field in enumerate(self._fields()):
            if index and self.gap:
                height += self.gap
            if field.label:
                height += 1
            measured = field.component.measure(
                Constraints(max_width=constraints.max_width, max_height=constraints.max_height)
            )
            width = max(width, measured.width)
            height += measured.height
            if field.name in errors:
                height += 1
        return Measurement(
            width=min(width, constraints.max_width),
            height=min(
                height,
                constraints.max_height if constraints.max_height is not None else height,
            ),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        errors = self.model.errors.get()
        boxes: list[LayoutBox] = []
        y = rect.y
        for index, field in enumerate(self._fields()):
            if index and self.gap:
                y += self.gap
            if field.label:
                y += 1
            measured = field.component.measure(
                Constraints(max_width=rect.width, max_height=max(0, rect.bottom - y))
            )
            child_rect = Rect(x=rect.x, y=y, width=rect.width, height=measured.height)
            boxes.append(
                field.component.arrange(
                    child_rect,
                    Constraints(max_width=rect.width, max_height=child_rect.height),
                )
            )
            y += child_rect.height
            if field.name in errors:
                y += 1
        return LayoutBox(self, rect, rect, rect, tuple(boxes), self.node.version)

    def select(self, index: int) -> bool:
        count = len(self._fields())
        target = max(0, min(index, count - 1)) if count else 0
        return self.model.index.set(target)

    def move(self, delta: int) -> bool:
        return self.select(self.model.index.get() + delta)

    def submit(self) -> bool:
        return self.model.submit(self.on_submit)

    def on_key(self, event: KeyEvent) -> bool:
        fields = self._fields()
        if not fields:
            return False
        # Tab belongs to the host FocusManager; never consume or emulate it here.
        if event.key in ("tab", "s-tab"):
            return False
        if event.key == "down":
            return self.move(1)
        if event.key == "up":
            return self.move(-1)
        if event.key == "enter":
            self.submit()
            return True
        component = fields[self.model.index.get()].component
        hook = getattr(component, "on_key", None)
        return bool(hook(event)) if hook else False

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        errors = self.model.errors.get()
        y = box.rect.y
        for index, (field, child) in enumerate(zip(self._fields(), box.children, strict=True)):
            if index and self.gap:
                y += self.gap
            if field.label:
                canvas.write(Pos(x=box.rect.x, y=y), field.label, self.theme.content.accent)
                y += 1
            y += child.rect.height
            if field.name in errors:
                canvas.write(Pos(x=box.rect.x, y=y), errors[field.name], self.theme.status.danger)
                y += 1

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        for field, child in zip(self._fields(), box.children, strict=True):
            if child.rect.contains(pos):
                return field.component.hit_test(child, pos)
        return None
