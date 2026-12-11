"""SGR and OSC 8 rendering for the MotUI 3 row model."""

from __future__ import annotations

import re
from functools import lru_cache

from ..core.style import COLOR_NAMES, Color, ColorMode, Style, quantize
from ..render import Line, Segment
from .ansi import hyperlink_close, hyperlink_open

__all__ = ["RESET", "sgr_prefix", "styled_line"]

RESET = "\x1b[0m"
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$")
_BASE_NAMES = (
    "black",
    "red",
    "green",
    "yellow",
    "blue",
    "magenta",
    "cyan",
    "white",
    "bright_black",
    "bright_red",
    "bright_green",
    "bright_yellow",
    "bright_blue",
    "bright_magenta",
    "bright_cyan",
    "bright_white",
)
_BASE_CODES = {name: 30 + index for index, name in enumerate(_BASE_NAMES[:8])}
_BASE_CODES.update({name: 90 + index for index, name in enumerate(_BASE_NAMES[8:])})


def _rgb(value: Color | str | tuple[int, int, int]) -> tuple[int, int, int] | None:
    if isinstance(value, Color):
        value = value.value
    if isinstance(value, tuple):
        return value
    match = _HEX_RE.match(value)
    if match is None:
        return None
    return tuple(int(part, 16) for part in match.groups())  # type: ignore[return-value]


def _color_code(
    color: Color | str | tuple[int, int, int] | None,
    mode: ColorMode,
    *,
    background: bool,
) -> str | None:
    if color is None or mode == "none":
        return None
    offset = 10 if background else 0
    if isinstance(color, Color):
        if color.value in COLOR_NAMES:
            return str(_BASE_CODES[color.value] + offset)
        if mode == "16" and color.ansi is not None:
            return str(_BASE_CODES[color.ansi] + offset)
        rgb = _rgb(color)
    elif isinstance(color, str) and color in COLOR_NAMES:
        return str(_BASE_CODES[color] + offset)
    else:
        rgb = _rgb(color)
    if rgb is None:
        return None
    if mode == "truecolor":
        return f"{48 if background else 38};2;{rgb[0]};{rgb[1]};{rgb[2]}"
    index = quantize(rgb, mode)
    if mode == "16":
        return str(_BASE_CODES[_BASE_NAMES[index]] + offset)
    return f"{48 if background else 38};5;{index}"


def sgr_prefix(style: Style, mode: ColorMode = "truecolor") -> str:
    """Render ``style`` as an SGR prefix for ``mode``."""
    codes: list[str] = []
    for enabled, code in (
        (style.bold, "1"),
        (style.dim, "2"),
        (style.italic, "3"),
        (style.underline, "4"),
        (style.reverse, "7"),
        (style.strike, "9"),
    ):
        if enabled:
            codes.append(code)
    for color, background in ((style.fg, False), (style.bg, True)):
        code = _color_code(color, mode, background=background)
        if code is not None:
            codes.append(code)
    return f"\x1b[{';'.join(codes)}m" if codes else ""


def _segment_bytes(segment: Segment, prefix: str) -> str:
    if segment.link is None:
        return prefix + segment.text
    return prefix + hyperlink_open(segment.link) + segment.text + hyperlink_close()


@lru_cache(maxsize=4096)
def _styled_line(line: Line, mode: ColorMode) -> str:
    parts: list[str] = []
    for segment in line.segments:
        if not segment.text:
            continue
        if parts:
            parts.append(RESET)
        parts.append(_segment_bytes(segment, sgr_prefix(segment.style, mode)))
    return "".join(parts) + RESET if parts else ""


def styled_line(line: Line, mode: ColorMode = "truecolor") -> str:
    """Render one row with SGR styles and OSC 8 links."""
    return _styled_line(line, mode)
