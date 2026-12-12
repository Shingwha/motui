"""Skin Lab: four global palettes, real controls and compare mode."""

from __future__ import annotations

from motui.components import (
    Button,
    Checkbox,
    Column,
    Input,
    Panel,
    RadioGroup,
    Row,
    Slider,
    TrackSpec,
)
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    fit_text,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..palettes import DEMO_THEMES
from ..scene import SceneHost

__all__ = ["ThemesScene", "build_themes"]


def _roles(theme: Theme) -> tuple[tuple[str, str, Style], ...]:
    return (
        ("base", "signal text", theme.text.base),
        ("muted", "telemetry annotation", theme.text.muted),
        ("accent", "active experiment", theme.content.accent),
        ("secondary", "inline code", theme.content.inline_code),
        ("success", "✓ link acquired", theme.status.success),
        ("warning", "! interference", theme.status.warning),
        ("danger", "x signal lost", theme.status.danger),
    )


def _theme_index(theme: Theme) -> int:
    for index, item in enumerate(DEMO_THEMES):
        if item.theme == theme:
            return index
    return 0


class _RolesBody:
    """Product role samples painted inside an ordinary MotUI Panel."""

    def __init__(self, theme: Theme, *, limit: int = 7) -> None:
        self.theme = theme
        self.limit = limit
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        width = max(0, constraints.max_width - 2)
        rows = self.limit * (2 if width < 18 else 1)
        height = rows if constraints.max_height is None else min(rows, constraints.max_height)
        return Measurement(
            width=constraints.max_width,
            height=height,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width < 3 or box.rect.height < 1:
            return
        x = box.rect.x + 1
        width = max(0, box.rect.width - 2)
        compact = width < 18
        label_width = min(10, width // 2)
        for index, (label, sample, style) in enumerate(_roles(self.theme)[: self.limit]):
            row = index * (2 if compact else 1)
            if row >= box.rect.height:
                break
            if compact:
                canvas.write(
                    Pos(x=x, y=box.rect.y + row),
                    fit_text(label, width),
                    self.theme.text.faint,
                )
                if row + 1 < box.rect.height:
                    canvas.write(
                        Pos(x=x + 1, y=box.rect.y + row + 1),
                        fit_text(sample, max(0, width - 1)),
                        style,
                    )
            else:
                canvas.write(
                    Pos(x=x, y=box.rect.y + row),
                    fit_text(f"{label:<{label_width}}", width),
                    self.theme.text.faint,
                )
                canvas.write(
                    Pos(x=x + label_width, y=box.rect.y + row),
                    fit_text(sample, max(0, width - label_width)),
                    style,
                )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class ThemesScene(Component):
    """Skin Lab with real MotUI controls and a product-drawn comparison view."""

    name = "themes"
    editor_hotkeys = frozenset({"c", "tab", "s-tab", "backtab"})

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.node = Node()
        self._index = State(_theme_index(theme))
        self._compare = State(False)
        self._index.subscribe(
            lambda _value: self.node.mark_dirty(measure=False, arrange=False, paint=True)
        )
        self._compare.subscribe(lambda _value: self.node.mark_dirty())

        self._callsign = State("DSN-07")
        self._locked = State(True)
        self._band = State(1)
        self._gain = State(7.0)
        self.input = Input(
            self._callsign,
            placeholder="callsign",
            theme=theme,
        )
        self.checkbox = Checkbox(
            "lock uplink",
            self._locked,
            on_change=lambda _value: self.host.toast("uplink lock toggled"),
            theme=theme,
        )
        self.radio = RadioGroup(
            ["low", "mid", "high"],
            self._band,
            on_change=lambda _value: self.host.toast("band updated"),
            theme=theme,
        )
        self.slider = Slider(
            self._gain,
            maximum=10,
            width=20,
            theme=theme,
        )
        self.button = Button(
            "acquire signal",
            on_activate=lambda: self.host.toast("signal acquired"),
            theme=theme,
        )
        self._canonical_focus: tuple[Component, ...] = (
            self.input,
            self.checkbox,
            self.radio,
            self.slider,
            self.button,
        )
        self._focus_order = self._canonical_focus
        self._controls_panel = Panel(
            Column(list(self._canonical_focus), gap=1),
            title="LIVE CONTROLS",
            theme=theme,
        )
        self._roles_panel = Panel(_RolesBody(theme), title="SEMANTIC ROLES", padding=0, theme=theme)
        self._normal_body = Row(
            [self._roles_panel, self._controls_panel],
            gap=1,
            tracks=(TrackSpec("fixed", 44), TrackSpec("flex", 1)),
        )
        self._compare_body = Row(
            [
                Panel(
                    _RolesBody(item.theme, limit=5),
                    title=item.name,
                    padding=0,
                    theme=item.theme,
                )
                for item in DEMO_THEMES
            ],
            gap=1,
        )
        self._rect = Rect()
        self._body_rect = Rect()
        self._tab_rects: tuple[Rect, ...] = ()
        self._compare_rects: tuple[Rect, ...] = ()

    @property
    def index(self) -> int:
        return self._index.get()

    @index.setter
    def index(self, value: int) -> None:
        self._index.set(value % len(DEMO_THEMES))

    @property
    def compare(self) -> bool:
        return self._compare.get()

    @compare.setter
    def compare(self, value: bool) -> None:
        if self._compare.set(value):
            self.host.refresh_focus()

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        return () if self.compare else self._focus_order

    def enter(self) -> None:
        """Reset compare/focus while preserving the live control values."""

        self._focus_order = self._canonical_focus
        self.compare = False
        self.host.refresh_focus()
        self._tab_rects = ()
        self._compare_rects = ()

    def measure(self, constraints: Constraints) -> Measurement:
        height = 24 if constraints.max_height is None else constraints.max_height
        return Measurement(width=constraints.max_width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._layout(rect)
        body = self._compare_body if self.compare else self._normal_body
        child = body.arrange(
            self._body_rect,
            Constraints(max_width=self._body_rect.width, max_height=self._body_rect.height),
        )
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def _layout(self, rect: Rect) -> None:
        self._rect = rect
        tab_y = rect.y + 2
        tab_height = 1 if rect.height >= 3 else 0
        base_width = max(0, rect.width // len(DEMO_THEMES))
        self._tab_rects = tuple(
            Rect(
                x=rect.x + index * base_width,
                y=tab_y,
                width=rect.width - index * base_width
                if index == len(DEMO_THEMES) - 1
                else base_width,
                height=tab_height,
            )
            for index in range(len(DEMO_THEMES))
        )
        body_height = max(0, rect.height - 7)
        self._body_rect = Rect(x=rect.x, y=rect.y + 3, width=rect.width, height=body_height)
        each = max(0, (rect.width - 4) // len(DEMO_THEMES))
        self._compare_rects = tuple(
            Rect(
                x=rect.x + index * (each + 1),
                y=self._body_rect.y,
                width=rect.width - index * (each + 1) if index == len(DEMO_THEMES) - 1 else each,
                height=body_height,
            )
            for index in range(len(DEMO_THEMES))
        )
        left_width = min(44, max(28, rect.width * 44 // 100))
        left_width = min(left_width, max(0, rect.width - 1))
        self._normal_body.tracks = (
            TrackSpec("fixed", left_width),
            TrackSpec("flex", 1),
        )

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        rect = box.rect
        if rect.width <= 0 or rect.height <= 0:
            return
        theme = self.theme
        canvas.write(
            Pos(x=rect.x, y=rect.y),
            fit_text("SKIN LAB / GLOBAL THEME", rect.width),
            theme.content.accent,
        )
        if rect.height >= 2:
            canvas.write(
                Pos(x=rect.x, y=rect.y + 1),
                fit_text(
                    "Applied to every scene, every control and every pixel layer.",
                    rect.width,
                ),
                theme.text.faint,
            )
        self._paint_tabs(canvas)
        if rect.height >= 3:
            spec = DEMO_THEMES[self.index]
            canvas.write(
                Pos(x=rect.x, y=rect.bottom - 3),
                fit_text(f"{spec.label} · {spec.note}", rect.width),
                theme.text.muted,
            )
        if rect.height >= 2:
            canvas.write(
                Pos(x=rect.x, y=rect.bottom - 2),
                fit_text(
                    "1-4 apply · arrows/tab cycle · c compare · ctrl+t anywhere · esc lab",
                    rect.width,
                ),
                theme.text.faint,
            )

    def _paint_tabs(self, canvas: PaintTarget) -> None:
        for index, (rect, item) in enumerate(zip(self._tab_rects, DEMO_THEMES, strict=True)):
            if rect.width <= 0 or rect.height <= 0:
                continue
            selected = index == self.index
            style = self.theme.content.accent if selected else self.theme.text.muted
            marker = ">" if selected else " "
            canvas.write(
                Pos(x=rect.x, y=rect.y),
                fit_text(f"{marker} {item.name}", rect.width),
                style,
            )

    def _apply(self, index: int) -> bool:
        self.index = index
        self.host.set_theme(index)
        return True

    def _move_focus(self, delta: int) -> None:
        current = next(
            (
                index
                for index, target in enumerate(self._focus_order)
                if getattr(target, "focused", False)
            ),
            None,
        )
        if current is None:
            self._focus_order = self._canonical_focus
        else:
            shift = (current + delta) % len(self._focus_order)
            self._focus_order = self._focus_order[shift:] + self._focus_order[:shift]
        self.host.refresh_focus()
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if self.input.focused and key not in self.editor_hotkeys:
            return False
        if key == "escape":
            self.host.switch("menu")
            return True
        if key == "q":
            self.host.quit()
            return True
        if key == "c":
            self.compare = not self.compare
            return True
        if key == "c-t":
            self.host.cycle_theme()
            return True
        if len(key) == 1 and key in "1234":
            return self._apply(int(key) - 1)
        if self.compare:
            if key in ("left", "up", "s-tab", "backtab"):
                self.host.cycle_theme(-1)
                return True
            if key in ("right", "down", "tab"):
                self.host.cycle_theme()
                return True
            return False
        if key in ("up", "s-tab", "backtab"):
            self._move_focus(-1)
            return True
        if key == "down":
            self._move_focus(1)
            return True
        if key == "tab":
            self.host.cycle_theme()
            return True
        if key in ("left", "right"):
            if self.slider.focused:
                return False
            if self.radio.focused:
                direction = "up" if key == "left" else "down"
                return self.radio.on_key(KeyEvent(direction))
            self.host.cycle_theme(-1 if key == "left" else 1)
            return True
        return False

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.rect.contains(pos):
            return None
        if any(rect.contains(pos) for rect in self._tab_rects):
            return Hit(self, box, pos)
        if self.compare:
            if any(rect.contains(pos) for rect in self._compare_rects):
                return Hit(self, box, pos)
            return None
        if box.children:
            return self._normal_body.hit_test(box.children[0], pos)
        return None

    def on_click(self, pos: Pos) -> bool:
        absolute = Pos(x=self._rect.x + pos.x, y=self._rect.y + pos.y)
        for index, rect in enumerate(self._tab_rects):
            if rect.contains(absolute):
                return self._apply(index)
        if self.compare:
            for index, rect in enumerate(self._compare_rects):
                if rect.contains(absolute):
                    return self._apply(index)
        return False


def build_themes(theme: Theme, host: SceneHost) -> Component:
    """Build the Skin Lab scene."""

    return ThemesScene(theme, host)
