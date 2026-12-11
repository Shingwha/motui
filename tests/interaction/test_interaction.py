"""Interaction context, focus, overlay, and router contracts."""

from __future__ import annotations

from motui.core import KeyEvent
from motui.interaction import (
    Command,
    CommandRegistry,
    DragController,
    EventRouter,
    FocusManager,
    FocusScope,
    KeyContext,
    KeyContextStack,
    OverlayStack,
    Pointer,
)


def test_key_context_stack_falls_through_topmost_first() -> None:
    lower = KeyContext()
    upper = KeyContext()
    lower.bind("q", lambda: None)
    upper.bind("q", lambda: None)
    stack = KeyContextStack()
    stack.push(lower)
    stack.push(upper)
    assert stack.dispatch(KeyEvent("q")) is True
    assert stack.dispatch(KeyEvent("x")) is False


def test_command_registry_binds_ids_to_context() -> None:
    calls: list[str] = []
    registry = CommandRegistry()
    registry.add(Command("save", "Save", lambda: calls.append("saved"), keybindings=("c-s",)))
    context = KeyContext()
    registry.bind(context)
    assert context.invoke(KeyEvent("c-s"), registry) is True
    assert calls == ["saved"]


def test_focus_scopes_cycle_and_restore() -> None:
    first, second = object(), object()
    manager = FocusManager()
    manager.push(FocusScope([first, second]))
    assert manager.focused is first
    assert manager.cycle() is True
    assert manager.focused is second
    assert manager.focus(first) is True
    assert manager.focused is first
    manager.push(FocusScope([second]))
    assert manager.focused is second
    manager.pop()
    assert manager.focused is first


def test_overlay_stack_consumes_topmost_open_overlay() -> None:
    class Overlay:
        def __init__(self, name: str, consumed: bool) -> None:
            self.name = name
            self.is_open = True
            self.consumed = consumed

        def open(self) -> None:
            self.is_open = True

        def close(self) -> None:
            self.is_open = False

        def handle_event(self, event) -> bool:
            return self.consumed

    stack = OverlayStack()
    stack.add(Overlay("lower", False))
    stack.add(Overlay("upper", True))
    assert stack.dispatch(KeyEvent("x")) is True


def test_event_router_uses_key_context_before_focus() -> None:
    calls: list[str] = []
    context = KeyContext()
    context.bind("x", lambda: calls.append("context"))
    router = EventRouter(
        overlays=OverlayStack(),
        keys=KeyContextStack(),
        focus=FocusManager(),
        pointer=Pointer(),
        drag=DragController(),
    )
    router.keys.push(context)
    assert router.dispatch(KeyEvent("x")) is True
    assert calls == ["context"]
