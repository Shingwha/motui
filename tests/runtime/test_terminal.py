"""MotUI 3 terminal edge, decoder, painter, and run-loop contracts."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from motui.components import Button, Column, List, Text
from motui.core import Event, KeyEvent, MouseEvent, PasteEvent
from motui.interaction import FocusScope
from motui.runtime import (
    Application,
    HeadlessScreen,
    KeyDecoder,
    RawTerminalKeys,
    TerminalOptions,
    TerminalPainter,
    styled_line,
)
from motui.runtime.win32 import KEY_EVENT, MOUSE_EVENT, console_record_events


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
    events = decoder.feed(b"a\x14\x1b[200~pasted\x1b[201~\x1b[<0;3;4M")
    assert [type(event) for event in events] == [KeyEvent, KeyEvent, PasteEvent, MouseEvent]
    assert events[0].key == "a"
    assert events[1].key == "c-t"
    assert events[2].text == "pasted"
    assert (events[3].x, events[3].y, events[3].kind) == (2, 3, "press")


def test_windows_console_records_map_keys_and_mouse() -> None:
    decoder = KeyDecoder()
    events, bits = console_record_events((KEY_EVENT, 1, 1, 0x41, "a", 0), decoder)
    assert events == [KeyEvent("a", "a")]
    events, bits = console_record_events((KEY_EVENT, 1, 1, 0x54, "\x00", 0x0C), decoder, bits)
    assert events == [KeyEvent("c-t", modifiers=frozenset({"ctrl"}))]
    events, bits = console_record_events((MOUSE_EVENT, 2, 3, 1, 0, 0), decoder, bits, hover=True)
    assert events == [MouseEvent(button="left", x=2, y=3, kind="press")]


def test_windows_key_records_keep_ctrl_alt_and_shift_modifiers() -> None:
    decoder = KeyDecoder()
    events, _bits = console_record_events(
        (KEY_EVENT, 1, 1, 0x28, "\x00", 0x000C | 0x0003 | 0x0010), decoder
    )
    assert events == [KeyEvent("c-a-s-down", modifiers=frozenset({"ctrl", "alt", "shift"}))]
    events, _bits = console_record_events((KEY_EVENT, 1, 1, 0x41, "a", 0x0003), decoder)
    assert events == [KeyEvent("a-a", "a", frozenset({"alt"}))]
    events, _bits = console_record_events((KEY_EVENT, 1, 1, 0x41, "A", 0x0010), decoder)
    assert events == [KeyEvent("s-A", "A", frozenset({"shift"}))]
    events, _bits = console_record_events((KEY_EVENT, 1, 1, 0x54, "\x14", 0x000C | 0x0002), decoder)
    assert events == [KeyEvent("c-a-t", modifiers=frozenset({"ctrl", "alt"}))]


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


def test_terminal_painter_refreshes_action_only_row_metadata() -> None:
    from motui.render import Line, Segment, Surface

    screen = HeadlessScreen(10, 1)
    painter = TerminalPainter(screen, sync=False)
    painter.paint(Surface.of([Line([Segment("a", action="old")])], 10))
    output_size = len(screen.output)
    painter.paint(Surface.of([Line([Segment("a", action="new")])], 10))
    assert painter.rows[0].segments[0].action == "new"
    assert len(screen.output) == output_size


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


def test_raw_key_read_survives_a_caller_timeout_without_losing_the_next_event() -> None:
    source = RawTerminalKeys()
    source._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="motui-test-keys")
    source._closed = False

    async def scenario() -> None:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(source.read(), 0.01)
        source._queue.put(KeyEvent("a"))
        assert await asyncio.wait_for(source.read(), 0.1) == KeyEvent("a")

    try:
        asyncio.run(scenario())
    finally:
        source.close()


def test_application_timer_timeouts_do_not_swallow_key_events() -> None:
    source = RawTerminalKeys()
    source._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="motui-test-keys")
    source._closed = False
    screen = HeadlessScreen(20, 3)
    calls: list[str] = []
    button = Button("Go", on_activate=lambda: (calls.append("go"), app.quit()))
    app = Application(button, terminal=TerminalOptions(screen=screen, input=source))
    app.focus.push(FocusScope([button]))
    app.every(0.005, lambda: None)

    async def scenario() -> None:
        task = asyncio.create_task(app.run_async())
        await asyncio.sleep(0.02)
        source._queue.put(KeyEvent("enter"))
        await asyncio.wait_for(task, 1.0)

    try:
        asyncio.run(scenario())
    finally:
        source.close()
    assert calls == ["go"]


def test_application_routes_keyboard_and_mouse_to_the_focused_component() -> None:
    calls: list[str] = []
    button = Button("Go", on_activate=lambda: calls.append("click"))
    app = Application(button)
    app.focus.push(FocusScope([button]))
    app.render_now(20, 3)
    assert app.dispatch(KeyEvent("enter")) is True
    assert calls == ["click"]
    assert app.dispatch(MouseEvent(button="left", x=1, y=1, kind="press")) is True
    assert calls == ["click"]
    assert app.dispatch(MouseEvent(button="left", x=1, y=1, kind="release")) is True
    assert calls == ["click", "click"]


@pytest.mark.parametrize("with_timer", [False, True])
def test_run_polls_size_and_keeps_pending_read(with_timer: bool) -> None:
    class ResizingScreen(HeadlessScreen):
        def __init__(self) -> None:
            super().__init__(20, 3)
            self.refreshes = 0

        def refresh_size(self) -> None:
            self.refreshes += 1
            if self.refreshes >= 2:
                self.width = 24

    class BlockingEvents:
        def __init__(self) -> None:
            self.started = asyncio.Event()
            self.reads = 0
            self.cancelled = False

        async def read(self):
            self.reads += 1
            self.started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    async def scenario() -> None:
        screen = ResizingScreen()
        source = BlockingEvents()
        app = Application(Text("hello"), terminal=TerminalOptions(screen=screen, input=source))
        if with_timer:
            app.every(60.0, lambda: None)
        task = asyncio.create_task(app.run_async())
        await asyncio.wait_for(source.started.wait(), 1.0)
        await asyncio.sleep(0.35)
        assert screen.size == (24, 3)
        assert screen.refreshes >= 2
        assert source.reads == 1
        assert source.cancelled is False
        app.quit()
        await asyncio.wait_for(task, 1.0)
        assert source.cancelled is True

    asyncio.run(scenario())


def test_terminal_leave_runs_even_when_on_stop_raises() -> None:
    class FailingApplication(Application):
        def on_stop(self) -> None:
            raise RuntimeError("stop failed")

    screen = HeadlessScreen(20, 3)
    source = ScriptedEvents([None])
    app = FailingApplication(Text("hello"), terminal=TerminalOptions(screen=screen, input=source))
    with pytest.raises(RuntimeError, match="stop failed"):
        asyncio.run(app.run_async())
    assert "\x1b[?1049h" in screen.output
    assert "\x1b[?1049l" in screen.output


def test_mouse_coordinates_are_local_to_the_hit_component() -> None:
    calls: list[str] = []
    listing = List(["a", "b"], on_activate=calls.append)
    app = Application(Column([Text("header"), listing]))
    app.render_now(20, 4)
    assert app.dispatch(MouseEvent(button="left", x=1, y=2, kind="press")) is True
    assert calls == []
    assert app.dispatch(MouseEvent(button="left", x=1, y=2, kind="release")) is True
    assert calls == ["b"]
