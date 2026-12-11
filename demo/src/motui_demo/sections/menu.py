"""The Signal Lab Home: a keyboard-first experiment index and preview frame."""

from __future__ import annotations

from motui.components import Column, Panel, Row, Spacer, Text, TrackSpec
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    WrapMode,
    fit_text,
    visible_width,
)
from motui.render import cut_line
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..scene import SceneHost, SceneSpec
from ..version import DEMO_VERSION

__all__ = ["MenuScene", "build_menu"]


class _Masthead:
    """The Home page's two-sided product masthead."""

    def __init__(self, theme: Theme) -> None:
        self.theme = theme
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        left = "MOTUI / SIGNAL LAB"
        right = f"06 EXPERIMENTS · {DEMO_VERSION}"
        if visible_width(left) + visible_width(right) + 1 <= box.rect.width:
            gap = box.rect.width - visible_width(left) - visible_width(right)
            canvas.write(box.rect.origin, left, self.theme.content.accent)
            canvas.write(
                Pos(x=box.rect.x + visible_width(left), y=box.rect.y),
                " " * gap,
                self.theme.text.faint,
            )
            canvas.write(
                Pos(x=box.rect.right - visible_width(right), y=box.rect.y),
                right,
                self.theme.text.faint,
            )
        else:
            canvas.write(
                box.rect.origin,
                fit_text(left, box.rect.width),
                self.theme.content.accent,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class _PreviewBody:
    """The selected experiment's product preview copy."""

    def __init__(self, owner: MenuScene) -> None:
        self.owner = owner
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height is None else constraints.max_height,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width < 3 or box.rect.height < 1:
            return
        spec = self.owner.selected
        width = max(0, box.rect.width - 2)
        x = box.rect.x + 1
        canvas.write(
            Pos(x=x, y=box.rect.y), fit_text(spec.blurb, width), self.owner.theme.text.muted
        )
        if box.rect.height >= 3:
            mini = spec.mini(self.owner.phase, max(8, width), self.owner.theme) if spec.mini else ()
            if mini:
                for row, line in enumerate(mini, start=2):
                    if row >= box.rect.height:
                        break
                    clipped = cut_line(line, 0, width)
                    column = x
                    for segment in clipped.segments:
                        canvas.write(
                            Pos(x=column, y=box.rect.y + row),
                            segment.text,
                            segment.style,
                            link=segment.link,
                            action=segment.action,
                        )
                        column += segment.width
            else:
                canvas.write(
                    Pos(x=x, y=box.rect.y + 2),
                    fit_text(spec.title.upper(), width),
                    self.owner.theme.content.accent,
                )
        if box.rect.height >= 5 and not spec.mini:
            canvas.write(
                Pos(x=x, y=box.rect.y + 4),
                fit_text("LIVE PREVIEW", width),
                self.owner.theme.text.faint,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class _IndexBody:
    """The experiment index and its retained row-level mouse targets."""

    def __init__(self, owner: MenuScene) -> None:
        self.owner = owner
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height is None else constraints.max_height,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def _row(self, pos: Pos) -> int | None:
        index = pos.y // 2
        if 0 <= index < len(self.owner.tiles) and pos.y < len(self.owner.tiles) * 2:
            return index
        return None

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width < 3 or box.rect.height < 1:
            return
        x = box.rect.x + 1
        width = max(0, box.rect.width - 2)
        for position, spec in enumerate(self.owner.tiles):
            row = position * 2
            if row + 1 >= box.rect.height:
                break
            selected = position == self.owner.index
            style = self.owner.theme.content.accent if selected else self.owner.theme.text.muted
            marker = ">" if selected else " "
            canvas.write(
                Pos(x=x, y=box.rect.y + row),
                fit_text(f"{marker} {position + 1:02d} {spec.title}", width),
                style,
            )
            detail = "LIVE PREVIEW" if selected else spec.name.upper()
            canvas.write(
                Pos(x=x, y=box.rect.y + row + 1),
                fit_text(f"     {detail}", width),
                self.owner.theme.text.faint,
            )
        archive = len(self.owner.tiles) * 2
        if archive + 1 < box.rect.height:
            canvas.write(
                Pos(x=x, y=box.rect.y + archive),
                fit_text("  ARCHIVE", width),
                self.owner.theme.text.faint,
            )
            canvas.write(
                Pos(x=x, y=box.rect.y + archive + 1),
                fit_text("  g  Component gallery", width),
                self.owner.theme.text.muted,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if self._row(pos) is not None and box.rect.contains(pos):
            return Hit(self, box, pos)
        return None

    def on_click(self, pos: Pos) -> bool:
        index = self._row(pos)
        if index is None:
            return False
        self.owner.index = index
        return self.owner.activate()


class MenuScene(Component):
    """The two-column Home page, composed from ordinary MotUI containers."""

    focusable = True
    name = "menu"

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        from ..registry import TILES

        self.theme = theme
        self.host = host
        self.tiles = tuple(TILES)
        self.node = Node()
        self.focused = False
        self.phase = 0
        self._index = State(0)
        self._index.subscribe(self._selection_changed)
        self._preview_panel = Panel(_PreviewBody(self), title="", padding=0, theme=theme)
        self._index_panel = Panel(
            _IndexBody(self), title="EXPERIMENT INDEX", padding=0, theme=theme
        )
        self._body = Row(
            [self._preview_panel, self._index_panel],
            gap=2,
            tracks=(TrackSpec("fixed", 60), TrackSpec("fixed", 30)),
        )
        self._left_margin = Spacer(width=0, height=1)
        self._right_margin = Spacer(width=0, height=1)
        self._root = Column(
            [
                _Masthead(theme),
                Text(
                    "A living atlas of terminal interfaces",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
                Spacer(height=1),
                self._body,
                Spacer(height=1),
                Text(
                    "↑↓/←→/tab select · enter launch · 1-6 direct · g gallery",
                    style=theme.text.muted,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
                Text(
                    "F1 manual · F2 calm · ctrl+t global theme · ctrl+p commands · esc splash",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
            ],
            tracks=(
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
                TrackSpec("flex", 1),
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
            ),
        )
        self._outer = Row(
            [self._left_margin, self._root, self._right_margin],
            gap=0,
            tracks=(TrackSpec("fixed", 0), TrackSpec("flex", 1), TrackSpec("fixed", 0)),
        )
        self._selection_changed(0)

    @property
    def index(self) -> int:
        return self._index.get()

    @index.setter
    def index(self, value: int) -> None:
        self._index.set(value % len(self.tiles))

    @property
    def selected(self) -> SceneSpec:
        return self.tiles[self.index]

    def _selection_changed(self, _value: int) -> None:
        self._preview_panel.title = f"{self.index + 1:02d} / {self.selected.title.upper()}"
        self._preview_panel.node.mark_dirty(paint=True)
        self._index_panel.node.mark_dirty(paint=True)
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def enter(self) -> None:
        """Keep the Home selection across entries, as in v2.1.2."""

    def tick(self, phase: int, dt: float) -> None:
        del dt
        self.phase = phase
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def measure(self, constraints: Constraints) -> Measurement:
        return self._outer.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        margin = 2 if rect.width >= 70 else 0
        available = max(0, rect.width - margin * 2)
        nav_width = min(30, max(23, rect.width * 29 // 100))
        nav_width = min(nav_width, max(0, available - 2))
        preview_width = max(0, available - nav_width - 2)
        self._left_margin.width = margin
        self._right_margin.width = margin
        self._left_margin.node.mark_dirty()
        self._right_margin.node.mark_dirty()
        self._outer.tracks = (
            TrackSpec("fixed", margin),
            TrackSpec("flex", 1),
            TrackSpec("fixed", margin),
        )
        self._body.tracks = (
            TrackSpec("fixed", preview_width),
            TrackSpec("fixed", nav_width),
        )
        child = self._outer.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.rect.contains(pos):
            return None
        return self._outer.hit_test(box.children[0], pos)

    def activate(self) -> bool:
        self.host.switch(self.selected.name)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if key in ("up", "left", "s-tab", "backtab"):
            self.index -= 1
            return True
        if key in ("down", "right", "tab"):
            self.index += 1
            return True
        if len(key) == 1 and key in "123456":
            self.index = int(key) - 1
            return self.activate()
        if key in ("enter", "space"):
            return self.activate()
        if key == "g":
            self.host.switch("gallery")
            return True
        if key == "escape":
            self.host.switch("splash")
            return True
        if key == "q":
            self.host.quit()
            return True
        return False


def build_menu(theme: Theme, host: SceneHost) -> Component:
    """Build the Signal Lab Home scene."""

    return MenuScene(theme, host)
