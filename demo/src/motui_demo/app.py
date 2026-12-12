"""LIFE ENGINE: a terminal cellular-automata laboratory."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from motui.components import ButtonSpec, Dialog, Text, prompt_dialog
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Style,
    fit_text,
    visible_width,
)
from motui.interaction import FocusScope
from motui.render import Renderer
from motui.runtime import Application
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from .model import (
    HEIGHT,
    PATTERNS,
    RULES,
    WIDTH,
    Grid,
    LifeState,
    Pattern,
    Rule,
    clear_state,
    draw_line,
    random_state,
    set_cell,
    stamp,
    starter_state,
    step,
    update_trail,
)
from .storage import load_project, save_project
from .theme import LIFE_THEME
from .view import render_surface

__all__ = ["EditTool", "LifeEngineApp"]


class EditTool(StrEnum):
    DRAW = "draw"
    ERASE = "erase"


_SPEEDS = (1, 2, 4, 8, 16, 32)
_DENSITIES = (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5)
_KEY_TOOLS = {"d": EditTool.DRAW, "e": EditTool.ERASE}
_RULE_LABELS = ("Conway", "HighLife", "Seeds", "DayNight")
_PATTERN_LABELS = ("Glider", "Pulsar", "Gosper", "Acorn", "Diehard", "R-pento")


@dataclass(frozen=True, slots=True)
class _Snapshot:
    state: LifeState
    trail: Grid
    activity: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _Geometry:
    rect: Rect
    main: Rect
    tools: tuple[Rect, ...]
    actions: tuple[Rect, ...]
    field_frame: Rect
    field: Rect
    side: Rect
    transport: Rect
    status: Rect
    rules: tuple[Rect, ...]
    patterns: tuple[Rect, ...]
    play_rect: Rect
    back_rect: Rect
    forward_rect: Rect
    slower_rect: Rect
    faster_rect: Rect
    zoom: int
    compact: bool
    too_small: bool


def _layout(rect: Rect) -> _Geometry:
    width, height = rect.width, rect.height
    too_small = width < 100 or height < 30
    if too_small:
        empty = Rect()
        return _Geometry(
            rect,
            empty,
            (),
            (),
            empty,
            empty,
            empty,
            empty,
            empty,
            (),
            (),
            empty,
            empty,
            empty,
            empty,
            empty,
            1,
            True,
            True,
        )
    main = Rect(x=0, y=1, width=width, height=height - 3)
    compact = width < 150 or height < 32
    tool_width = 0 if compact else 8
    side_width = 0 if compact else 22
    center = Rect(
        x=tool_width,
        y=main.y,
        width=width - tool_width - side_width,
        height=main.height,
    )
    side = Rect(x=width - side_width, y=main.y, width=side_width, height=main.height)
    zoom = 2 if center.width >= WIDTH * 4 + 2 and main.height >= HEIGHT * 2 + 2 else 1
    frame_width = WIDTH * 2 * zoom + 2
    frame_height = HEIGHT * zoom + 2
    field_frame = Rect(
        x=center.x + max(0, (center.width - frame_width) // 2),
        y=center.y + max(0, (center.height - frame_height) // 2),
        width=frame_width,
        height=frame_height,
    )
    field = Rect(
        x=field_frame.x + 1,
        y=field_frame.y + 1,
        width=WIDTH * 2 * zoom,
        height=HEIGHT * zoom,
    )
    tools = (
        tuple(Rect(x=1, y=3 + index * 3, width=tool_width - 2, height=2) for index in range(2))
        if not compact
        else ()
    )
    actions = (
        tuple(Rect(x=1, y=10 + index * 3, width=tool_width - 2, height=2) for index in range(2))
        if not compact
        else ()
    )
    transport = Rect(x=0, y=height - 2, width=width, height=1)
    status = Rect(x=0, y=height - 1, width=width, height=1)
    rules = (
        tuple(
            Rect(x=side.x + 1, y=side.y + 1 + index, width=side.width - 2, height=1)
            for index in range(len(RULES))
        )
        if not compact
        else ()
    )
    patterns = (
        tuple(
            Rect(
                x=side.x + 1 + column * 10,
                y=side.y + 16 + row,
                width=10,
                height=1,
            )
            for row in range(3)
            for column in range(2)
        )
        if not compact and main.height >= 19
        else ()
    )
    back_rect = Rect(x=2, y=transport.y, width=6, height=1)
    play_rect = Rect(x=10, y=transport.y, width=9, height=1)
    forward_rect = Rect(x=21, y=transport.y, width=6, height=1)
    slower_rect = Rect(x=width - 33, y=transport.y, width=6, height=1)
    faster_rect = Rect(x=width - 15, y=transport.y, width=6, height=1)
    return _Geometry(
        rect,
        main,
        tools,
        actions,
        field_frame,
        field,
        side,
        transport,
        status,
        rules,
        patterns,
        play_rect,
        back_rect,
        forward_rect,
        slower_rect,
        faster_rect,
        zoom,
        compact,
        False,
    )


class LifeEngineApp(Component):
    """Interactive cellular-automata sandbox with rules, patterns and stats."""

    focusable = True

    def __init__(
        self,
        state: LifeState | None = None,
        *,
        rule: Rule | None = None,
        wrap: bool = False,
        autoplay: bool = True,
        speed: int = 8,
    ) -> None:
        if speed not in _SPEEDS:
            raise ValueError(f"speed must be one of {_SPEEDS}")
        self.node = Node(id="life-engine")
        self.focused = False
        self.state = State(state or starter_state())
        self.rule = State(rule or RULES[0])
        self.playing = State(autoplay)
        self.speed = State(speed)
        self.wrap = State(wrap)
        self.show_grid = State(True)
        self.show_trail = State(True)
        self.tool = State(EditTool.DRAW)
        self.pattern = State[Pattern | None](None)
        self.cursor = State[tuple[int, int] | None](None)
        self.status = State("RUNNING" if autoplay else "READY")
        self.activity = State[tuple[int, ...]]((self.state.get().population,))
        self._trail = update_trail(self.state.get())
        self._past: deque[_Snapshot] = deque(maxlen=256)
        self._future: deque[_Snapshot] = deque(maxlen=256)
        self._app: Application | None = None
        self._scope: FocusScope | None = None
        self._dialog: Dialog | None = None
        self._geometry = _layout(Rect(width=100, height=30))
        self._path: Path | None = None
        self._dirty = False
        self._stroke_last: tuple[int, int] | None = None
        self._drawing = False
        self._accumulator = 0.0
        self._seed = 0
        self._density_index = 2
        self.node.bind(self.state, measure=False, arrange=False)
        self.node.bind(self.rule, measure=False, arrange=False)
        self.node.bind(self.playing, measure=False, arrange=False)
        self.node.bind(self.speed, measure=False, arrange=False)
        self.node.bind(self.wrap, measure=False, arrange=False)
        self.node.bind(self.show_grid, measure=False, arrange=False)
        self.node.bind(self.show_trail, measure=False, arrange=False)
        self.node.bind(self.tool, measure=False, arrange=False)
        self.node.bind(self.pattern, measure=False, arrange=False)
        self.node.bind(self.cursor, measure=False, arrange=False)
        self.node.bind(self.status, measure=False, arrange=False)
        self.node.bind(self.activity, measure=False, arrange=False)

    @property
    def base_style(self) -> Style:
        return LIFE_THEME.surfaces.base

    def attach(self, app: Application) -> None:
        if self._app is app:
            return
        self._app = app
        self._scope = FocusScope((self,))
        app.focus.push(self._scope)

    def measure(self, constraints: Constraints) -> Measurement:
        height = constraints.max_height if constraints.max_height is not None else 24
        return Measurement(width=constraints.max_width, height=height).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._geometry = _layout(rect)
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None

    # -- simulation ---------------------------------------------------------

    def _snapshot(self) -> _Snapshot:
        return _Snapshot(self.state.get(), self._trail, self.activity.get())

    def _restore(self, snapshot: _Snapshot) -> None:
        self.state.set(snapshot.state)
        self._trail = snapshot.trail
        self.activity.set(snapshot.activity)

    def _clear_timeline(self) -> None:
        self._past.clear()
        self._future.clear()
        self.activity.set((self.state.get().population,))
        self._accumulator = 0.0

    def _commit_state(self, following: LifeState, message: str) -> None:
        if following == self.state.get():
            return
        self._clear_timeline()
        self.state.set(following)
        self._trail = update_trail(following)
        self._dirty = True
        self.status.set(message)

    def advance(self, count: int = 1) -> None:
        for _ in range(max(0, count)):
            self._past.append(self._snapshot())
            self._future.clear()
            following = step(self.state.get(), self.rule.get(), wrap=self.wrap.get())
            self._trail = update_trail(following, self._trail)
            self.state.set(following)
            self.activity.set((*self.activity.get(), following.population)[-60:])
        if count > 0:
            self.status.set("RUNNING" if self.playing.get() else "PAUSED")

    def step_back(self) -> None:
        if not self._past:
            return
        self.playing.set(False)
        self._future.append(self._snapshot())
        self._restore(self._past.pop())
        self.status.set("STEP BACK")

    def step_forward(self) -> None:
        if self._future:
            self._past.append(self._snapshot())
            self._restore(self._future.pop())
            self.status.set("STEP FORWARD")
        else:
            self.playing.set(False)
            self.advance(1)
            self.status.set("STEP")

    def tick(self, dt: float) -> None:
        if not self.playing.get() or dt <= 0:
            return
        self._accumulator += dt
        interval = 1.0 / self.speed.get()
        steps = 0
        while self._accumulator + 1e-12 >= interval and steps < 4:
            self._accumulator -= interval
            steps += 1
        if steps:
            self.advance(steps)

    def _toggle_play(self) -> None:
        self.playing.set(not self.playing.get())
        self._accumulator = 0.0
        self.status.set("RUNNING" if self.playing.get() else "PAUSED")

    def _cycle_speed(self, delta: int) -> None:
        index = _SPEEDS.index(self.speed.get())
        self.speed.set(_SPEEDS[(index + delta) % len(_SPEEDS)])
        self.status.set(f"SPEED {self.speed.get()}x")

    def _cycle_rule(self, index: int) -> None:
        self.rule.set(RULES[index % len(RULES)])
        self._clear_timeline()
        self.status.set(f"RULE {self.rule.get().code}")

    def _randomize(self) -> None:
        self._seed += 1
        density = _DENSITIES[self._density_index]
        self._commit_state(
            random_state(self._seed * 7919, density),
            f"SEEDED {density:.0%}",
        )

    def _clear(self) -> None:
        self._commit_state(clear_state(self.state.get()), "CLEARED")

    def _cycle_density(self, delta: int) -> None:
        self._density_index = (self._density_index + delta) % len(_DENSITIES)
        self.status.set(f"DENSITY {_DENSITIES[self._density_index]:.0%}")

    # -- pointer editing ----------------------------------------------------

    def _cell_at(self, pos: Pos) -> tuple[int, int] | None:
        rect = self._geometry.field
        if not rect.contains(pos):
            return None
        zoom = self._geometry.zoom
        x = (pos.x - rect.x) // (2 * zoom)
        y = (pos.y - rect.y) // zoom
        if 0 <= x < WIDTH and 0 <= y < HEIGHT:
            return x, y
        return None

    def _update_cursor(self, pos: Pos) -> bool:
        cell = self._cell_at(pos)
        if cell == self.cursor.get():
            return False
        self.cursor.set(cell)
        return True

    def _paint_cell(self, cell: tuple[int, int], alive: bool) -> None:
        self.state.set(set_cell(self.state.get(), *cell, alive=alive))

    def _begin_stroke(self, pos: Pos) -> None:
        cell = self._cell_at(pos)
        if cell is None:
            return
        self.cursor.set(cell)
        selected = self.pattern.get()
        if selected is not None:
            x = cell[0] - selected.width // 2
            y = cell[1] - selected.height // 2
            self._commit_state(stamp(self.state.get(), selected, x, y), f"STAMPED {selected.name}")
            self.pattern.set(None)
            return
        self._drawing = True
        self._stroke_last = cell
        self._clear_timeline()
        self._paint_cell(cell, self.tool.get() is EditTool.DRAW)

    def _finish_stroke(self) -> None:
        if not self._drawing:
            return
        self._drawing = False
        self._stroke_last = None
        self._trail = update_trail(self.state.get())
        self.activity.set((self.state.get().population,))
        self._dirty = True
        self.status.set("EDITED")

    def on_press(self, pos: Pos) -> bool:
        if self._geometry.too_small:
            return True
        geometry = self._geometry
        if geometry.back_rect.contains(pos):
            self.step_back()
            return True
        if geometry.play_rect.contains(pos):
            self._toggle_play()
            return True
        if geometry.forward_rect.contains(pos):
            self.step_forward()
            return True
        if geometry.slower_rect.contains(pos):
            self._cycle_speed(-1)
            return True
        if geometry.faster_rect.contains(pos):
            self._cycle_speed(1)
            return True
        for index, rect in enumerate(geometry.rules):
            if rect.contains(pos):
                self._cycle_rule(index)
                return True
        if geometry.patterns:
            for pattern, rect in zip(self._patterns(), geometry.patterns, strict=True):
                if rect.contains(pos):
                    self.pattern.set(pattern)
                    self.status.set(f"PLACE {pattern.name}")
                    return True
        if geometry.tools:
            for tool, rect in zip((EditTool.DRAW, EditTool.ERASE), geometry.tools, strict=True):
                if rect.contains(pos):
                    self.tool.set(tool)
                    self.pattern.set(None)
                    self.status.set(tool.value.upper())
                    return True
        if geometry.actions:
            for index, rect in enumerate(geometry.actions):
                if rect.contains(pos):
                    if index == 0:
                        self._randomize()
                    else:
                        self._clear()
                    return True
        self._begin_stroke(pos)
        return True

    def on_drag(self, pos: Pos, kind: str) -> bool:
        if kind == "release":
            self._finish_stroke()
            return True
        if self._drawing and self._stroke_last is not None:
            cell = self._cell_at(pos)
            if cell is not None and cell != self._stroke_last:
                self.state.set(
                    draw_line(
                        self.state.get(),
                        *self._stroke_last,
                        *cell,
                        alive=self.tool.get() is EditTool.DRAW,
                    )
                )
                self.cursor.set(cell)
                self._stroke_last = cell
            return True
        self._update_cursor(pos)
        return True

    def on_hover(self, pos: Pos) -> bool:
        return self._update_cursor(pos)

    def on_click(self, pos: Pos) -> bool:
        del pos
        return True

    # -- keyboard -----------------------------------------------------------

    def on_key(self, event: KeyEvent) -> bool:
        if event.kind == "release":
            return False
        key = event.key
        if key == "c-q":
            if self._app is not None:
                self._app.quit()
            return True
        if key == "c-s":
            self._open_save_dialog()
            return True
        if key == "c-o":
            self._open_load_dialog()
            return True
        if key == "space":
            self._toggle_play()
            return True
        if key == "right":
            self.step_forward()
            return True
        if key == "left":
            self.step_back()
            return True
        if key in _KEY_TOOLS:
            tool = _KEY_TOOLS[key]
            self.tool.set(tool)
            self.pattern.set(None)
            self.status.set(f"{tool.value.upper()} TOOL")
            return True
        if key == "r":
            self._randomize()
            return True
        if key == "c":
            self._clear()
            return True
        if key == "w":
            self.wrap.set(not self.wrap.get())
            self.status.set("WRAP ON" if self.wrap.get() else "WRAP OFF")
            return True
        if key == "t":
            self.show_trail.set(not self.show_trail.get())
            self.status.set("TRAIL ON" if self.show_trail.get() else "TRAIL OFF")
            return True
        if key == "g":
            self.show_grid.set(not self.show_grid.get())
            self.status.set("GRID ON" if self.show_grid.get() else "GRID OFF")
            return True
        if key in ("1", "2", "3", "4"):
            self._cycle_rule(int(key) - 1)
            return True
        if key in ("+", "="):
            self._cycle_speed(1)
            return True
        if key in ("-", "_"):
            self._cycle_speed(-1)
            return True
        if key == "[":
            self._cycle_density(-1)
            return True
        if key == "]":
            self._cycle_density(1)
            return True
        if key == "p":
            patterns = self._patterns()
            current = self.pattern.get()
            index = patterns.index(current) if current in patterns else -1
            selected = patterns[(index + 1) % len(patterns)]
            self.pattern.set(selected)
            self.status.set(f"PLACE {selected.name}")
            return True
        selected_pattern = self.pattern.get()
        cursor = self.cursor.get()
        if key == "enter" and selected_pattern is not None and cursor is not None:
            x, y = cursor
            self._commit_state(
                stamp(
                    self.state.get(),
                    selected_pattern,
                    x - selected_pattern.width // 2,
                    y - selected_pattern.height // 2,
                ),
                f"STAMPED {selected_pattern.name}",
            )
            self.pattern.set(None)
            return True
        if key == "escape":
            if self.pattern.get() is not None:
                self.pattern.set(None)
                self.status.set("READY")
            else:
                self.playing.set(False)
                self.status.set("PAUSED")
            return True
        if key in ("f1", "?"):
            self._open_help_dialog()
            return True
        if key == "q":
            if self._app is not None:
                self._app.quit()
            return True
        return False

    # -- files and dialogs --------------------------------------------------

    def save_to(self, path: Path) -> None:
        save_project(path, self.state.get(), self.rule.get(), self.wrap.get())
        self._path = path
        self._dirty = False
        self.status.set(f"SAVED {path.name}")

    def load_from(self, path: Path) -> None:
        state, rule, wrap = load_project(path)
        self.state.set(state)
        self.rule.set(rule)
        self.wrap.set(wrap)
        self._trail = update_trail(state)
        self._clear_timeline()
        self.playing.set(False)
        self._path = path
        self._dirty = False
        self.status.set(f"LOADED {path.name}")

    def _add_dialog(self, dialog: Dialog) -> None:
        if self._app is None:
            return
        self._dialog = dialog
        self._app.overlays.add(dialog)
        dialog.open()

    def _remove_dialog(self) -> None:
        if self._app is not None and self._dialog is not None:
            self._app.overlays.remove(self._dialog)
        self._dialog = None

    def _prompt_path(self, title: str, initial: str, apply: Callable[[Path], None]) -> None:
        if self._app is None:
            return

        def closed(value: str | None) -> None:
            self._remove_dialog()
            if value is None:
                return
            try:
                apply(Path(value).expanduser())
            except (OSError, ValueError) as error:
                self.status.set(f"ERROR {error}")

        self._add_dialog(
            prompt_dialog(
                "Path",
                title=title,
                initial=initial,
                on_result=closed,
                on_invalidate=self._app.session.request_render,
                focus_manager=self._app.focus,
                theme=LIFE_THEME,
            )
        )

    def _open_save_dialog(self) -> None:
        initial = str(self._path) if self._path is not None else "life-engine.json"
        self._prompt_path("LIFE ENGINE / SAVE", initial, self.save_to)

    def _open_load_dialog(self) -> None:
        initial = str(self._path) if self._path is not None else "life-engine.json"
        self._prompt_path("LIFE ENGINE / OPEN", initial, self.load_from)

    def _open_help_dialog(self) -> None:
        text = (
            "D / E       draw / erase\n"
            "Space       play / pause\n"
            "Left/Right  step back / forward\n"
            "R / C       random seed / clear\n"
            "1-4         Conway / HighLife / Seeds / Day & Night\n"
            "W / T / G   wrap edges / trails / grid\n"
            "+ / -       simulation speed\n"
            "[ / ]       random density\n"
            "P / Enter   select / place pattern\n"
            "Ctrl+S/O    save / open JSON\n"
            "F1 / ?      this manual\n"
            "Ctrl+Q      quit"
        )
        self._add_dialog(
            Dialog(
                Text(text, theme=LIFE_THEME),
                title="LIFE ENGINE / FIELD MANUAL",
                buttons=(ButtonSpec("Close", True),),
                on_close=lambda _value: self._remove_dialog(),
                on_invalidate=self._app.session.request_render if self._app is not None else None,
                focus_manager=self._app.focus if self._app is not None else None,
                theme=LIFE_THEME,
            )
        )

    # -- painting -----------------------------------------------------------

    def _patterns(self) -> tuple[Pattern, ...]:
        return PATTERNS

    def _write(
        self,
        canvas: PaintTarget,
        pos: Pos,
        text: str,
        style: Style,
        *,
        width: int | None = None,
    ) -> None:
        if width is not None:
            text = fit_text(text, width)
        if text:
            canvas.write(pos, text, style)

    def _draw_top(self, canvas: PaintTarget) -> None:
        theme = LIFE_THEME
        rect = Rect(width=self._geometry.rect.width, height=1)
        canvas.fill(rect, theme.surfaces.raised)
        self._write(canvas, Pos(x=1, y=0), "LIFE ENGINE", theme.content.accent)
        rule = self.rule.get()
        state = self.state.get()
        rule_label = _RULE_LABELS[RULES.index(rule)]
        label = f"/ {rule_label} {rule.code}   GEN {state.generation:06d}"
        self._write(canvas, Pos(x=13, y=0), label, theme.text.muted)
        run = "RUNNING" if self.playing.get() else "PAUSED"
        self._write(canvas, Pos(x=13 + visible_width(label) + 3, y=0), run, theme.text.base)
        if rect.width >= 90:
            hint = "F1 HELP  ^S SAVE  ^Q QUIT"
            self._write(
                canvas,
                Pos(x=max(1, rect.width - visible_width(hint) - 1), y=0),
                hint,
                theme.text.muted,
            )

    def _draw_tools(self, canvas: PaintTarget) -> None:
        if not self._geometry.tools:
            return
        theme = LIFE_THEME
        rail_width = self._geometry.tools[0].right + 1 if self._geometry.tools else 8
        canvas.fill(
            Rect(y=1, width=rail_width, height=self._geometry.main.height),
            theme.surfaces.base,
        )
        self._write(canvas, Pos(x=1, y=1), "TOOLS", theme.text.muted)
        for tool, key, glyph, rect in zip(
            (EditTool.DRAW, EditTool.ERASE),
            ("D", "E"),
            ("✎", "▧"),
            self._geometry.tools,
            strict=True,
        ):
            selected = self.tool.get() is tool
            style = theme.surfaces.accent.merge(theme.text.inverse) if selected else theme.text.base
            if selected:
                canvas.fill(rect, theme.surfaces.accent)
            self._write(canvas, Pos(x=rect.x, y=rect.y), f"{glyph} {key}", style)
            self._write(canvas, Pos(x=rect.x, y=rect.y + 1), tool.value.upper(), style)
        for label, key, rect in zip(
            ("SEED", "CLEAR"), ("R", "C"), self._geometry.actions, strict=True
        ):
            self._write(canvas, Pos(x=rect.x, y=rect.y), f"⠿ {key}", theme.text.base)
            self._write(canvas, Pos(x=rect.x, y=rect.y + 1), label, theme.text.muted)

    def _draw_field(self, canvas: PaintTarget) -> None:
        theme = LIFE_THEME
        geometry = self._geometry
        frame = geometry.field_frame
        title = f" LIFE FIELD {WIDTH}x{HEIGHT} / {geometry.zoom}x "
        inner = max(0, frame.width - 2)
        left = max(0, (inner - visible_width(title)) // 2)
        right = max(0, inner - visible_width(title) - left)
        self._write(
            canvas,
            frame.origin,
            "┌" + "─" * left + title + "─" * right + "┐",
            theme.borders.base,
        )
        self._write(
            canvas,
            Pos(x=frame.x, y=frame.bottom - 1),
            "└" + "─" * inner + "┘",
            theme.borders.base,
        )
        for y in range(frame.y + 1, frame.bottom - 1):
            self._write(canvas, Pos(x=frame.x, y=y), "│", theme.borders.base)
            self._write(canvas, Pos(x=frame.right - 1, y=y), "│", theme.borders.base)
        surface = render_surface(
            self.state.get(),
            zoom=geometry.zoom,
            show_grid=self.show_grid.get(),
            trail=self._trail if self.show_trail.get() else None,
            cursor=self.cursor.get(),
            selected_pattern=self.pattern.get(),
        )
        Renderer.blit(surface, geometry.field, canvas, skip_transparent=False)

    def _draw_side(self, canvas: PaintTarget) -> None:
        if self._geometry.compact:
            return
        theme = LIFE_THEME
        side = self._geometry.side
        canvas.fill(side, theme.surfaces.raised)
        self._write(canvas, Pos(x=side.x + 1, y=side.y), "RULES", theme.text.muted)
        for rule, label, rect in zip(RULES, _RULE_LABELS, self._geometry.rules, strict=True):
            selected = self.rule.get() is rule
            style = theme.content.accent if selected else theme.text.base
            if selected:
                canvas.fill(rect, theme.surfaces.active)
            self._write(canvas, Pos(x=rect.x, y=rect.y), label, style)
            self._write(
                canvas,
                Pos(x=rect.right - visible_width(rule.code), y=rect.y),
                rule.code,
                theme.text.muted,
            )
        state = self.state.get()
        self._write(canvas, Pos(x=side.x + 1, y=side.y + 6), "POPULATION", theme.text.muted)
        self._write(
            canvas,
            Pos(x=side.x + 1, y=side.y + 7),
            f"{state.population:06d}",
            theme.text.base,
        )
        self._write(
            canvas,
            Pos(x=side.x + 1, y=side.y + 8),
            f"BIRTH +{state.births:04d}  DEATH -{state.deaths:04d}",
            theme.text.muted,
        )
        self._write(
            canvas,
            Pos(x=side.x + 1, y=side.y + 9),
            f"WRAP {'ON ' if self.wrap.get() else 'OFF'}  "
            f"TRAIL {'ON' if self.show_trail.get() else 'OFF'}",
            theme.text.muted,
        )
        self._write(canvas, Pos(x=side.x + 1, y=side.y + 11), "ACTIVITY / 60", theme.text.muted)
        history = self.activity.get()[-20:]
        peak = max(history, default=1) or 1
        blocks = "▁▂▃▄▅▆▇█"
        chart = "".join(blocks[min(7, value * 8 // (peak + 1))] for value in history)
        self._write(canvas, Pos(x=side.x + 1, y=side.y + 12), chart, theme.content.accent)
        self._write(canvas, Pos(x=side.x + 1, y=side.y + 13), f"PEAK {peak:06d}", theme.text.muted)
        if self._geometry.patterns:
            self._write(canvas, Pos(x=side.x + 1, y=side.y + 15), "PATTERNS", theme.text.muted)
            for pattern, label, rect in zip(
                self._patterns(), _PATTERN_LABELS, self._geometry.patterns, strict=True
            ):
                selected = self.pattern.get() is pattern
                style = theme.content.accent if selected else theme.text.base
                if selected:
                    canvas.fill(rect, theme.surfaces.active)
                self._write(canvas, Pos(x=rect.x, y=rect.y), label, style, width=rect.width)

    def _draw_transport(self, canvas: PaintTarget) -> None:
        theme = LIFE_THEME
        geometry = self._geometry
        rect = geometry.transport
        canvas.fill(rect, theme.surfaces.raised)
        self._write(canvas, Pos(x=geometry.back_rect.x, y=rect.y), "◀ BACK", theme.text.base)
        play = "❚❚ PAUSE" if self.playing.get() else "▶ PLAY"
        self._write(canvas, Pos(x=geometry.play_rect.x, y=rect.y), play, theme.content.accent)
        self._write(canvas, Pos(x=geometry.forward_rect.x, y=rect.y), "FWD ▶", theme.text.base)
        self._write(canvas, Pos(x=geometry.slower_rect.x, y=rect.y), "◀ SLOW", theme.text.muted)
        self._write(
            canvas,
            Pos(x=geometry.slower_rect.right + 2, y=rect.y),
            f"{self.speed.get():02d}x",
            theme.text.base,
        )
        self._write(canvas, Pos(x=geometry.faster_rect.x, y=rect.y), "FAST ▶", theme.text.muted)
        if not geometry.compact:
            hint = "D DRAW  E ERASE  R SEED  C CLEAR  W WRAP  T TRAIL  G GRID"
            hint_x = max(
                geometry.forward_rect.right + 2,
                geometry.slower_rect.x - visible_width(hint) - 2,
            )
            self._write(
                canvas,
                Pos(x=hint_x, y=rect.y),
                hint,
                theme.text.muted,
            )

    def _draw_status(self, canvas: PaintTarget) -> None:
        theme = LIFE_THEME
        rect = self._geometry.status
        canvas.fill(rect, theme.surfaces.raised)
        state = self.state.get()
        cursor = self.cursor.get()
        position = f"X{cursor[0]:02d} Y{cursor[1]:02d}" if cursor is not None else "X-- Y--"
        if self._geometry.compact:
            left = f" GEN {state.generation:06d}  POP {state.population:05d}"
        else:
            left = (
                f" GEN {state.generation:06d}  POP {state.population:05d}"
                f"  +{state.births:02d} -{state.deaths:02d}"
            )
        middle = (
            f"{self.rule.get().code}  WRAP {'ON' if self.wrap.get() else 'OFF'}"
            f"  SPEED {self.speed.get():02d}x"
        )
        right = (
            f"{self.tool.get().value.upper()}  {position}  {self.status.get()} "
            if not self._geometry.compact
            else f"{self.tool.get().value.upper()}  {position} "
        )
        self._write(canvas, Pos(x=1, y=rect.y), left, theme.text.base)
        self._write(
            canvas,
            Pos(x=max(1, (rect.width - visible_width(middle)) // 2), y=rect.y),
            middle,
            theme.text.muted,
        )
        self._write(
            canvas,
            Pos(x=max(1, rect.width - visible_width(right) - 1), y=rect.y),
            right,
            theme.text.muted,
        )

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        canvas.fill(box.rect, LIFE_THEME.surfaces.base)
        if self._geometry.too_small:
            self._write(
                canvas,
                Pos(x=1, y=0),
                "LIFE ENGINE needs at least 100x30 terminal cells.",
                LIFE_THEME.text.base,
                width=max(0, box.rect.width - 2),
            )
            return
        self._draw_top(canvas)
        self._draw_tools(canvas)
        self._draw_field(canvas)
        self._draw_side(canvas)
        self._draw_transport(canvas)
        self._draw_status(canvas)
