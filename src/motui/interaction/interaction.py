"""Commands, key contexts, focus scopes, overlays, and event routing."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol

from ..core import Event, KeyEvent, MouseEvent, Pos
from ..scene import Component, Hit, PaintTarget, Scene

__all__ = [
    "Command",
    "CommandRegistry",
    "DragController",
    "EventRouter",
    "FocusManager",
    "FocusScope",
    "KeyContext",
    "KeyContextStack",
    "Overlay",
    "OverlayStack",
    "Pointer",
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


class FocusScope:
    """An ordered focus ring that can be nested."""

    def __init__(self, targets: Iterable[Component] = ()) -> None:
        self.targets = tuple(targets)
        self.index = -1

    @property
    def focused(self) -> Component | None:
        return self.targets[self.index] if 0 <= self.index < len(self.targets) else None

    def focus(self, target: Component) -> bool:
        for index, known in enumerate(self.targets):
            if known is target:
                self.index = index
                return True
        return False

    def next(self, delta: int = 1) -> bool:
        if not self.targets:
            return False
        if self.index < 0:
            self.index = 0 if delta > 0 else len(self.targets) - 1
        else:
            self.index = (self.index + delta) % len(self.targets)
        return True


class FocusManager:
    """A stack of focus scopes with restore-on-pop behavior."""

    def __init__(self) -> None:
        self._scopes: list[FocusScope] = []

    @property
    def focused(self) -> Component | None:
        return self._scopes[-1].focused if self._scopes else None

    def push(self, scope: FocusScope) -> None:
        if scope.focused is None and scope.targets:
            scope.next(1)
        self._scopes.append(scope)

    def pop(self) -> FocusScope:
        if not self._scopes:
            raise IndexError("no focus scope to pop")
        return self._scopes.pop()

    def focus(self, target: Component) -> bool:
        """Focus ``target`` in the newest scope that contains it."""
        return any(scope.focus(target) for scope in reversed(self._scopes))

    def cycle(self, delta: int = 1) -> bool:
        return bool(self._scopes and self._scopes[-1].next(delta))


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
    """The last pointer position and its hit."""

    pos: Pos | None = None
    hit: Hit | None = None

    def move(self, pos: Pos, hit: Hit | None) -> None:
        self.pos = pos
        self.hit = hit


class DragController:
    """Normalized drag state for one active target."""

    def __init__(self) -> None:
        self.target: Component | None = None
        self.pos = Pos()

    def start(self, target: Component, pos: Pos) -> None:
        self.target = target
        self.pos = pos

    def move(self, pos: Pos) -> bool:
        if self.target is None:
            return False
        self.pos = pos
        hook = getattr(self.target, "on_drag", None)
        return bool(hook(pos, "motion")) if hook else False

    def end(self) -> bool:
        if self.target is None:
            return False
        hook = getattr(self.target, "on_drag", None)
        consumed = bool(hook(self.pos, "release")) if hook else False
        self.target = None
        return consumed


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

    def dispatch(self, event: Event, *, commands: CommandRegistry | None = None) -> bool:
        if self.overlays.dispatch(event):
            return True
        if isinstance(event, KeyEvent):
            if self.keys.dispatch(event, commands):
                return True
            target = self.focus.focused
            if target is not None:
                hook = getattr(target, "on_key", None)
                if hook and hook(event):
                    return True
                action = getattr(target, "on_action", None)
                if event.key in ("enter", "space") and action and action("activate"):
                    return True
            return False
        if isinstance(event, MouseEvent):
            if self.drag.target is not None and event.kind in ("motion", "release"):
                if event.kind == "motion":
                    return self.drag.move(Pos(x=event.x, y=event.y))
                return self.drag.end()
            hit = self.pointer.hit
            if hit is None:
                return False
            target = hit.node
            local = Pos(x=event.x - hit.box.rect.x, y=event.y - hit.box.rect.y)
            if event.kind == "press":
                if getattr(target, "focusable", False):
                    self.focus.focus(target)
                hook = getattr(target, "on_click", None)
                return bool(hook(local)) if hook else False
            if event.kind == "motion":
                hook = getattr(target, "on_hover", None)
                return bool(hook(local)) if hook else False
            return False
        return False
