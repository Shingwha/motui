"""Small ANSI terminal adapter used only by the external demo."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys

from motui.core import Event, KeyEvent


class DemoTerminal:
    """A minimal demo terminal implementing the MotUI runtime protocol."""

    def __init__(self) -> None:
        self._old_termios = None
        self._entered = False

    @property
    def width(self) -> int:
        return shutil.get_terminal_size((80, 24)).columns

    @property
    def height(self) -> int:
        return shutil.get_terminal_size((80, 24)).lines

    async def read_event(self) -> Event | None:
        return await asyncio.to_thread(self._read_key)

    def _read_key(self) -> Event | None:
        if os.name == "nt":
            import msvcrt

            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                code = msvcrt.getwch()
                return KeyEvent({"H": "up", "P": "down", "K": "left", "M": "right"}.get(code, ""))
        else:
            ch = sys.stdin.read(1)
            if ch == "\x1b":
                seq = self._read_escape()
                return KeyEvent(
                    {
                        "[A": "up",
                        "[B": "down",
                        "[C": "right",
                        "[D": "left",
                        "[Z": "s-tab",
                        "OP": "f1",
                        "OQ": "f2",
                    }.get(seq, "escape")
                )
        if not ch:
            return None
        if ch == "\x03":
            return KeyEvent("ctrl+c")
        if ch in ("\r", "\n"):
            return KeyEvent("enter")
        if ch == "\t":
            return KeyEvent("tab")
        if ch in ("\x7f", "\b"):
            return KeyEvent("backspace")
        if ch == " ":
            return KeyEvent("space", " ")
        if ord(ch) < 32:
            return KeyEvent(f"c-{chr(ord(ch) + 96)}")
        return KeyEvent(ch, ch)

    def _read_escape(self) -> str:
        if os.name == "nt":
            return ""
        import select

        seq = ""
        for _ in range(4):
            ready, _, _ = select.select([sys.stdin], [], [], 0.03)
            if not ready:
                break
            seq += sys.stdin.read(1)
            if len(seq) >= 2 and seq[-1].isalpha():
                break
        return seq

    def enter(self) -> None:
        if self._entered:
            return
        self._entered = True
        if os.name != "nt" and sys.stdin.isatty():
            import termios
            import tty

            self._old_termios = termios.tcgetattr(sys.stdin.fileno())
            tty.setraw(sys.stdin.fileno())
        self.write("\x1b[?1049h\x1b[?25l")

    def leave(self) -> None:
        if not self._entered:
            return
        self._entered = False
        if self._old_termios is not None:
            import termios

            getattr(termios, "tcsetattr")(  # noqa: B009 - Windows type stubs lack termios
                sys.stdin.fileno(),
                getattr(termios, "TCSADRAIN"),  # noqa: B009 - Windows type stubs lack termios
                self._old_termios,
            )
            self._old_termios = None
        self.write("\x1b[?25h\x1b[?1049l")
        self.flush()

    def write(self, text: str) -> None:
        sys.stdout.write(text)

    def flush(self) -> None:
        sys.stdout.flush()
