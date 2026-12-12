"""The X-Ray section: keys, mouse and paint, dissected."""

from __future__ import annotations

from motui.components import Column, Panel, Row, Spacer, Text, TrackSpec
from motui.content import DrawingCanvas
from motui.core import (
    GLYPHS,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    WrapMode,
    seat,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..scene import TICK_HZ, SceneHost

__all__ = ["TerminalScene", "build_terminal"]

_SYNC_OPEN = "\\x1b[?2026h"
_SYNC_CLOSE = "\\x1b[?2026l"
_MOUSE_ENABLE = "\\x1b[?1000h \\x1b[?1003h \\x1b[?1006h"
_FEED_DEPTH = 4
_STAIR = tuple((x, (x * 5) % 7) for x in range(8))
_BASE16 = (
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "magenta",
    "cyan",
    "white",
    "bright_black",
    "bright_red",
    "bright_green",
    "bright_yellow",
    "bright_blue",
    "bright_magenta",
    "bright_cyan",
    "bright_white",
)
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)
_BAR_256 = tuple(
    f"#{value:02x}{value:02x}{value:02x}" for value in (8 + 10 * step for step in range(24))
) + tuple(f"#0000{value:02x}" for value in _CUBE_LEVELS)
_TRUE_FROM = (22, 29, 39)
_TRUE_TO = (83, 200, 240)
_TRUE_STEPS = 32


def _gradient() -> tuple[str, ...]:
    span = _TRUE_STEPS - 1
    return tuple(
        "#{:02x}{:02x}{:02x}".format(
            *(
                first + (second - first) * step // span
                for first, second in zip(_TRUE_FROM, _TRUE_TO, strict=True)
            )
        )
        for step in range(_TRUE_STEPS)
    )


def _bar_canvas(theme: Theme) -> DrawingCanvas:
    canvas = DrawingCanvas(width=48, height=4, theme=theme)
    for row, (label, colors) in enumerate(
        (("16", _BASE16), ("256", _BAR_256), ("rgb", _gradient()))
    ):
        canvas.text(0, row, f"{label:<5}", theme.text.muted)
        for index, color in enumerate(colors):
            canvas.put(5 + index, row, GLYPHS.bar_full, Style(fg=color))
    canvas.text(
        0,
        3,
        "16 base · 24 gray + 6 cube · 24-bit sweep",
        theme.text.faint,
    )
    return canvas


def _ladder_canvas(theme: Theme) -> DrawingCanvas:
    canvas = DrawingCanvas(width=48, height=4, theme=theme)
    for row, name in enumerate(("cell", "half", "braille")):
        canvas.text(0, row, f"{name:<8}", theme.text.muted)
        marker = DrawingCanvas(width=10, height=1, plot_marker=name, theme=theme)
        marker.plot(_STAIR, style=theme.content.accent)
        canvas.blit(marker, 8, row)
        canvas.text(20, row, " ", theme.text.faint)
        canvas.text(21, row, seat(GLYPHS.notice_success), theme.status.success)
        canvas.text(23, row, "ok", theme.text.faint)
    canvas.text(0, 3, "octant  —  not probed (core: half/braille)", theme.text.faint)
    return canvas


class _SessionBody:
    """Five label/value rows without a nested row/column measurement tree."""

    def __init__(self, theme: Theme) -> None:
        self.theme = theme
        self.labels = ("size", "probe", "sync", "route", "budget")
        self.values: tuple[str, ...] = ("", "", "", "", "")
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height is None else min(5, constraints.max_height),
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for row, (label, value) in enumerate(zip(self.labels, self.values, strict=True)):
            if row >= box.rect.height:
                break
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + row),
                f"{label:<8}",
                self.theme.text.muted,
            )
            canvas.write(
                Pos(x=box.rect.x + 8, y=box.rect.y + row),
                value,
                self.theme.text.base,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class TerminalScene(Component):
    """A 2x2 report grid whose only mutable state is the event feed."""

    name = "terminal"

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.name = "terminal"
        self.node = Node()
        self._phase = 0
        self._cursor = Pos()
        self._width = 100
        self._height = 30
        self._feed: tuple[str, ...] = ()
        self._session_body = _SessionBody(theme)
        self._feed_text = State("")
        self._session_panel = Panel(self._session_body, title="session", theme=theme)
        self._feed_panel = Panel(
            Text(self._feed_text, style=theme.text.faint, theme=theme, wrap=WrapMode.CLIP),
            title="events · live",
            theme=theme,
        )
        self._bars_panel = Panel(_bar_canvas(theme), title="color by capability", theme=theme)
        self._ladder_panel = Panel(
            _ladder_canvas(theme),
            title="marker ladder",
            theme=theme,
        )
        self._top = Row([self._session_panel, self._feed_panel], gap=1)
        self._bottom = Row([self._bars_panel, self._ladder_panel], gap=1)
        self._body = Column(
            [self._top, Spacer(height=1), self._bottom],
            tracks=(TrackSpec("fixed", 3), TrackSpec("fixed", 1), TrackSpec("fixed", 3)),
        )
        self._root = Column(
            [
                Row(
                    [
                        Text(
                            "X-RAY / INPUT TO CELLS",
                            style=theme.content.accent,
                            theme=theme,
                            wrap=WrapMode.CLIP,
                        ),
                        Text(
                            "· follow every event through the paint pipeline",
                            style=theme.text.faint,
                            theme=theme,
                            wrap=WrapMode.CLIP,
                        ),
                    ],
                    gap=1,
                ),
                self._body,
                Text(
                    "arrows move · enter/space emit · click reports · esc lab",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
            ],
            tracks=(TrackSpec("fixed", 1), TrackSpec("flex", 1), TrackSpec("fixed", 1)),
        )
        self._refresh_feed()
        self._refresh_session(100, 30)

    @property
    def feed(self) -> tuple[str, ...]:
        return self._feed

    def enter(self) -> None:
        self._feed = ()
        self._refresh_feed()

    def _refresh_session(self, width: int, height: int) -> None:
        self._width, self._height = width, height
        values = (
            f"{width} x {height} cells",
            f"({self._cursor.x}, {self._cursor.y}) · arrows move",
            f"{_SYNC_OPEN} {_SYNC_CLOSE}",
            "key → event → widget → diff → cells",
            f"{1000 / TICK_HZ:.1f} ms/frame · unchanged rows write zero",
        )
        self._session_body.values = values
        self._session_body.node.mark_dirty(paint=True)

    def _refresh_feed(self) -> None:
        lines = [f"enable {_MOUSE_ENABLE}"]
        if self._feed:
            lines.extend(self._feed)
            lines.append("click again: the next report lands here")
        else:
            lines.extend(
                (
                    "no reports yet (headless)",
                    "decode SGR-1006 / X10 / urxvt-1015",
                    "a live click lands here with its cell",
                )
            )
        self._feed_text.set("\n".join(lines))

    def _emit(self, report: str) -> None:
        self._feed = (*self._feed, report)[-_FEED_DEPTH:]
        self._refresh_feed()
        self._refresh_session(self._width, self._height)

    def tick(self, phase: int, dt: float) -> None:
        del dt
        self._phase = phase

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if key == "escape":
            self.host.switch("menu")
            return True
        if key == "q":
            self.host.quit()
            return True
        if key in ("left", "right", "up", "down"):
            dx = -1 if key == "left" else 1 if key == "right" else 0
            dy = -1 if key == "up" else 1 if key == "down" else 0
            self._cursor = Pos(
                x=max(0, min(self._width - 1, self._cursor.x + dx)),
                y=max(0, min(self._height - 1, self._cursor.y + dy)),
            )
            self._refresh_session(self._width, self._height)
            return True
        if key in ("enter", "space"):
            self._emit(f"{key} ({self._cursor.x}, {self._cursor.y})")
            return True
        return False

    def on_click(self, pos: Pos) -> bool:
        self._cursor = pos
        self._emit(f"click ({pos.x}, {pos.y})")
        return True

    def measure(self, constraints: Constraints) -> Measurement:
        return self._root.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        body_height = max(0, rect.height - 2)
        top_height = max(3, (body_height - 1) // 2)
        bottom_height = max(3, body_height - 1 - top_height)
        self._body.tracks = (
            TrackSpec("fixed", top_height),
            TrackSpec("fixed", 1),
            TrackSpec("fixed", bottom_height),
        )
        left = min(52, max(30, rect.width * 52 // 100))
        left = min(left, max(0, rect.width - 1))
        tracks = (TrackSpec("fixed", left), TrackSpec("flex", 1))
        self._top.tracks = tracks
        self._bottom.tracks = tracks
        self._refresh_session(rect.width, rect.height)
        child = self._root.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None


def build_terminal(theme: Theme, host: SceneHost) -> Component:
    """Build the X-Ray terminal report."""

    return TerminalScene(theme, host)
