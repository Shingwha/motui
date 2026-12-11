"""Application runtime and terminal edge for MotUI 3."""

from .capability import auto_theme, detect_color_mode, terminal_size
from .clipboard import Clipboard, MemoryClipboard, ScreenClipboard
from .decoder import KeyDecoder
from .keys import RawTerminalKeys
from .paint import TerminalPainter
from .render import RESET, sgr_prefix, styled_line
from .runtime import Application, Session, Timer
from .screen import HeadlessScreen, MouseMode, Screen, TerminalOptions, TerminalScreen
from .terminal import Capability, Terminal

__all__ = [
    "RESET",
    "Application",
    "Capability",
    "Clipboard",
    "HeadlessScreen",
    "KeyDecoder",
    "MemoryClipboard",
    "MouseMode",
    "RawTerminalKeys",
    "Screen",
    "ScreenClipboard",
    "Session",
    "Terminal",
    "TerminalOptions",
    "TerminalPainter",
    "TerminalScreen",
    "Timer",
    "auto_theme",
    "detect_color_mode",
    "sgr_prefix",
    "styled_line",
    "terminal_size",
]
