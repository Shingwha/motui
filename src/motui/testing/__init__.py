"""Headless application helpers and terminal-frame inspection for MotUI 3."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..core import Event, EventSource
from ..runtime import Application, HeadlessScreen, TerminalOptions
from ..scene import Component
from .emulator import Emulator

__all__ = ["Emulator", "HeadlessApp", "ScriptedEvents", "headless_app", "snapshot"]


class ScriptedEvents:
    """Replay a fixed event sequence, then return EOF forever."""

    def __init__(self, events: Iterable[Event | None] = ()) -> None:
        self._events = list(events)
        self._index = 0

    async def read(self) -> Event | None:
        if self._index >= len(self._events):
            return None
        event = self._events[self._index]
        self._index += 1
        return event


@dataclass(slots=True)
class HeadlessApp:
    """One application wired to an in-memory screen and VT emulator."""

    app: Application
    screen: HeadlessScreen
    emulator: Emulator
    _output_offset: int = field(default=0, repr=False)

    def render(self) -> str:
        """Render one frame and return the visible terminal text."""
        if self.emulator.size != self.screen.size:
            self.emulator.resize(*self.screen.size)
        self.app.render_now(self.screen.width, self.screen.height)
        output = self.screen.output
        self.emulator.feed(output[self._output_offset :])
        self._output_offset = len(output)
        return self.emulator.text()

    def dispatch(self, event: Event) -> bool:
        """Dispatch one event, render, and return whether it was consumed."""
        consumed = self.app.dispatch(event)
        self.render()
        return consumed

    def advance(self, dt: float) -> str:
        """Advance virtual time, render, and return the visible terminal text."""
        self.app.session.advance(dt)
        return self.render()

    def text(self) -> str:
        """Return the current visible terminal text."""
        return self.emulator.text()


def headless_app(
    root: Component,
    *,
    width: int = 80,
    height: int = 24,
    script: Iterable[Event | None] = (),
    input: EventSource | None = None,
) -> HeadlessApp:
    """Create an application with a recording screen and scripted input."""
    source = input if input is not None else ScriptedEvents(script)
    screen = HeadlessScreen(width, height)
    app = Application(root, terminal=TerminalOptions(screen=screen, input=source))
    harness = HeadlessApp(app, screen, Emulator(width, height))
    harness.render()
    return harness


def snapshot(
    app: Application | HeadlessApp,
    *,
    width: int | None = None,
    height: int | None = None,
) -> str:
    """Render a deterministic plain-text snapshot without writing terminal bytes."""
    if isinstance(app, HeadlessApp):
        surface = app.app.render_surface(
            app.screen.width if width is None else width,
            app.screen.height if height is None else height,
        )
    else:
        surface = app.render_surface(width, height)
    lines = [row.text.rstrip() for row in surface.rows]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)
