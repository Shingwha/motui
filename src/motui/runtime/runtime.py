"""Application and session runtime for MotUI 3."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..core import Event, MouseEvent, Pos, Rect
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
from .keys import RawTerminalKeys
from .paint import TerminalPainter
from .screen import MouseMode, TerminalOptions
from .terminal import Terminal

__all__ = ["Application", "Session", "Timer"]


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
    """Owns virtual time, timers, dirty state, and lifecycle."""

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

    def tick(self, now: float) -> None:
        """Run every callback whose deadline is at or before ``now``."""
        for timer in tuple(self._timers):
            if timer.cancelled:
                continue
            if now >= timer.next_run:
                timer.callback()
                timer.next_run += timer.period
                if timer.next_run <= now:
                    timer.next_run = now + timer.period
        self._timers = [timer for timer in self._timers if not timer.cancelled]

    def next_delay(self) -> float | None:
        """Seconds until the next live timer, or ``None`` when none is scheduled."""
        now = self.clock()
        deadlines = [timer.next_run for timer in self._timers if not timer.cancelled]
        return max(0.0, min(deadlines) - now) if deadlines else None

    def advance(self, dt: float) -> None:
        """Move virtual time forward, firing every crossed deadline."""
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
            self.tick(self.clock())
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


class Application:
    """Compose a scene, renderer, interaction router, and terminal session."""

    def __init__(
        self,
        root: Component,
        *,
        terminal: TerminalOptions | None = None,
        throttle: float = 0.03,
    ) -> None:
        self.scene = Scene(root)
        self.session = Session(throttle=throttle)
        self.renderer = Renderer()
        self.painter = Painter()
        self.terminal = Terminal(terminal) if terminal is not None else None
        self._terminal_painter = (
            TerminalPainter(self.terminal.screen, sync=self.terminal.options.sync)
            if self.terminal is not None
            else None
        )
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

    def _size(self) -> tuple[int, int]:
        if self.terminal is None:
            return (80, 24)
        self.terminal.refresh_size()
        return self.terminal.screen.size

    def render_surface(self, width: int | None = None, height: int | None = None) -> Surface:
        """Lay out and render the current scene without writing terminal bytes."""
        default_width, default_height = self._size()
        width = default_width if width is None else width
        height = default_height if height is None else height
        tree = self.scene.layout(Rect(width=width, height=height))
        return self.renderer.render(
            tree,
            width,
            height,
            overlays=self.overlays.opened(),
            scene=self.scene,
        )

    def render_now(self, width: int | None = None, height: int | None = None) -> None:
        """Render one frame immediately."""
        surface = self.render_surface(width, height)
        if self._terminal_painter is not None:
            self._terminal_painter.paint(surface)
        else:
            self.painter.paint(surface)
        self.session.mark_painted()

    def dispatch(self, event: Event) -> bool:
        if isinstance(event, MouseEvent):
            pos = Pos(x=event.x, y=event.y)
            self.pointer.move(pos, self.scene.hit_test(pos))
        consumed = self.router.dispatch(event, commands=self.commands)
        self.session.request_render()
        return consumed

    def every(self, period: float, callback: Callable[[], object]) -> Timer:
        return self.session.every(period, callback)

    def animation(self, hz: float, callback: Callable[[], object]) -> Timer:
        if hz <= 0:
            raise ValueError("animation rate must be positive")
        return self.session.every(1.0 / hz, callback)

    def quit(self) -> None:
        self.session.stop()

    def on_start(self) -> None:
        """Called once after the terminal is entered."""

    def on_stop(self) -> None:
        """Called once before the terminal is left."""

    async def run_async(self) -> None:
        """Run the event loop until EOF or :meth:`quit`."""
        if self.terminal is None:
            self.terminal = Terminal(TerminalOptions())
            self._terminal_painter = TerminalPainter(
                self.terminal.screen,
                sync=self.terminal.options.sync,
            )
        terminal = self.terminal
        source: RawTerminalKeys | None = None
        if terminal.screen.live and terminal.input is None:
            source = RawTerminalKeys(hover=terminal.options.mouse is MouseMode.MOVE)
            source.start()
            terminal.attach(source)
        terminal.enter()
        self._terminal_painter.reset() if self._terminal_painter is not None else None
        read_task: asyncio.Task[Event | None] | None = None
        try:
            self.on_start()
            while not self.session.stopped:
                if self.session.dirty:
                    self.render_now()
                delay = self.session.next_delay()
                if read_task is None:
                    read_task = asyncio.create_task(terminal.read_event())
                if delay is None:
                    event = await read_task
                    read_task = None
                else:
                    done, _pending = await asyncio.wait({read_task}, timeout=delay)
                    if not done:
                        self.session.tick(self.session.clock())
                        continue
                    event = read_task.result()
                    read_task = None
                if event is None:
                    break
                self.dispatch(event)
        finally:
            if read_task is not None:
                read_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await read_task
            self.on_stop()
            if source is not None:
                source.close()
            terminal.leave()

    def run(self) -> None:
        """Synchronous entry point; Ctrl+C exits quietly."""
        with contextlib.suppress(KeyboardInterrupt):
            asyncio.run(self.run_async())
