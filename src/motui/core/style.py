"""Pure style values: colors, attributes, merging, and palette quantization.

This module contains no terminal escape construction. Rendering code turns a
``Style`` into bytes for a concrete color capability.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "COLOR_NAMES",
    "NONE",
    "Color",
    "ColorMode",
    "Style",
    "quantize",
]

COLOR_NAMES = frozenset(
    {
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
    }
)

ColorMode = Literal["truecolor", "256", "16", "none"]
ColorValue = str | tuple[int, int, int]

_HEX_RE = re.compile(r"^#([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$")
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)
_GRAY_STEPS = 24
_XTERM16_RGB: tuple[tuple[int, int, int], ...] = (
    (0, 0, 0),
    (205, 0, 0),
    (0, 205, 0),
    (205, 205, 0),
    (0, 0, 238),
    (205, 0, 205),
    (0, 205, 205),
    (229, 229, 229),
    (127, 127, 127),
    (255, 0, 0),
    (0, 255, 0),
    (255, 255, 0),
    (92, 92, 255),
    (255, 0, 255),
    (255, 255, 255),
    (255, 255, 255),
)


def _validate_color_value(value: ColorValue) -> None:
    if isinstance(value, tuple):
        if len(value) != 3:
            raise ValueError(f"RGB color must be three integers, got {value!r}")
        if any(not 0 <= part <= 255 for part in value):
            raise ValueError(f"RGB color channels must be in 0..255, got {value!r}")
        return
    if value in COLOR_NAMES or _HEX_RE.match(value):
        return
    raise ValueError(f"unknown color {value!r}")


@dataclass(frozen=True, slots=True)
class Color:
    """A color value with an optional 16-color fallback anchor."""

    value: ColorValue
    ansi: str | None = None

    def __post_init__(self) -> None:
        _validate_color_value(self.value)
        if self.ansi is not None and self.ansi not in COLOR_NAMES:
            raise ValueError(f"unknown ANSI color name {self.ansi!r}")


@dataclass(frozen=True, slots=True)
class Style:
    """An immutable terminal style."""

    fg: Color | ColorValue | None = None
    bg: Color | ColorValue | None = None
    bold: bool = False
    dim: bool = False
    italic: bool = False
    underline: bool = False
    reverse: bool = False
    strike: bool = False

    def __post_init__(self) -> None:
        for value in (self.fg, self.bg):
            if value is not None and not isinstance(value, Color):
                _validate_color_value(value)

    def merge(self, other: Style) -> Style:
        """Return ``other`` layered over this style.

        Merging is on every painted run, so the two identity cases avoid both
        validation and allocation for the overwhelmingly common transparent or
        empty overlay styles.
        """
        if other is NONE or (
            other.fg is None
            and other.bg is None
            and not (
                other.bold
                or other.dim
                or other.italic
                or other.underline
                or other.reverse
                or other.strike
            )
        ):
            return self
        if self is NONE:
            return other
        # Both inputs are already validated frozen values, so the merged value
        # is valid by construction.  Skip re-running colour validation here.
        merged = object.__new__(Style)
        object.__setattr__(
            merged, "fg", other.fg if other.fg is not None else self.fg
        )
        object.__setattr__(
            merged, "bg", other.bg if other.bg is not None else self.bg
        )
        object.__setattr__(merged, "bold", self.bold or other.bold)
        object.__setattr__(merged, "dim", self.dim or other.dim)
        object.__setattr__(merged, "italic", self.italic or other.italic)
        object.__setattr__(merged, "underline", self.underline or other.underline)
        object.__setattr__(merged, "reverse", self.reverse or other.reverse)
        object.__setattr__(merged, "strike", self.strike or other.strike)
        return merged



def _distance(rgb: tuple[int, int, int], other: tuple[int, int, int]) -> int:
    return sum((a - b) ** 2 for a, b in zip(rgb, other, strict=True))


def _nearest_cube(rgb: tuple[int, int, int]) -> tuple[int, tuple[int, int, int]]:
    levels = tuple(
        min(range(len(_CUBE_LEVELS)), key=lambda i: abs(value - _CUBE_LEVELS[i]))
        for value in rgb
    )
    index = 16 + 36 * levels[0] + 6 * levels[1] + levels[2]
    return index, (  # type: ignore[return-value]
        _CUBE_LEVELS[levels[0]],
        _CUBE_LEVELS[levels[1]],
        _CUBE_LEVELS[levels[2]],
    )


def _nearest_gray(rgb: tuple[int, int, int]) -> tuple[int, tuple[int, int, int]]:
    average = sum(rgb) / 3
    step = max(0, min(_GRAY_STEPS - 1, int((average - 8) / 10 + 0.5)))
    value = 8 + 10 * step
    return 232 + step, (value, value, value)


def quantize(rgb: tuple[int, int, int], mode: ColorMode = "256") -> int:
    """Quantize an RGB color to an xterm palette index."""
    if mode == "none":
        return -1
    if mode == "16":
        return min(
            range(len(_XTERM16_RGB)), key=lambda i: _distance(rgb, _XTERM16_RGB[i])
        )
    cube_index, cube_rgb = _nearest_cube(rgb)
    gray_index, gray_rgb = _nearest_gray(rgb)
    if _distance(rgb, gray_rgb) < _distance(rgb, cube_rgb):
        return gray_index
    return cube_index


NONE = Style()
