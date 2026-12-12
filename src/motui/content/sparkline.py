"""Compact data plots over cell, half-cell, or braille markers."""

from __future__ import annotations

import math
from collections.abc import Sequence

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
)
from ..core.glyphs import Glyphs
from ..render import Renderer, Surface
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State
from .drawing import DrawingCanvas

__all__ = ["Sparkline"]

_MARKERS = ("cell", "half", "braille")


def _values(value: Sequence[float]) -> tuple[float, ...]:
    return tuple(float(item) for item in value if math.isfinite(float(item)))


class Sparkline:
    """A compact plot of a numeric sequence.

    ``values`` may be a sequence or a ``State[Sequence[float]]``.  Bound
    state changes invalidate measurement and paint automatically; imperative
    callers can use :meth:`set_values`.  ``domain`` fixes the value mapping
    instead of deriving it from the current data.
    """

    def __init__(
        self,
        values: Sequence[float] | State[Sequence[float]] = (),
        *,
        width: int | None = None,
        height: int = 1,
        marker: str = "half",
        domain: Sequence[float] | None = None,
        style: Style | None = None,
        glyphs: Glyphs = GLYPHS,
        theme: Theme | None = None,
    ) -> None:
        self._state: State[Sequence[float]] | None = (
            values if isinstance(values, State) else None
        )
        source = values.get() if isinstance(values, State) else values
        self._values = _values(source)
        self._subscription = (
            self._state.subscribe(self._on_state) if self._state is not None else None
        )
        self._width = None if width is None else max(0, int(width))
        self._height = max(0, int(height))
        self._marker = self._check_marker(marker)
        self._domain = self._check_domain(domain)
        self._style = style
        self._glyphs = glyphs
        self._theme = theme
        self.node = Node()
        self._surface_cache: Surface | None = None
        self._surface_key: tuple[object, ...] | None = None

    @property
    def state(self) -> State[Sequence[float]] | None:
        return self._state

    @property
    def values(self) -> tuple[float, ...]:
        return self._values

    @values.setter
    def values(self, value: Sequence[float]) -> None:
        self.set_values(value)

    def set_values(self, values: Sequence[float]) -> None:
        """Replace the series, updating the bound state when present."""
        resolved = _values(values)
        if self._state is not None:
            self._state.set(resolved)
            return
        if resolved != self._values:
            self._values = resolved
            self.node.mark_dirty()

    def _on_state(self, value: Sequence[float]) -> None:
        self._values = _values(value)
        self.node.mark_dirty()

    @property
    def width(self) -> int | None:
        return self._width

    @width.setter
    def width(self, value: int | None) -> None:
        width = None if value is None else max(0, int(value))
        if width != self._width:
            self._width = width
            self.node.mark_dirty()

    @property
    def height(self) -> int:
        return self._height

    @height.setter
    def height(self, value: int) -> None:
        height = max(0, int(value))
        if height != self._height:
            self._height = height
            self.node.mark_dirty()

    @property
    def marker(self) -> str:
        return self._marker

    @marker.setter
    def marker(self, value: str) -> None:
        marker = self._check_marker(value)
        if marker != self._marker:
            self._marker = marker
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    @property
    def domain(self) -> tuple[float, float] | None:
        return self._domain

    @domain.setter
    def domain(self, value: Sequence[float] | None) -> None:
        domain = self._check_domain(value)
        if domain != self._domain:
            self._domain = domain
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    @property
    def style(self) -> Style | None:
        return self._style

    @style.setter
    def style(self, value: Style | None) -> None:
        if value != self._style:
            self._style = value
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    @property
    def glyphs(self) -> Glyphs:
        return self._glyphs

    @glyphs.setter
    def glyphs(self, value: Glyphs) -> None:
        if value != self._glyphs:
            self._glyphs = value
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    @property
    def theme(self) -> Theme | None:
        return self._theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        if value != self._theme:
            self._theme = value
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    @staticmethod
    def _check_marker(value: str) -> str:
        if value not in _MARKERS:
            raise ValueError(f"marker must be one of {_MARKERS}, got {value!r}")
        return value

    @staticmethod
    def _check_domain(value: Sequence[float] | None) -> tuple[float, float] | None:
        if value is None:
            return None
        if len(value) != 2:
            raise ValueError("value domain must contain exactly two numbers")
        low, high = float(value[0]), float(value[1])
        if not math.isfinite(low) or not math.isfinite(high) or low >= high:
            raise ValueError("value domain must be finite with low < high")
        return low, high

    def _normalized(self) -> list[float]:
        if self._domain is not None:
            low, high = self._domain
        else:
            low, high = min(self._values), max(self._values)
        if high == low:
            return [0.0] * len(self._values)
        return [max(0.0, min(1.0, (value - low) / (high - low))) for value in self._values]

    def measure(self, constraints: Constraints) -> Measurement:
        width = self._width if self._width is not None else len(self._values)
        height = self._height if self._values else 0
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=min(width, constraints.max_width), height=height).constrain(
            constraints
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if not self._values or box.rect.width <= 0 or box.rect.height <= 0:
            return
        width = (
            min(box.rect.width, self._width)
            if self._width is not None
            else box.rect.width
        )
        height = min(self._height, box.rect.height)
        if width <= 0 or height <= 0:
            return
        theme = self._theme or DEFAULT_THEME
        style = self._style or theme.content.accent
        key = (
            width,
            height,
            self._values,
            self._domain,
            self._marker,
            self._glyphs,
            style,
            theme,
        )
        if self._surface_key != key:
            drawing = DrawingCanvas(
                width=width,
                height=height,
                plot_marker=self._marker,
                glyphs=self._glyphs,
                theme=theme,
            )
            drawing.plot(enumerate(self._normalized()), style=style, y_domain=(0.0, 1.0))
            self._surface_cache = drawing.surface()
            self._surface_key = key
        Renderer.blit(self._surface_cache or Surface(), box.rect, canvas, skip_transparent=False)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None

    def __repr__(self) -> str:
        return (
            f"Sparkline({len(self._values)} values, marker={self._marker!r}, "
            f"height={self._height})"
        )
