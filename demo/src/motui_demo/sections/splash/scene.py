"""The Signal Lab opening on one continuous visual timeline."""

from __future__ import annotations

import math
import random

from motui.components import Align, Column, Spacer, Text
from motui.content import PixelCanvas, PixelPalette
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    fit_text,
    visible_width,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ...palettes import style_rgb
from ...scene import SceneHost
from ...version import DEMO_VERSION
from .effects import (
    ACT_TICKS,
    EFFECTS,
    blend,
    paint_background,
    paint_wordmark,
)
from .wordmark import pick_scale

__all__ = ["SplashScene"]


def _mix(
    first: tuple[int, int, int], second: tuple[int, int, int], amount: float
) -> tuple[int, int, int]:
    return (
        round(first[0] + (second[0] - first[0]) * amount),
        round(first[1] + (second[1] - first[1]) * amount),
        round(first[2] + (second[2] - first[2]) * amount),
    )


def _cool(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        round(color[0] * 0.4),
        round(color[1] * 0.4),
        round(color[2] * 0.4),
    )


class _SplashHeader:
    """The opening's two-sided masthead."""

    def __init__(self, theme: Theme) -> None:
        self.theme = theme
        self.showcase_phase = 0
        self.node = Node()

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        left = " MOTUI // SIGNAL LAB"
        right = f"ACT {max(0, self.showcase_phase) // ACT_TICKS + 1:02d} · {DEMO_VERSION} "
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
                fit_text(left + "  " + right, box.rect.width),
                self.theme.text.muted,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None


class SplashScene(Component):
    """Particle assembly, remixable effect acts and the pixel wordmark."""

    name = "splash"

    def __init__(self, theme: Theme, host: SceneHost, *, seed: int | None = 0) -> None:
        self.theme = theme
        self.host = host
        self.name = "splash"
        self._seed = seed
        self._epoch = 0 if seed is None else seed
        self._phase = 0
        self._remix = 0
        self._pending_remix = 0
        self._remix_at: int | None = None
        self._remix_applied: int | None = None
        self._remix_previous: tuple[str, ...] | None = None
        self._draw_key: tuple[object, ...] | None = None
        self._accent = style_rgb(theme.content.accent, (77, 232, 210))
        self._secondary = style_rgb(theme.content.inline_code, (183, 160, 255))
        self._success = style_rgb(theme.status.success, (139, 234, 154))
        self._danger = style_rgb(theme.status.danger, (255, 107, 139))
        self._muted = style_rgb(theme.text.muted, (138, 168, 181))
        self._faint = style_rgb(theme.text.faint, (82, 108, 124))
        self.node = Node()
        self._canvas = PixelCanvas(
            width=88,
            height=22,
            palette=self._palette("deep", "deep", 0, 1.0),
        )
        self._header = _SplashHeader(theme)
        self._tagline = State("ASSEMBLING THE SIGNAL")
        self._effect = State("")
        mark = Column(
            [
                Align(self._canvas),
                Spacer(height=1),
                Align(Text(self._tagline, style=theme.text.muted, theme=theme)),
                Spacer(height=1),
                Align(Text(self._effect, style=theme.content.accent, theme=theme)),
                Spacer(height=1),
                Align(
                    Text(
                        "enter launch · space remix · any other key skip",
                        style=theme.text.faint,
                        theme=theme,
                    )
                ),
            ]
        )
        self._body = Align(Column([self._header, Align(mark)]))

    def enter(self) -> None:
        self._epoch = random.Random().randrange(2**32) if self._seed is None else self._seed
        self._phase = 0
        self._remix = 0
        self._pending_remix = 0
        self._remix_at = None
        self._remix_applied = None
        self._remix_previous = None
        self._draw_key = None

    def _bag(self, cycle: int) -> list[str]:
        rng = random.Random(self._epoch + self._remix * 1009 + cycle * 97)
        bag: list[str] = list(EFFECTS)
        rng.shuffle(bag)
        if cycle == 0 and self._remix == 0:
            bag.remove("deep")
            bag.insert(0, "deep")
        if cycle > 0:
            previous = self._bag(cycle - 1)
            if bag[0] == previous[-1]:
                bag[0], bag[1] = bag[1], bag[0]
        return bag

    def effects(self, phase: int) -> tuple[str, ...]:
        act = max(0, phase) // ACT_TICKS
        cycle, position = divmod(act, len(EFFECTS))
        main = self._bag(cycle)[position]
        rng = random.Random((self._epoch ^ (act * 0x9E3779B1)) + self._remix * 557)
        choices = {
            "deep": ("wave", "comet"),
            "ion": ("wave", "comet"),
            "phosphor": ("scan", "wave"),
            "gravity": ("wave", "comet"),
            "warp": ("wave", "comet"),
        }
        return main, rng.choice(choices[main])

    def previous_effects(self, phase: int) -> tuple[str, ...]:
        act = max(0, phase) // ACT_TICKS
        if (
            self._remix_previous is not None
            and self._remix_applied is not None
            and act == self._remix_applied // ACT_TICKS
        ):
            return self._remix_previous
        if act == 0:
            return self.effects(phase)
        return self.effects((act - 1) * ACT_TICKS)

    def style_name(self, phase: int) -> str:
        main, auxiliary = self.effects(phase)
        names = {"deep": "DEEP FIELD", "ion": "ION CURRENT", "phosphor": "PHOSPHOR"}
        label = names.get(main, main.upper())
        return f"{label} + {auxiliary.upper()} / 86 STARS"

    def remix(self) -> None:
        self._pending_remix += 1
        if self._remix_at is None:
            self._remix_at = (max(0, self._phase) // ACT_TICKS + 1) * ACT_TICKS
        self._draw_key = None

    def tick(self, phase: int, dt: float) -> None:
        del dt
        self._phase = phase
        if self._remix_at is not None and phase >= self._remix_at:
            self._remix_previous = self.effects(self._remix_at - 1)
            self._remix += self._pending_remix
            self._pending_remix = 0
            self._remix_applied = self._remix_at
            self._remix_at = None
        if self._remix_applied is not None and phase >= self._remix_applied + ACT_TICKS:
            self._remix_previous = None
            self._remix_applied = None
        self._draw_key = None

    def _ramp(self, main: str, phase: int) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        if main == "ion":
            amount = 0.5 + 0.5 * math.sin(phase * 0.012)
            return (
                _mix(self._accent, self._secondary, amount),
                _mix(self._secondary, self._accent, amount),
            )
        if main == "phosphor":
            return self._success, self._accent
        if main == "gravity":
            return self._secondary, self._success
        if main == "warp":
            return self._secondary, self._accent
        return self._accent, self._secondary

    def _palette(self, main: str, previous: str, phase: int, weight: float) -> PixelPalette:
        old_start, old_end = self._ramp(previous, phase)
        new_start, new_end = self._ramp(main, phase)
        start = _mix(old_start, new_start, weight)
        end = _mix(old_end, new_end, weight)
        return PixelPalette(
            slots={
                **{
                    index + 1: (
                        _mix(start, end, index / 11),
                        _mix(start, end, index / 11 * 0.35),
                    )
                    for index in range(12)
                },
                13: ((240, 253, 255), (120, 140, 155)),
                14: (self._danger, _cool(self._danger)),
                15: (self._success, _cool(self._success)),
                16: (self._muted, self._faint),
            }
        )

    def _draw(self) -> None:
        key = (
            self._canvas.width,
            self._canvas.height,
            self._phase,
            self._epoch,
            self._remix,
            self._pending_remix,
        )
        if key == self._draw_key:
            return
        self._draw_key = key
        self._header.showcase_phase = self._phase
        sx, sy = pick_scale(self._canvas.pixel_width, self._canvas.pixel_height)
        act = max(0, self._phase) // ACT_TICKS
        local = max(0, self._phase) % ACT_TICKS
        effects = self.effects(self._phase)
        previous = self.previous_effects(self._phase)
        weight = blend(local) if act else 1.0
        self._canvas.palette = self._palette(effects[0], previous[0], self._phase, weight)
        self._canvas.clear()
        paint_background(self._canvas, effects, previous, self._phase, local, sx, sy)
        paint_wordmark(
            self._canvas,
            self._phase,
            sx,
            sy,
            effects[0],
            previous[0],
            act,
        )
        self._tagline.set(
            "GIVE THE TERMINAL A PULSE" if self._phase >= 90 else "ASSEMBLING THE SIGNAL"
        )
        self._effect.set(
            "REMIX QUEUED / NEXT CONTINUOUS TRANSITION"
            if self._pending_remix
            else self.style_name(self._phase)
        )

    def measure(self, constraints: Constraints) -> Measurement:
        return self._body.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        canvas_width = max(12, min(88, rect.width - 2))
        canvas_height = max(5, rect.height - 8)
        if (self._canvas.width, self._canvas.height) != (canvas_width, canvas_height):
            self._canvas.resize(canvas_width, canvas_height)
            self._draw_key = None
        self._draw()
        child = self._body.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "space":
            self.remix()
            return True
        if event.key == "q":
            self.host.quit()
            return True
        self.host.switch("menu")
        return True

    def on_click(self, pos: Pos) -> bool:
        del pos
        self.host.switch("menu")
        return True


def build_splash(theme: Theme, host: SceneHost) -> Component:
    """Build the opening scene with the shell's deterministic/live seed."""

    return SplashScene(theme, host, seed=host.seed)
