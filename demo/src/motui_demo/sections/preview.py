"""Temporary bounded scene bodies used while the shell registry is restored."""

from __future__ import annotations

from motui.components import Column, Panel, Spacer, Text
from motui.core import Constraints, KeyEvent, Measurement, Pos, Rect, Theme
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget

from ..scene import SceneHost, SceneSpec

_TILE_NAMES = ("components", "layout", "motion", "dashboard", "terminal", "themes")


class PreviewScene(Component):
    """A small composite that proves the nine-scene shell contract end to end."""

    def __init__(self, spec: SceneSpec, theme: Theme, host: SceneHost) -> None:
        self.name = spec.name
        self.host = host
        self.node = Node()
        hints = "\n".join(f"{key:<18} {action}" for key, action in spec.keys)
        self.body = Panel(
            Column(
                [
                    Text("MOTUI / SIGNAL LAB", style=theme.content.accent, theme=theme),
                    Text(spec.title, style=theme.content.headings[0], theme=theme),
                    Text(spec.blurb, style=theme.text.muted, theme=theme),
                    Spacer(height=1),
                    Text("Restoring the Signal Lab scene…", style=theme.text.faint, theme=theme),
                    Text(hints or "F1 field manual · F2 calm · c-t theme", theme=theme),
                ],
                gap=1,
            ),
            title=spec.title.upper(),
            theme=theme,
        )

    def measure(self, constraints: Constraints) -> Measurement:
        return self.body.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child = self.body.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.rect.contains(pos):
            return None
        return self.body.hit_test(box.children[0], pos)

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if self.name == "splash":
            if key in ("enter", "space", "escape"):
                self.host.switch("menu")
                return True
            return False
        if self.name == "menu":
            if key in "123456" and int(key) <= len(_TILE_NAMES):
                self.host.switch(_TILE_NAMES[int(key) - 1])
                return True
            if key in ("enter", "space"):
                self.host.switch("components")
                return True
            if key == "g":
                self.host.switch("gallery")
                return True
            if key == "escape":
                self.host.switch("splash")
                return True
            return key in ("up", "left", "down", "right", "tab", "s-tab")
        if key == "escape":
            self.host.switch("menu")
            return True
        return False
