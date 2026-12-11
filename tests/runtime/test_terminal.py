"""MotUI 3 terminal edge, decoder, painter, and run-loop contracts."""

from __future__ import annotations

import asyncio

from motui.components import Text
from motui.core import Event, KeyEvent, MouseEvent, PasteEvent
from motui.runtime import (
    Application,
    HeadlessScreen,
    KeyDecoder,
    TerminalOptions,
    TerminalPainter,
    styled_line,
)


class ScriptedEvents:
    def __init__(self, events: list[Event | None]) -> None:
        self._events = list(events)
        self._index = 0

    async def read(self) -> Event | None:
        if self._index >= len(self._events):
            return None
        event = self._events[self._index]
        self._index += 1
        return event


def test_key_decoder_handles_keys_paste_and_mouse() -> None:
    decoder = KeyDecoder()
    events = decoder.feed(b"a\x1b[200~pasted\x1b[201~\x1b[<0;3;4M")
    assert [type(event) for event in events] == [KeyEvent, PasteEvent, MouseEvent]
    assert events[0].key == "a"
    assert events[1].text == "pasted"
    assert (events[2].x, events[2].y, events[2].kind) == (2, 3, "press")


def test_headless_screen_records_enter_and_leave_bytes() -> None:
    screen = HeadlessScreen(20, 5)
    screen.enter()
    screen.write("hello")
    screen.leave()
    assert "\x1b[?1049h" in screen.output
    assert "hello" in screen.output
    assert "\x1b[?1049l" in screen.output


def test_terminal_painter_writes_only_changed_rows() -> None:
    from motui.render import Line, Surface

    screen = HeadlessScreen(10, 2)
    painter = TerminalPainter(screen, sync=False)
    first = Surface.of([Line.from_text("a"), Line.from_text("b")], 10)
    painter.paint(first)
    first_size = len(screen.output)
    painter.paint(first)
    assert len(screen.output) == first_size
    second = Surface.of([Line.from_text("a"), Line.from_text("c")], 10)
    painter.paint(second)
    assert len(screen.output) > first_size


def test_styled_line_emits_sgr_and_osc8() -> None:
    from motui.core import Style
    from motui.render import Line, Segment

    line = Line([Segment("link", Style(fg="red"), link="https://example.com")])
    rendered = styled_line(line)
    assert "\x1b[31m" in rendered
    assert "\x1b]8;;https://example.com\x1b\\" in rendered


def test_application_run_loop_renders_and_exits_on_eof() -> None:
    screen = HeadlessScreen(30, 6)
    source = ScriptedEvents([KeyEvent("x"), None])
    app = Application(Text("hello"), terminal=TerminalOptions(screen=screen, input=source))
    asyncio.run(app.run_async())
    assert "hello" in screen.output
    assert "\x1b[?1049h" in screen.output
    assert "\x1b[?1049l" in screen.output
