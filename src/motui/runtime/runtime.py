"""Application and session runtime for MotUI 3."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from ..core import Event, EventSource, Rect
from ..interaction import (
    CommandRegistry,
    DragController,
    EventRouter,
    FocusManager,
    KeyContextStack,
    OverlayStack,
    Pointer,
)
from ..render import Painter, Renderer, Surface
from ..scene import Component, Scene

__all__ = ["Application", "Session", "TerminalOptions"]


class Terminal(Protocol):
    """Narrow terminal edge used by the runtime."""

    @property
    def width(self) -> int: ...

    @property
    def height(self) -> int: ...

    async def read_event(self) -> Event | None: ...

    def write(self, text: str) -> None: ...

    def flush(self) -> None: ...


@dataclass(frozen=True, slots=True)
class TerminalOptions:
    """One terminal configuration value."""

    terminal: Terminal | None = None
    input: EventSource | None = None
    throttle: float = 0.03


@dataclass
class Timer:
    """A cancellable deadline-based callback."""

    period: float
    callback: Callable[[], object]
    next_run: float
    cancelled: bool = False

    def cancel(self) -> None:
        self.cancelled = True


class Session:
    """Owns virtual time, timers, dirty state, and the event pump."""

    def __init__(
        self,
        *,
        throttle: float = 0.03,
        clock: Callable[[], float] | None = None,
    ) -> None:
        if throttle <= 0:
            raise ValueError("throttle must be positive")
        self.throttle = throttle
        self._clock = clock or time.monotonic
        self._offset = 0.0
        self._timers: list[Timer] = []
        self._dirty = True
        self._stopped = False

    def clock(self) -> float:
        return self._clock() + self._offset

    def advance(self, dt: float) -> None:
        if dt <= 0:
            return
        target = self.clock() + dt
        while True:
            live = [timer for timer in self._timers if not timer.cancelled]
            if not live:
                break
            timer = min(live, key=lambda held: held.next_run)
            if timer.next_run > target:
                break
            if timer.next_run > self.clock():
                self._offset += timer.next_run - self.clock()
            timer.callback()
            timer.next_run += timer.period
            if timer.next_run <= self.clock():
                timer.next_run = self.clock() + timer.period
            self._timers = [held for held in self._timers if not held.cancelled]
        self._offset += target - self.clock()

    def every(self, period: float, callback: Callable[[], object]) -> Timer:
        if period <= 0:
            raise ValueError("timer period must be positive")
        timer = Timer(period, callback, self.clock() + period)
        self._timers.append(timer)
        return timer

    def request_render(self) -> None:
        self._dirty = True

    @property
    def dirty(self) -> bool:
        return self._dirty

    def mark_painted(self) -> None:
        self._dirty = False

    def stop(self) -> None:
        self._stopped = True

    @property
    def stopped(self) -> bool:
        return self._stopped

    async def run(self, body: Callable[[Session], Awaitable[None]]) -> None:
        await body(self)


class Application:
    """Composes a scene, renderer, interaction router, and session."""

    def __init__(self, root: Component, *, terminal: Terminal | None = None) -> None:
        self.scene = Scene(root)
        self.session = Session()
        self.renderer = Renderer()
        self.painter = Painter()
        self.terminal = terminal
        self.overlays = OverlayStack()
        self.keys = KeyContextStack()
        self.focus = FocusManager()
        self.pointer = Pointer()
        self.drag = DragController()
        self.commands = CommandRegistry()
        self.router = EventRouter(
            overlays=self.overlays,
            keys=self.keys,
            focus=self.focus,
            pointer=self.pointer,
            drag=self.drag,
        )

    def set_root(self, root: Component) -> None:
        self.scene.root = root
        self.scene.tree = None
        self.session.request_render()

    def render_surface(self, width: int | None = None, height: int | None = None) -> Surface:
        """Lay out and render the current scene without writing terminal bytes."""
        width = width if width is not None else (self.terminal.width if self.terminal else 80)
        height = height if height is not None else (self.terminal.height if self.terminal else 24)
        tree = self.scene.layout(Rect(width=width, height=height))
        return self.renderer.render(
            tree,
            width,
            height,
            overlays=self.overlays.opened(),
            scene=self.scene,
        )

    def render_now(self, width: int | None = None, height: int | None = None) -> None:
        surface = self.render_surface(width, height)
        changed = self.painter.paint(surface)
        if self.terminal is not None:
            for row, line in changed:
                self.terminal.write(f"\x1b[{row + 1};1H\x1b[2K{line.text}")
            if changed:
                self.terminal.flush()
        self.session.mark_painted()

    def dispatch(self, event: Event) -> bool:
        consumed = self.router.dispatch(event, commands=self.commands)
        self.session.request_render()
        return consumed
