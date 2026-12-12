"""The MotUI 3 Signal Lab shell.

The shell owns global product state and chrome.  Scene components own their
bodies; the renderer remains the only code that recursively paints children.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from typing import Protocol, runtime_checkable

from motui.components import ButtonSpec, Dialog, Text, ToastStack
from motui.core import (
    Constraints,
    Event,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    fit_text,
    visible_width,
)
from motui.interaction import (
    CommandRegistry,
    Editable,
    FocusScope,
    KeyContext,
    iter_focus_targets,
)
from motui.render import Renderer, Surface, cut_line
from motui.runtime import Application
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget, Scene
from motui.state import State

from .palettes import DEMO_THEMES, DemoTheme
from .registry import JUMPABLE, SCENES, SPEC_BY_NAME, SPECS
from .scene import START_PHASE, TICK_HZ, SceneSpec

__all__ = ["SCENES", "THEMES", "TITLES", "Showcase", "scene_text"]

TITLES = {spec.name: spec.title for spec in SPECS}
THEMES = tuple(item.theme for item in DEMO_THEMES)
_TRANSITION_TICKS = 10
_TRANSITIONS = ("slice", "scan")
_SCENE_KEYS = (
    "up",
    "down",
    "left",
    "right",
    "tab",
    "s-tab",
    "enter",
    "space",
    "g",
    "s",
    "p",
    "r",
    "n",
    "c",
    *"123456789",
)


@runtime_checkable
class _IndexedScene(Protocol):
    index: int


class _DemoKeyContext(KeyContext):
    """A key context whose scene callbacks may decline an event.

    ``KeyContext`` deliberately treats every binding as consumed.  Signal Lab
    needs a narrower policy: a scene hotkey returns ``False`` when an editable
    control or the normal focus ring should receive the key, while shell
    actions return ``None`` and are always consumed.
    """

    def __init__(self) -> None:
        super().__init__()
        self._callbacks: dict[str, Callable[[], object]] = {}

    def bind(self, chord: str, command: str | Callable[[], object]) -> None:
        if callable(command):
            self._callbacks[chord] = command
        else:
            super().bind(chord, command)

    def invoke(self, event: KeyEvent, registry: CommandRegistry | None = None) -> bool:
        callback = self._callbacks.get(event.key)
        if callback is not None:
            return callback() is not False
        return super().invoke(event, registry)


class _FieldManual:
    """The F1 product overlay, painted as a detached MotUI panel."""

    def __init__(self, showcase: Showcase) -> None:
        self.showcase = showcase

    @property
    def is_open(self) -> bool:
        return self.showcase.help_open

    def open(self) -> None:
        self.showcase.help_open = True

    def close(self) -> None:
        self.showcase.help_open = False

    def handle_event(self, event: Event) -> bool:
        if not self.is_open:
            return False
        if isinstance(event, KeyEvent) and event.key in ("escape", "f1", "?"):
            self.close()
        return True

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open:
            return
        theme = self.showcase.theme.get()
        spec = self.showcase.spec
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        canvas.fill(rect, theme.overlays.scrim)
        lines = [
            f"{spec.title} — {spec.blurb}",
            "",
            "global  F1/? help · F2 calm · c-t theme · c-p commands",
            "        esc back · q quit (outside text fields)",
            "",
            *(f"{key:<18} {action}" for key, action in spec.keys),
        ]
        panel = Text("\n".join(lines), theme=theme)
        from motui.components import Panel

        frame = Panel(panel, title="SIGNAL LAB / field manual", theme=theme)
        panel_width = min(rect.width, max(1, min(76, max(24, rect.width - 6))))
        max_height = max(1, rect.height - 2)
        measured = frame.measure(Constraints(max_width=panel_width, max_height=max_height))
        width = min(rect.width, measured.width)
        height = min(rect.height, measured.height)
        left = rect.x + max(0, (rect.width - width) // 2)
        top = rect.y + max(0, (rect.height - height) // 2)
        panel_rect = Rect(x=left, y=top, width=width, height=height)
        box = frame.arrange(
            panel_rect, Constraints(max_width=panel_rect.width, max_height=panel_rect.height)
        )
        Renderer().paint_tree(box, canvas.clip(panel_rect))


class _TransitionOverlay:
    """Paint the frozen previous scene underneath the incoming scene."""

    def __init__(self, showcase: Showcase) -> None:
        self.showcase = showcase

    @property
    def is_open(self) -> bool:
        return self.showcase.transition_active

    def open(self) -> None:
        return None

    def close(self) -> None:
        self.showcase.clear_transition()

    def handle_event(self, event: Event) -> bool:
        del event
        return False

    def paint(self, canvas: PaintTarget, scene: Scene) -> None:
        if not self.is_open:
            return
        rect = scene.tree.root.rect if scene.tree is not None else Rect(width=80, height=24)
        previous = self.showcase.render_previous(rect)
        if previous is None or rect.width <= 0 or rect.height <= 0:
            return
        progress = min(1.0, (self.showcase.phase + 1) / _TRANSITION_TICKS)
        visible_height = rect.height - (1 if self.showcase.status_line else 0)
        for y in range(visible_height):
            if y >= len(previous.rows):
                break
            if self.showcase.transition_kind == "slice":
                offset = (y % 5) * rect.width // 25
                columns = max(0, min(rect.width, round(rect.width * progress) - offset))
                start, end = (rect.width - columns, rect.width) if y % 2 else (0, columns)
            else:
                local = max(0.0, min(1.0, progress * 1.5 - (y % 4) * 0.12))
                columns = round(rect.width * local)
                start, end = (rect.width - columns, rect.width) if y % 2 else (0, columns)
            if end <= start:
                continue
            piece = cut_line(previous.rows[y], start, end)
            x = rect.x + start
            for segment in piece.segments:
                canvas.write(
                    Pos(x=x, y=rect.y + y),
                    segment.text,
                    segment.style,
                    link=segment.link,
                    action=segment.action,
                )
                x += segment.width


class Showcase(Component):
    """Keyboard-first Signal Lab shell with global theme and help controls."""

    def __init__(
        self,
        scene: str = "splash",
        *,
        theme: Theme | None = None,
        seed: int | None = 0,
        status_line: bool = False,
        phase: int = START_PHASE,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        if scene not in SPEC_BY_NAME:
            raise ValueError(f"unknown scene {scene!r}: expected one of {SCENES}")
        self.scene = State(scene)
        self.theme = State(theme or DEMO_THEMES[0].theme)
        self._help = State(False)
        self._motion = State(True)
        self._status_line = State(status_line)
        self.phase = phase
        self.status_note = "--"
        self.on_quit = on_quit
        self._seed = seed
        self._rng = random.Random(seed)
        self._transition = "slice"
        self._previous: str | None = None
        self._previous_phase: int | None = None
        self._child_name = scene
        self._menu_index: int | None = None
        self._scenes: dict[str, Component] = {}
        self._app: Application | None = None
        self._scope: FocusScope | None = None
        self._attached = False
        self.node = Node()
        self.toasts = ToastStack(theme=self.theme.get())
        self._help_overlay = _FieldManual(self)
        self._transition_overlay = _TransitionOverlay(self)
        self.keys = _DemoKeyContext()
        self._child: Component = self._build()
        self._enter_child()
        self._sync_child_phase()
        self.scene.subscribe(self._scene_changed)
        self.theme.subscribe(self._theme_changed)
        self._help.subscribe(
            lambda _value: self.node.mark_dirty(measure=False, arrange=False, paint=True)
        )
        self._motion.subscribe(
            lambda _value: self.node.mark_dirty(measure=False, arrange=False, paint=True)
        )
        self._status_line.subscribe(
            lambda _value: self.node.mark_dirty(measure=False, arrange=False, paint=True)
        )
        self._bind_keys()

    @property
    def seed(self) -> int | None:
        return self._seed

    @property
    def base_style(self) -> Style:
        return self.theme.get().surfaces.base

    @property
    def spec(self) -> SceneSpec:
        return SPEC_BY_NAME[self.scene.get()]

    @property
    def title(self) -> str:
        return self.spec.title

    @property
    def theme_index(self) -> int:
        try:
            return next(
                index for index, item in enumerate(DEMO_THEMES) if item.theme == self.theme.get()
            )
        except StopIteration:
            return -1

    @property
    def theme_spec(self) -> DemoTheme | None:
        index = self.theme_index
        return DEMO_THEMES[index] if index >= 0 else None

    @property
    def help_open(self) -> bool:
        return self._help.get()

    @help_open.setter
    def help_open(self, value: bool) -> None:
        self._help.set(value)

    @property
    def motion(self) -> bool:
        return self._motion.get()

    @motion.setter
    def motion(self, value: bool) -> None:
        self._motion.set(value)

    @property
    def status_line(self) -> bool:
        return self._status_line.get()

    @status_line.setter
    def status_line(self, value: bool) -> None:
        self._status_line.set(value)

    @property
    def children(self) -> tuple[Component, ...]:
        return (self._child,)

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        return tuple(iter_focus_targets(self._child))

    def _build(self) -> Component:
        name = self.scene.get()
        child = self._scenes.get(name)
        if child is None:
            child = self.spec.factory(self.theme.get(), self)
            self._scenes[name] = child
        return child

    def _enter_child(self) -> None:
        enter = getattr(self._child, "enter", None)
        if callable(enter):
            enter()

    def _restore_scene_checkpoint(self) -> None:
        if (
            self.scene.get() == "menu"
            and self._menu_index is not None
            and isinstance(self._child, _IndexedScene)
        ):
            self._child.index = self._menu_index

    def _sync_child_phase(self) -> None:
        tick = getattr(self._child, "tick", None)
        if callable(tick):
            tick(self.phase, 0.0)

    def _rebuild(self) -> None:
        self._child = self._build()
        self._enter_child()
        self._restore_scene_checkpoint()
        self._sync_child_phase()
        self._refresh_focus()
        self.node.mark_dirty()

    def _scene_changed(self, _value: str) -> None:
        previous = self._child_name
        if previous == "menu" and isinstance(self._child, _IndexedScene):
            self._menu_index = self._child.index
        current = self.scene.get()
        if previous != current and self.motion:
            self._previous = previous
            self._previous_phase = self.phase
            self._transition = self._rng.choice(_TRANSITIONS)
        else:
            self._previous = None
            self._previous_phase = None
        self._child_name = current
        self.phase = START_PHASE
        self._rebuild()

    def _theme_changed(self, _value: Theme) -> None:
        if self.scene.get() == "menu" and isinstance(self._child, _IndexedScene):
            self._menu_index = self._child.index
        self._scenes.clear()
        self._child = self._build()
        self._enter_child()
        self._restore_scene_checkpoint()
        self.toasts.theme = self.theme.get()
        self.phase = START_PHASE
        self._previous = None
        self._previous_phase = None
        self._sync_child_phase()
        self._refresh_focus()
        self.node.mark_dirty()

    def _editor_has_focus(self) -> bool:
        target = self._app.focus.focused if self._app is not None else None
        return target is not None and isinstance(target, Editable)

    def _scene_key(self, key: str) -> bool:
        hotkeys = getattr(self._child, "editor_hotkeys", ())
        if self._editor_has_focus() and key not in hotkeys:
            return False
        hook = getattr(self._child, "on_key", None)
        return bool(hook(KeyEvent(key))) if callable(hook) else False

    def _quit_outside_editor(self) -> bool:
        if self._editor_has_focus():
            return False
        self.quit()
        return True

    def _escape(self) -> bool:
        if self._scene_key("escape"):
            return True
        if self.scene.get() == "menu":
            self.switch("splash")
        elif self.scene.get() != "splash":
            self.switch("menu")
        return True

    def _bind_keys(self) -> None:
        self.keys.bind("f1", self.toggle_help)
        self.keys.bind("?", self.toggle_help)
        self.keys.bind("f2", self.toggle_motion)
        self.keys.bind("c-t", self.cycle_theme)
        self.keys.bind("c-c", self.quit)
        self.keys.bind("q", self._quit_outside_editor)
        self.keys.bind("escape", self._escape)
        for key in _SCENE_KEYS:
            self.keys.bind(key, lambda key=key: self._scene_key(key))

    def attach(self, app: Application) -> None:
        """Bind shell services to a real application and install its overlays."""

        if self._attached and self._app is app:
            return
        self._app = app
        self._scope = FocusScope(self.focus_targets)
        app.focus.push(self._scope)
        _ = self._scope.focused
        app.overlays.add(self._transition_overlay)
        app.overlays.add(self.toasts)
        app.overlays.add(self._help_overlay)
        app.keys.push(self.keys)
        self._attached = True

    def _refresh_focus(self) -> None:
        app = self._app
        if app is None or self._scope is None:
            return
        targets = self.focus_targets
        scopes = app.focus.scopes
        if self._scope not in scopes:
            self._scope = FocusScope(targets)
            app.focus.push(self._scope)
            _ = self._scope.focused
            return
        index = scopes.index(self._scope)
        above = scopes[index + 1 :]
        for _scope in above:
            app.focus.pop()
        app.focus.remove(self._scope)
        self._scope = FocusScope(targets)
        app.focus.push(self._scope)
        _ = self._scope.focused
        for scope in above:
            app.focus.push(scope)

    @property
    def transition_active(self) -> bool:
        return (
            self._previous is not None
            and self._previous_phase is not None
            and self.phase < _TRANSITION_TICKS
        )

    @property
    def transition_kind(self) -> str:
        return self._transition

    def render_previous(self, rect: Rect) -> Surface | None:
        """Render the frozen outgoing scene for the deterministic transition."""

        name = self._previous
        phase = self._previous_phase
        if name is None or phase is None:
            return None
        previous = self._scenes.get(name)
        if previous is None:
            return None
        tick = getattr(previous, "tick", None)
        if callable(tick):
            tick(phase, 0.0)
        tree = Scene(previous).layout(rect)
        return Renderer().render(
            tree,
            rect.width,
            rect.height,
            base_style=self.theme.get().surfaces.base,
        )

    def clear_transition(self) -> None:
        self._previous = None
        self._previous_phase = None

    def switch(self, name: str, *, phase: int = START_PHASE) -> None:
        if name not in SPEC_BY_NAME:
            raise ValueError(f"unknown scene {name!r}: expected one of {SCENES}")
        if name == self.scene.get():
            self.phase = phase
            self._rebuild()
            return
        self.scene.set(name)
        if phase != START_PHASE:
            self.seek(phase)

    def seek(self, phase: int) -> None:
        reset = phase < self.phase
        if reset:
            self.phase = START_PHASE
            self._previous = None
            self._previous_phase = None
            self._enter_child()
            self._restore_scene_checkpoint()
        self.phase = phase
        self._sync_child_phase()
        if reset:
            self._refresh_focus()
        self.node.mark_dirty()

    def set_theme(self, index: int) -> None:
        item = DEMO_THEMES[index % len(DEMO_THEMES)]
        if item.theme == self.theme.get():
            self._theme_changed(item.theme)
        else:
            self.theme.set(item.theme)

    def cycle_theme(self, step: int = 1) -> None:
        index = self.theme_index
        if index < 0:
            index = -1 if step > 0 else 0
        self.set_theme(index + step)

    def toggle_help(self) -> None:
        self.help_open = not self.help_open

    def toggle_motion(self) -> None:
        self.motion = not self.motion

    def set_status(self, note: str) -> None:
        self.status_note = note
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def refresh_focus(self) -> None:
        self._refresh_focus()

    def toast(self, message: str, *, level: str = "info") -> None:
        if self._app is None:
            self.set_status(message)
            return
        self.toasts.add(message, level=level)

    def clear_toasts(self) -> None:
        self.toasts.close()

    def show_dialog(
        self,
        body: Component,
        *,
        title: str,
        buttons: tuple[ButtonSpec, ...] | Sequence[ButtonSpec] = (),
        on_close: Callable[[object | None], None] | None = None,
    ) -> Dialog:
        dialog = Dialog(
            body,
            title=title,
            buttons=buttons,
            on_close=on_close,
            focus_manager=self._app.focus if self._app is not None else None,
            on_invalidate=self._app.session.request_render if self._app is not None else None,
            theme=self.theme.get(),
        )
        if self._app is not None:
            self._app.overlays.add(dialog)
            dialog.open()
        return dialog

    def quit(self) -> None:
        if self.on_quit is not None:
            self.on_quit()
        elif self._app is not None:
            self._app.quit()

    def route(self, target: str | None) -> None:
        if target is None:
            return
        if target == "quit":
            self.quit()
        elif target == "theme-next":
            self.cycle_theme()
        elif target == "theme-prev":
            self.cycle_theme(-1)
        elif target.startswith("theme:"):
            self.set_theme(int(target.split(":", 1)[1]))
        elif target == "next":
            index = JUMPABLE.index(self.scene.get()) if self.scene.get() in JUMPABLE else -1
            self.switch(JUMPABLE[(index + 1) % len(JUMPABLE)])
        else:
            self.switch(target)

    def tick(self, dt: float = 1.0 / TICK_HZ) -> str | None:
        if not self.motion or self.help_open:
            return None
        self.phase += 1
        if self._previous is not None and self.phase >= _TRANSITION_TICKS:
            self._previous = None
            self._previous_phase = None
        hook = getattr(self._child, "tick", None)
        target = hook(self.phase, dt) if callable(hook) else None
        if isinstance(target, str):
            self.route(target)
        self.node.mark_dirty(measure=False, arrange=False, paint=True)
        return target if isinstance(target, str) else None

    def measure(self, constraints: Constraints) -> Measurement:
        return self._child.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        height = max(0, rect.height - (1 if self.status_line else 0))
        child_rect = Rect(x=rect.x, y=rect.y, width=rect.width, height=height)
        child = self._child.arrange(child_rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if not self.status_line or box.rect.height <= 0:
            return
        theme = self.theme.get()
        label = self.theme_spec.label if self.theme_spec is not None else "Custom"
        mode = "LIVE" if self.motion else "CALM"
        left = f" SIGNAL LAB / {self.spec.title}"
        right = f"{label} · {mode} · {self.status_note} "
        row = Rect(x=box.rect.x, y=box.rect.bottom - 1, width=box.rect.width, height=1)
        canvas.fill(row, theme.surfaces.base)
        if visible_width(left) + visible_width(right) + 1 <= row.width:
            gap = row.width - visible_width(left) - visible_width(right)
            canvas.write(Pos(x=row.x, y=row.y), left, theme.content.accent)
            canvas.write(
                Pos(x=row.x + visible_width(left), y=row.y),
                " " * gap,
                theme.surfaces.base,
            )
            canvas.write(
                Pos(x=row.right - visible_width(right), y=row.y),
                right,
                theme.text.muted,
            )
        else:
            canvas.write(
                Pos(x=row.x, y=row.y),
                fit_text(left + "  " + right, row.width),
                theme.text.muted,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if self.status_line and pos.y == box.rect.bottom - 1:
            return None
        if not box.children or not box.rect.contains(pos):
            return None
        return self._child.hit_test(box.children[0], pos)

    def on_key(self, event: KeyEvent) -> bool:
        registry = self._app.commands if self._app is not None else None
        if self.keys.invoke(event, registry):
            return True
        return self._scene_key(event.key)

    def __repr__(self) -> str:
        return f"Showcase(scene={self.scene.get()!r}, phase={self.phase})"


def scene_text(
    name: str,
    *,
    width: int = 100,
    height: int = 30,
    phase: int | None = None,
    seed: int = 0,
    status_line: bool = False,
) -> str:
    """Render one deterministic scene as plain text with trailing blanks removed."""

    spec = SPEC_BY_NAME.get(name)
    if spec is None:
        raise ValueError(f"unknown scene {name!r}: expected one of {SCENES}")
    showcase = Showcase(
        name,
        phase=spec.preview_phase if phase is None else phase,
        seed=seed,
        status_line=status_line,
    )
    app = Application(showcase)
    showcase.attach(app)
    surface = app.render_surface(width, height)
    lines = [row.text.rstrip() for row in surface.rows]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)
