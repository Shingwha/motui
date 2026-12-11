"""Pulse: a keyboard- and mouse-playable sub-cell rhythm instrument."""

from __future__ import annotations

from motui.components import Align, Column, Text
from motui.content import PixelCanvas
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    WrapMode,
    fit_text,
    visible_width,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget

from ...palettes import pixel_palette
from ...scene import TICK_HZ, SceneHost
from .paint import paint
from .rings import POINTS, Ring, RingsGame

__all__ = ["MotionScene"]


class _MotionHud:
    """The score row, resolved from the game without render-time mutation."""

    def __init__(self, scene: MotionScene) -> None:
        self.scene = scene
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        left, right, right_style = self.scene.hud_values()
        if visible_width(left) + visible_width(right) + 1 <= box.rect.width:
            gap = box.rect.width - visible_width(left) - visible_width(right)
            canvas.write(box.rect.origin, left, self.scene.theme.text.muted)
            canvas.write(
                Pos(x=box.rect.x + visible_width(left), y=box.rect.y),
                " " * gap,
                self.scene.theme.text.faint,
            )
            canvas.write(
                Pos(x=box.rect.right - visible_width(right), y=box.rect.y),
                right,
                right_style,
            )
        else:
            canvas.write(
                box.rect.origin,
                fit_text(left + "  " + right, box.rect.width),
                self.scene.theme.text.muted,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class MotionScene(Component):
    """The deterministic rings game and its braille/half-cell presentation."""

    name = "motion"

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.name = "motion"
        self._phase = 0
        self._game = RingsGame()
        self._board = PixelCanvas(width=88, height=22, palette=pixel_palette(theme))
        self._geom = (self._board.pixel_width, self._board.pixel_height)
        self._paused = False
        self._pause_at = 0
        self._offset = 0
        self._feedback: tuple[Ring, int] | None = None
        self._draw_key: tuple[object, ...] | None = None
        self.node = Node()
        self._body = Column(
            [
                _MotionHud(self),
                Align(self._board),
                Text(
                    "space judge · p pause · r reset · click judge · esc lab · q quit",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
            ]
        )

    def enter(self) -> None:
        self._phase = 0
        self._game.reset()
        self._paused = False
        self._pause_at = 0
        self._offset = 0
        self._feedback = None
        self._draw_key = None

    @property
    def score(self) -> int:
        return self._game.score

    @property
    def combo(self) -> int:
        return self._game.combo

    @property
    def hits(self) -> int:
        return self._game.hits

    @property
    def attempts(self) -> int:
        return self._game.attempts

    @property
    def rings(self) -> list[Ring]:
        return self._game.rings

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def verdict(self) -> str | None:
        if self._feedback is None:
            return None
        return self._feedback[0].verdict

    def _judge(self) -> None:
        if self._paused:
            return
        ring = self._game.judge(self._game.now)
        if ring is not None:
            self._feedback = (ring, self._game.phase)
        self._draw_key = None

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if key == "space":
            self._judge()
            return True
        if key == "p":
            if self._paused:
                self._offset += self._phase - self._pause_at
            else:
                self._pause_at = self._phase
            self._paused = not self._paused
            self._draw_key = None
            return True
        if key == "r":
            self._offset = self._phase
            self._pause_at = self._phase
            self._game.reset()
            self._feedback = None
            self._draw_key = None
            return True
        if key == "escape":
            self.host.switch("menu")
            return True
        if key == "q":
            self.host.quit()
            return True
        return False

    def on_click(self, pos: Pos) -> bool:
        del pos
        self._judge()
        return True

    def tick(self, phase: int, dt: float) -> None:
        del dt
        self._phase = phase
        if not self._paused:
            self._game.sync(phase - self._offset, *self._geom)
        self._draw_key = None

    def _fit_board(self, width: int, height: int) -> None:
        if (width, height) != (self._board.width, self._board.height):
            self._board.resize(width, height)
            self._game.reset()
            self._feedback = None
        self._geom = (self._board.pixel_width, self._board.pixel_height)

    def hud_values(self) -> tuple[str, str, Style]:
        left = (
            f"PULSE  combo {self.combo:02d}  score {self.score:04d}"
            f"  hits {self.hits}/{self.attempts}"
        )
        right = "PAUSED" if self._paused else "SUB-CELL / BRAILLE"
        style = self.theme.content.accent
        if not self._paused:
            stage = self._game.stage
            if stage == "close":
                right = "READY"
            elif stage == "good":
                right = "HIT"
            elif stage == "perfect":
                right, style = "PERFECT", self.theme.status.success
        if self._feedback is not None:
            ring, at = self._feedback
            if self._game.phase - at <= 60 and ring.verdict is not None:
                label = "CLOSE" if ring.verdict == "force" else ring.verdict.upper()
                right = f"{label} +{POINTS[ring.verdict]}"
                style = (
                    self.theme.status.warning
                    if ring.verdict == "force"
                    else self.theme.status.success
                )
        return left, right, style

    def _draw(self) -> None:
        effective = self._pause_at if self._paused else self._phase
        effective -= self._offset
        key = (self._board.width, self._board.height, effective, self._paused)
        if key == self._draw_key:
            return
        self._draw_key = key
        self._game.sync(effective, *self._geom)
        self._board.clear()
        paint(self._board, self._game.rings, effective / TICK_HZ, effective)

    def measure(self, constraints: Constraints) -> Measurement:
        return self._body.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        board_width = max(12, min(88, rect.width))
        board_height = max(4, rect.height - 2)
        self._fit_board(board_width, board_height)
        self._draw()
        child = self._body.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None

    def __repr__(self) -> str:
        return f"MotionScene(score={self.score}, combo={self.combo}, rings={len(self.rings)})"


def build_motion(theme: Theme, host: SceneHost) -> Component:
    """Build the Pulse rhythm scene."""

    return MotionScene(theme, host)
