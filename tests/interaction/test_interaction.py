"""Interaction context, focus, overlay, and router contracts."""

from __future__ import annotations

from motui.core import KeyEvent, MouseEvent, PasteEvent, Pos, Rect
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
from motui.interaction.interaction import (
    Activatable,
    Editable,
    Focusable,
    Scrollable,
    Selectable,
    iter_focus_targets,
)
from motui.scene import Hit, LayoutBox


class FocusTarget:
    def __init__(self, name: str, *, focusable: bool = True, disabled: bool = False) -> None:
        self.name = name
        self.focusable = focusable
        self.disabled = disabled
        self.focused = False


def _hit(target, *, x: int = 0, y: int = 0, ancestors=()):
    rect = Rect(x=x, y=y, width=12, height=3)
    box = LayoutBox(target, rect, rect, rect)
    return Hit(target, box, Pos(x=x + 1, y=y + 1), tuple(ancestors))


def _router(focus: FocusManager | None = None):
    return EventRouter(
        overlays=OverlayStack(),
        keys=KeyContextStack(),
        focus=focus or FocusManager(),
        pointer=Pointer(),
        drag=DragController(),
    )


def _mouse(router: EventRouter, event: MouseEvent, hit: Hit | None) -> bool:
    router.pointer.move(Pos(x=event.x, y=event.y), hit)
    return router.dispatch(event)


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
    first, second = FocusTarget("first"), FocusTarget("second")
    manager = FocusManager()
    manager.push(FocusScope([first, second]))
    assert manager.focused is first
    assert first.focused is True
    assert manager.cycle() is True
    assert manager.focused is second
    assert first.focused is False
    assert manager.focus(first) is True
    assert manager.focused is first
    manager.push(FocusScope([second]))
    assert manager.focused is second
    assert first.focused is False
    manager.pop()
    assert manager.focused is first
    assert second.focused is False


def test_focus_scopes_skip_non_focusable_and_disabled_targets() -> None:
    plain = FocusTarget("plain", focusable=False)
    disabled = FocusTarget("disabled", disabled=True)
    enabled = FocusTarget("enabled")
    manager = FocusManager()
    manager.push(FocusScope([plain, disabled, enabled]))
    assert manager.focused is enabled
    assert plain.focused is False
    assert disabled.focused is False
    assert manager.focus(disabled) is False
    assert manager.cycle(-1) is True
    assert manager.focused is enabled


def test_iter_focus_targets_uses_children_and_form_targets() -> None:
    from motui.components import Field, Form

    first, second = FocusTarget("first"), FocusTarget("second")

    class Container:
        children = (first, second)

    assert tuple(iter_focus_targets(Container())) == (first, second)
    form = Form([Field("first", first), Field("second", second)])
    assert tuple(iter_focus_targets(form)) == (first, second)


def test_capability_protocols_are_runtime_checkable() -> None:
    from motui.components import Button, Input

    button = Button("Go", on_activate=lambda: None)
    field = Input()
    assert isinstance(button, Focusable)
    assert isinstance(button, Activatable)
    assert isinstance(field, Editable)
    assert not isinstance(field, Scrollable)
    assert not isinstance(field, Selectable)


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


def test_event_router_tab_and_shift_tab_cycle_focus() -> None:
    first, second = FocusTarget("first"), FocusTarget("second")
    manager = FocusManager()
    manager.push(FocusScope([first, second]))
    router = _router(manager)
    assert router.dispatch(KeyEvent("tab")) is True
    assert manager.focused is second
    assert router.dispatch(KeyEvent("s-tab")) is True
    assert manager.focused is first
    assert router.dispatch(KeyEvent("tab", kind="release")) is False
    assert manager.focused is first


def test_event_router_paste_goes_through_overlay_then_focused_editor() -> None:
    from motui.components import Input

    field = Input()
    manager = FocusManager()
    manager.push(FocusScope([field]))
    router = _router(manager)

    class ConsumingOverlay:
        is_open = True
        calls = 0

        def open(self) -> None:
            self.is_open = True

        def close(self) -> None:
            self.is_open = False

        def handle_event(self, event) -> bool:
            self.calls += 1
            return True

        def paint(self, canvas, scene) -> None:
            pass

    overlay = ConsumingOverlay()
    router.overlays.add(overlay)
    assert router.dispatch(PasteEvent("blocked")) is True
    assert field.text.get() == ""
    router.overlays.remove(overlay)
    assert router.dispatch(PasteEvent("accepted")) is True
    assert field.text.get() == "accepted"
    assert overlay.calls == 1


def test_mouse_click_requires_a_stationary_press_and_release() -> None:
    from motui.components import Button

    calls: list[str] = []
    button = Button("Go", on_activate=lambda: calls.append("go"))
    router = _router()
    hit = _hit(button, x=5, y=2)
    press = MouseEvent(button="left", x=6, y=3, kind="press")
    assert _mouse(router, press, hit) is True
    assert calls == []
    assert router.pointer.pressed is button
    assert button.pressed is True
    assert _mouse(router, MouseEvent(button="left", x=6, y=3, kind="release"), hit) is True
    assert calls == ["go"]
    assert router.pointer.pressed is None
    assert button.pressed is False

    assert _mouse(router, press, hit) is True
    assert _mouse(router, MouseEvent(button="left", x=7, y=3, kind="release"), hit) is True
    assert calls == ["go"]

    assert _mouse(router, press, hit) is True
    _mouse(router, MouseEvent(button="left", x=8, y=3, kind="motion"), hit)
    _mouse(router, MouseEvent(button="left", x=6, y=3, kind="motion"), hit)
    assert _mouse(router, MouseEvent(button="left", x=6, y=3, kind="release"), hit) is True
    assert calls == ["go"]


def test_mouse_hover_enter_motion_and_leave_update_pointer() -> None:
    from motui.components import Button

    button = Button("Go", on_activate=lambda: None)
    router = _router()
    hit = _hit(button, x=5, y=2)
    assert _mouse(router, MouseEvent(x=6, y=3, kind="motion"), hit) is True
    assert button.hovered is True
    assert router.pointer.hovered is button
    assert _mouse(router, MouseEvent(x=7, y=3, kind="motion"), hit) is False
    assert button.hovered is True
    assert _mouse(router, MouseEvent(x=20, y=3, kind="motion"), None) is True
    assert button.hovered is False
    assert router.pointer.hovered is None


def test_wheel_walks_hit_ancestors_from_nearest_to_root() -> None:
    calls: list[str] = []

    class WheelTarget:
        def __init__(self, name: str) -> None:
            self.name = name

        def on_wheel(self, event: MouseEvent) -> bool:
            calls.append(self.name)
            return True

    root = WheelTarget("root")
    parent = WheelTarget("parent")
    node = FocusTarget("node")
    router = _router()
    hit = _hit(node, ancestors=(root, parent))
    event = MouseEvent(button="wheel_down", x=1, y=1, kind="wheel")
    assert _mouse(router, event, hit) is True
    assert calls == ["parent"]


def test_wheel_falls_through_when_nearest_target_is_at_boundary() -> None:
    calls: list[str] = []

    class Boundary:
        def on_wheel(self, event: MouseEvent) -> bool:
            calls.append("inner")
            return False

    class Outer:
        def on_wheel(self, event: MouseEvent) -> bool:
            calls.append("outer")
            return True

    inner = Boundary()
    outer = Outer()
    router = _router()
    hit = _hit(FocusTarget("content"), ancestors=(outer, inner))
    assert _mouse(router, MouseEvent(button="wheel_down", kind="wheel"), hit) is True
    assert calls == ["inner", "outer"]


def test_drag_uses_local_positions_and_does_not_emit_click() -> None:
    calls: list[tuple[str, int, int]] = []

    class DragTarget(FocusTarget):
        def on_drag(self, pos: Pos, phase: str) -> bool:
            calls.append((phase, pos.x, pos.y))
            return True

        def on_click(self, pos: Pos) -> bool:
            calls.append(("click", pos.x, pos.y))
            return True

    target = DragTarget("drag")
    router = _router()
    hit = _hit(target, x=10, y=5)
    assert _mouse(router, MouseEvent(button="left", x=11, y=6, kind="press"), hit) is True
    assert router.drag.target is target
    assert _mouse(router, MouseEvent(button="left", x=13, y=8, kind="motion"), hit) is True
    assert _mouse(router, MouseEvent(button="left", x=14, y=9, kind="release"), hit) is True
    assert calls == [("press", 1, 1), ("motion", 3, 3), ("release", 4, 4)]
    assert router.drag.target is None


def test_wheel_can_target_hit_node_and_scrollable_fallback() -> None:
    calls: list[tuple[str, int]] = []

    class ScrollTarget:
        def scroll_by(self, delta: int) -> bool:
            calls.append(("y", delta))
            return True

        def scroll_x_by(self, delta: int) -> bool:
            calls.append(("x", delta))
            return True

    class WheelNode(ScrollTarget):
        def on_wheel(self, event: MouseEvent) -> bool:
            calls.append(("node", 0))
            return True

    router = _router()
    node = WheelNode()
    assert _mouse(router, MouseEvent(button="wheel_up", kind="wheel"), _hit(node)) is True
    assert calls == [("node", 0)]

    calls.clear()
    parent = ScrollTarget()
    child = FocusTarget("child")
    hit = _hit(child, ancestors=(parent,))
    assert _mouse(router, MouseEvent(button="wheel_down", kind="wheel"), hit) is True
    assert _mouse(router, MouseEvent(button="wheel_left", kind="wheel"), hit) is True
    assert calls == [("y", 1), ("x", -1)]


def test_focus_manager_keeps_modal_scope_trapped_until_pop() -> None:
    lower, upper = FocusTarget("lower"), FocusTarget("upper")
    manager = FocusManager()
    manager.push(FocusScope([lower]))
    manager.push(FocusScope([upper]))
    assert manager.focus(lower) is False
    assert manager.focused is upper
    manager.pop()
    assert manager.focused is lower


def test_router_uses_the_zero_argument_activatable_capability() -> None:
    calls: list[str] = []

    class Action(FocusTarget):
        activatable = True

        def activate(self) -> bool:
            calls.append("activate")
            return True

    action = Action("action")
    focus = FocusManager()
    focus.push(FocusScope([action]))
    router = _router(focus)
    assert router.dispatch(KeyEvent("enter")) is True
    assert calls == ["activate"]


def test_mouse_release_with_a_different_button_does_not_click() -> None:
    from motui.components import Button

    calls: list[str] = []
    button = Button("Go", on_activate=lambda: calls.append("go"))
    router = _router()
    hit = _hit(button, x=5, y=2)
    assert _mouse(router, MouseEvent(button="left", x=6, y=3, kind="press"), hit) is True
    assert _mouse(router, MouseEvent(button="right", x=6, y=3, kind="release"), hit) is True
    assert calls == []


def test_focus_manager_can_remove_an_auto_scope_below_a_modal() -> None:
    lower, upper = FocusTarget("lower"), FocusTarget("upper")
    manager = FocusManager()
    auto = FocusScope([lower])
    manager.push(auto)
    manager.push(FocusScope([upper]))
    assert manager.remove(auto) is True
    assert manager.focused is upper
    manager.pop()
    assert manager.focused is None


def test_button_kind_style_overrides_and_disabled_click() -> None:
    from motui.components import Button
    from motui.components.basic import ButtonKind
    from motui.core import Styles

    calls: list[str] = []
    button = Button(
        "Go",
        on_activate=lambda: calls.append("go"),
        kind=ButtonKind.PRIMARY,
        styles=Styles(),
    )
    assert button.kind is ButtonKind.PRIMARY
    router = _router()
    hit = _hit(button)
    press = MouseEvent(button="left", x=1, y=1, kind="press")
    assert _mouse(router, press, hit) is True
    assert _mouse(router, MouseEvent(button="left", x=1, y=1, kind="release"), hit) is True
    assert calls == ["go"]

    button.disabled = True
    assert _mouse(router, press, hit) is False
    assert _mouse(router, MouseEvent(button="left", x=1, y=1, kind="release"), hit) is False
    assert calls == ["go"]
