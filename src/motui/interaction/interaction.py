"""Commands, capabilities, focus scopes, overlays, and event routing."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol, cast, runtime_checkable

from ..core import Event, KeyEvent, MouseEvent, PasteEvent, Pos
from ..scene import Component, Hit, PaintTarget, Scene

__all__ = [
    "Activatable",
    "Command",
    "CommandRegistry",
    "DragController",
    "Editable",
    "EventRouter",
    "FocusManager",
    "FocusScope",
    "Focusable",
    "KeyContext",
    "KeyContextStack",
    "Overlay",
    "OverlayStack",
    "Pointer",
    "Scrollable",
    "Selectable",
    "iter_focus_targets",
]


@dataclass(frozen=True, slots=True)
class Command:
    """One named action with optional keybindings."""

    id: str
    title: str
    handler: Callable[[], None]
    group: str = ""
    keybindings: tuple[str, ...] = ()
    enabled: Callable[[], bool] = lambda: True


class CommandRegistry:
    """A command collection that can bind itself to a key context."""

    def __init__(self) -> None:
        self._commands: dict[str, Command] = {}

    def add(self, command: Command) -> Command:
        if command.id in self._commands:
            raise ValueError(f"duplicate command id: {command.id!r}")
        self._commands[command.id] = command
        return command

    def get(self, command_id: str) -> Command:
        try:
            return self._commands[command_id]
        except KeyError:
            raise KeyError(f"no command named {command_id!r}") from None

    def bind(self, context: KeyContext) -> None:
        for command in self._commands.values():
            for chord in command.keybindings:
                context.bind(chord, command.id)

    def __iter__(self) -> Iterator[Command]:
        return iter(self._commands.values())


class KeyContext:
    """A mapping from key chords to command ids or callbacks."""

    def __init__(self) -> None:
        self._bindings: dict[str, str | Callable[[], None]] = {}

    def bind(self, chord: str, command: str | Callable[[], None]) -> None:
        self._bindings[chord] = command

    def resolve(self, event: KeyEvent) -> str | Callable[[], None] | None:
        return self._bindings.get(event.key)

    def invoke(self, event: KeyEvent, registry: CommandRegistry | None = None) -> bool:
        binding = self.resolve(event)
        if binding is None:
            return False
        if callable(binding):
            binding()
            return True
        if registry is None:
            return False
        command = registry.get(binding)
        if command.enabled():
            command.handler()
        return True


class KeyContextStack:
    """Topmost-first key contexts with fallthrough."""

    def __init__(self) -> None:
        self._contexts: list[KeyContext] = []

    def push(self, context: KeyContext) -> None:
        self._contexts.append(context)

    def pop(self) -> KeyContext:
        if not self._contexts:
            raise IndexError("no key context to pop")
        return self._contexts.pop()

    def dispatch(self, event: KeyEvent, registry: CommandRegistry | None = None) -> bool:
        return any(context.invoke(event, registry) for context in reversed(self._contexts))


@runtime_checkable
class Focusable(Protocol):
    """A component that can own keyboard focus."""

    focusable: bool
    focused: bool


@runtime_checkable
class Activatable(Protocol):
    """A component with an explicit activation operation."""

    activatable: bool

    def activate(self) -> bool: ...


@runtime_checkable
class Editable(Protocol):
    """A component that accepts editor keys and bracketed paste."""

    read_only: bool

    def on_key(self, event: KeyEvent) -> bool: ...

    def on_paste(self, event: PasteEvent) -> bool: ...


@runtime_checkable
class Scrollable(Protocol):
    """A component with explicit horizontal and vertical wheel movement."""

    def scroll_by(self, delta: int) -> bool: ...

    def scroll_x_by(self, delta: int) -> bool: ...


@runtime_checkable
class Selectable(Protocol):
    """An index-selection control with relative movement."""

    def select(self, index: int) -> bool: ...

    def move(self, delta: int) -> bool: ...


def _focusable(target: object) -> bool:
    return bool(getattr(target, "focusable", False)) and not bool(
        getattr(target, "disabled", False)
    )


def _set_focused(target: object | None, focused: bool) -> None:
    if target is None or not hasattr(target, "focused"):
        return
    focus_target = cast(Focusable, target)
    if focus_target.focused is focused:
        return
    focus_target.focused = focused
    node = getattr(target, "node", None)
    mark_dirty = getattr(node, "mark_dirty", None)
    if not callable(mark_dirty):
        mark_dirty = getattr(target, "mark_dirty", None)
    if callable(mark_dirty):
        mark_dirty()


class FocusScope:
    """An ordered, capability-filtered focus ring that can be nested."""

    def __init__(self, targets: Iterable[Component] = ()) -> None:
        self.targets = tuple(targets)
        self.index = -1

    @property
    def focused(self) -> Component | None:
        if not self.targets:
            self.index = -1
            return None
        if 0 <= self.index < len(self.targets) and _focusable(self.targets[self.index]):
            selected = self.targets[self.index]
        else:
            selected = None
            start = max(0, self.index)
            for offset in range(len(self.targets)):
                candidate = (start + offset) % len(self.targets)
                if _focusable(self.targets[candidate]):
                    self.index = candidate
                    selected = self.targets[candidate]
                    break
            if selected is None:
                self.index = -1
        for target in self.targets:
            _set_focused(target, target is selected)
        return selected

    def focus(self, target: Component) -> bool:
        if not _focusable(target):
            return False
        for index, known in enumerate(self.targets):
            if known is target:
                self.index = index
                _ = self.focused
                return True
        return False

    def next(self, delta: int = 1) -> bool:
        if not self.targets or delta == 0:
            return False
        current = self.focused
        start = -1 if current is None else self.index
        step = 1 if delta > 0 else -1
        for _offset in range(len(self.targets)):
            start = (start + step) % len(self.targets)
            if _focusable(self.targets[start]):
                self.index = start
                _ = self.focused
                return True
        return False


class FocusManager:
    """A stack of focus scopes with synchronization and restore-on-pop."""

    def __init__(self) -> None:
        self._scopes: list[FocusScope] = []

    @property
    def scopes(self) -> tuple[FocusScope, ...]:
        return tuple(self._scopes)

    @property
    def focused(self) -> Component | None:
        return self._scopes[-1].focused if self._scopes else None

    def push(self, scope: FocusScope) -> None:
        _set_focused(self.focused, False)
        self._scopes.append(scope)
        _ = self.focused

    def pop(self) -> FocusScope:
        if not self._scopes:
            raise IndexError("no focus scope to pop")
        scope = self._scopes[-1]
        _set_focused(scope.focused, False)
        self._scopes.pop()
        _ = self.focused
        return scope

    def remove(self, scope: FocusScope) -> bool:
        """Remove one scope by identity, even below a modal scope."""
        for index, candidate in enumerate(self._scopes):
            if candidate is scope:
                _set_focused(candidate.focused, False)
                del self._scopes[index]
                _ = self.focused
                return True
        return False

    def focus(self, target: Component) -> bool:
        """Focus ``target`` in the active (top) scope, preserving modal traps."""
        if not self._scopes:
            return False
        return self._scopes[-1].focus(target)

    def cycle(self, delta: int = 1) -> bool:
        return bool(self._scopes and self._scopes[-1].next(delta))


def iter_focus_targets(root: Component) -> Iterator[Component]:
    """Yield focus candidates from containers and explicit ``focus_targets``.

    ``Form.focus_targets`` takes precedence over physical children.  Ordinary
    containers are walked through ``children`` (with ``child``/``body`` accepted
    for single-child wrappers), in stable pre-order without duplicates.
    """
    seen: set[int] = set()

    def walk(component: Component) -> Iterator[Component]:
        identity = id(component)
        if identity in seen:
            return
        seen.add(identity)
        explicit = getattr(component, "focus_targets", None)
        if explicit is not None:
            raw_targets = explicit() if callable(explicit) else explicit
            for target in cast(Iterable[Component], raw_targets):
                yield from walk(target)
            return
        if getattr(component, "focusable", False):
            yield component
        raw_children = getattr(component, "children", ())
        children = raw_children() if callable(raw_children) else raw_children
        child_list = list(cast(Iterable[Component], children))
        if not child_list:
            for name in ("child", "body"):
                child = cast(Component | None, getattr(component, name, None))
                if child is not None:
                    child_list.append(child)
                    break
        for child in child_list:
            yield from walk(child)

    yield from walk(root)


class Overlay(Protocol):
    """A modal-layer object with typed event handling."""

    @property
    def is_open(self) -> bool: ...

    def open(self) -> None: ...

    def close(self) -> None: ...

    def handle_event(self, event: Event) -> bool: ...

    def paint(self, canvas: PaintTarget, scene: Scene) -> None: ...


class OverlayStack:
    """Topmost-first overlay dispatch."""

    def __init__(self) -> None:
        self._overlays: list[Overlay] = []

    def add(self, overlay: Overlay) -> None:
        self._overlays.append(overlay)

    def remove(self, overlay: Overlay) -> bool:
        try:
            self._overlays.remove(overlay)
        except ValueError:
            return False
        return True

    def opened(self) -> tuple[Overlay, ...]:
        """Return open overlays in bottom-to-top paint order."""
        return tuple(overlay for overlay in self._overlays if overlay.is_open)

    def dispatch(self, event: Event) -> bool:
        for overlay in reversed(self._overlays):
            if overlay.is_open and overlay.handle_event(event):
                return True
        return False


@dataclass
class Pointer:
    """The last pointer position, hit, hover target, and active press state."""

    pos: Pos | None = None
    hit: Hit | None = None
    previous_hit: Hit | None = None
    hovered: Component | None = None
    pressed: Component | None = None
    press_pos: Pos | None = None
    press_hit: Hit | None = None
    press_button: str = "none"
    moved: bool = False

    def move(self, pos: Pos, hit: Hit | None) -> None:
        self.previous_hit = self.hit
        self.pos = pos
        self.hit = hit
        self.hovered = hit.node if hit is not None else None
        if self.pressed is not None and self.press_pos is not None and pos != self.press_pos:
            self.moved = True

    def press(self, pos: Pos, hit: Hit | None, button: str = "left") -> None:
        self.pos = pos
        self.hit = hit
        self.hovered = hit.node if hit is not None else None
        self.pressed = hit.node if hit is not None else None
        self.press_pos = pos
        self.press_hit = hit
        self.press_button = button
        self.moved = False

    def release(self, pos: Pos, hit: Hit | None, button: str = "none") -> None:
        self.pos = pos
        self.hit = hit
        self.hovered = hit.node if hit is not None else None
        self.pressed = None
        self.press_pos = None
        self.press_hit = None
        self.press_button = button


class DragController:
    """Normalized drag state for one active target."""

    def __init__(self) -> None:
        self.target: Component | None = None
        self.pos: Pos = Pos()
        self.hit: Hit | None = None
        self.moved = False

    def start(self, target: Component, pos: Pos, *, hit: Hit | None = None) -> None:
        self.target = target
        self.pos = pos
        self.hit = hit
        self.moved = False

    def move(self, pos: Pos) -> bool:
        if self.target is None:
            return False
        if pos != self.pos:
            self.moved = True
        self.pos = pos
        local = _local(self.hit, pos) if self.hit is not None else pos
        hook = getattr(self.target, "on_drag", None)
        return bool(hook(local, "motion")) if hook else False

    def end(self, pos: Pos | None = None) -> bool:
        if self.target is None:
            return False
        if pos is not None:
            if pos != self.pos:
                self.moved = True
            self.pos = pos
        local = _local(self.hit, self.pos) if self.hit is not None else self.pos
        hook = getattr(self.target, "on_drag", None)
        consumed = bool(hook(local, "release")) if hook else False
        self.target = None
        self.hit = None
        return consumed


def _local(hit: Hit | None, pos: Pos) -> Pos:
    if hit is None:
        return pos
    return Pos(x=pos.x - hit.box.rect.x, y=pos.y - hit.box.rect.y)


def _same_target(left: Hit | None, right: Hit | None) -> bool:
    return left is not None and right is not None and left.node is right.node


class EventRouter:
    """First-claim-wins router over narrow interaction services."""

    def __init__(
        self,
        *,
        overlays: OverlayStack,
        keys: KeyContextStack,
        focus: FocusManager,
        pointer: Pointer,
        drag: DragController,
    ) -> None:
        self.overlays = overlays
        self.keys = keys
        self.focus = focus
        self.pointer = pointer
        self.drag = drag
        self._hover_hit: Hit | None = None

    def dispatch(self, event: Event, *, commands: CommandRegistry | None = None) -> bool:
        if isinstance(event, KeyEvent) and event.kind == "release":
            return False
        if self.overlays.dispatch(event):
            return True
        if isinstance(event, KeyEvent):
            if self.keys.dispatch(event, commands):
                return True
            if event.key in ("tab", "s-tab") or (event.key == "tab" and "shift" in event.modifiers):
                delta = -1 if "shift" in event.modifiers or event.key == "s-tab" else 1
                return self.focus.cycle(delta)
            target = self.focus.focused
            if target is not None:
                hook = getattr(target, "on_key", None)
                if hook and hook(event):
                    return True
                if event.key in ("enter", "space"):
                    activate = getattr(target, "activate", None)
                    if callable(activate) and activate():
                        return True
                    action = getattr(target, "on_action", None)
                    if action and action("activate"):
                        return True
            return False
        if isinstance(event, PasteEvent):
            target = self.focus.focused
            hook = getattr(target, "on_paste", None)
            return bool(hook(event)) if hook else False
        if isinstance(event, MouseEvent):
            return self._mouse(event)
        return False

    def _hover(self, event: MouseEvent, hit: Hit | None) -> bool:
        previous = self._hover_hit
        consumed = False
        if not _same_target(previous, hit):
            if previous is not None:
                hook = getattr(previous.node, "on_hover_leave", None) or getattr(
                    previous.node, "on_leave", None
                )
                if hook:
                    consumed = bool(hook(_local(previous, Pos(x=event.x, y=event.y))))
            if hit is not None:
                hook = getattr(hit.node, "on_hover_enter", None) or getattr(
                    hit.node, "on_hover", None
                )
                if hook:
                    consumed = bool(hook(_local(hit, Pos(x=event.x, y=event.y)))) or consumed
        elif hit is not None and event.kind == "motion" and self.drag.target is None:
            hook = getattr(hit.node, "on_hover", None)
            if hook:
                consumed = bool(hook(_local(hit, Pos(x=event.x, y=event.y))))
        self._hover_hit = hit
        self.pointer.hovered = hit.node if hit is not None else None
        return consumed

    def _wheel(self, event: MouseEvent, hit: Hit | None) -> bool:
        if hit is None:
            return False
        ancestors = getattr(hit, "ancestors", ())
        for candidate in (hit.node, *reversed(ancestors)):
            hook = getattr(candidate, "on_wheel", None)
            if callable(hook) and hook(event):
                return True
            if event.button in ("wheel_up", "wheel_down"):
                scroll = getattr(candidate, "scroll_by", None)
                delta = -1 if event.button == "wheel_up" else 1
            else:
                scroll = getattr(candidate, "scroll_x_by", None)
                delta = -1 if event.button == "wheel_left" else 1
            if callable(scroll) and scroll(delta):
                return True
        return False

    def _mouse(self, event: MouseEvent) -> bool:
        pos = Pos(x=event.x, y=event.y)
        hit = self.pointer.hit
        if event.kind == "wheel":
            return self._wheel(event, hit)
        if event.kind == "motion" and self.drag.target is not None:
            self._hover(event, hit)
            return self.drag.move(pos)
        consumed = self._hover(event, hit)
        if event.kind == "press":
            if hit is None:
                self.pointer.press(pos, None, event.button)
                return consumed
            target = hit.node
            local = _local(hit, pos)
            self.pointer.press(pos, hit, event.button)
            focused = False
            if _focusable(target):
                focused = self.focus.focus(target)
            hook = getattr(target, "on_press", None)
            if hook:
                consumed = bool(hook(local)) or consumed
            drag_hook = getattr(target, "on_drag", None)
            if callable(drag_hook) and drag_hook(local, "press"):
                self.drag.start(target, pos, hit=hit)
                consumed = True
            return consumed or focused
        if event.kind == "release":
            press_pos = self.pointer.press_pos
            press_hit = self.pointer.press_hit
            press_button = self.pointer.press_button
            drag_target = self.drag.target
            dragged = self.drag.moved
            if drag_target is not None:
                consumed = self.drag.end(pos) or consumed
            elif press_hit is not None:
                hook = getattr(press_hit.node, "on_release", None)
                if hook:
                    consumed = bool(hook(_local(press_hit, pos))) or consumed
            static_click = (
                press_button == "left"
                and event.button in ("none", press_button)
                and press_pos == pos
                and not dragged
                and not self.pointer.moved
                and _same_target(press_hit, hit)
            )
            self.pointer.release(pos, hit, event.button)
            if static_click and hit is not None:
                hook = getattr(hit.node, "on_click", None)
                if hook:
                    consumed = bool(hook(_local(hit, pos))) or consumed
            return consumed
        return consumed
