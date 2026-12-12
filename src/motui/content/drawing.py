"""Explicit-size cell drawing surfaces."""

from __future__ import annotations

import math
from collections.abc import Generator, Iterable
from contextlib import contextmanager

from ..core import (
    GLYPHS,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    cell_spans,
    visible_width,
)
from ..core.glyphs import Border, Glyphs
from ..core.style import NONE
from ..render import Cell, Line, Renderer, Segment, Surface, fuse
from ..render.surface import sanitize_text
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["DrawingCanvas"]

_MARKERS = ("cell", "half", "braille")
_HALF_TOP = "\u2580"
_HALF_BOTTOM = "\u2584"
_HALF_FULL = "\u2588"
_BRAILLE_BASE = 0x2800
_BRAILLE_BITS = ((0x01, 0x02, 0x04, 0x40), (0x08, 0x10, 0x20, 0x80))
_BLANK = Cell()


class DrawingCanvas:
    """A fixed-size mutable cell drawing component.

    ``put`` and ``text`` write whole display cells.  ``plot`` accepts points in
    value space and projects them onto a cell, half-cell, or braille grid;
    larger ``y`` values are drawn higher.  Resizing rebuilds the grid empty,
    while an unchanged resize is a no-op.
    """

    def __init__(
        self,
        *,
        width: int = 0,
        height: int = 0,
        plot_marker: str = "cell",
        glyphs: Glyphs = GLYPHS,
        theme: Theme | None = None,
    ) -> None:
        self._width = max(0, int(width))
        self._height = max(0, int(height))
        self._plot_marker = self._check_marker(plot_marker)
        self._glyphs = glyphs
        self.theme = theme
        self.node = Node()
        self._cells: list[list[Cell]] = []
        self._surface_cache: Surface | None = None
        self._batch_depth = 0
        self._batch_pending = False
        self._batch_geometry = False
        self._reset_storage()

    # -- geometry and configuration ----------------------------------------

    @property
    def width(self) -> int:
        return self._width

    @width.setter
    def width(self, value: int) -> None:
        self.resize(value, self._height)

    @property
    def height(self) -> int:
        return self._height

    @height.setter
    def height(self, value: int) -> None:
        self.resize(self._width, value)

    @property
    def plot_marker(self) -> str:
        return self._plot_marker

    @plot_marker.setter
    def plot_marker(self, value: str) -> None:
        marker = self._check_marker(value)
        if marker != self._plot_marker:
            self._plot_marker = marker
            self._invalidate()

    @property
    def glyphs(self) -> Glyphs:
        return self._glyphs

    @glyphs.setter
    def glyphs(self, value: Glyphs) -> None:
        if value != self._glyphs:
            self._glyphs = value
            self._invalidate()

    @staticmethod
    def _check_marker(value: str) -> str:
        if value not in _MARKERS:
            raise ValueError(f"marker must be one of {_MARKERS}, got {value!r}")
        return value

    def _reset_storage(self) -> None:
        self._cells = [
            [_BLANK] * self._width if self._width else [] for _ in range(self._height)
        ]
        self._surface_cache = None

    def _invalidate(self, *, geometry: bool = False) -> None:
        self._surface_cache = None
        if self._batch_depth:
            self._batch_pending = True
            self._batch_geometry = self._batch_geometry or geometry
            return
        self.node.mark_dirty(measure=geometry, arrange=geometry, paint=True)

    @contextmanager
    def _batch(self) -> Generator[None, None, None]:
        self._batch_depth += 1
        try:
            yield
        finally:
            self._batch_depth -= 1
            if self._batch_depth == 0 and self._batch_pending:
                geometry = self._batch_geometry
                self._batch_pending = False
                self._batch_geometry = False
                self.node.mark_dirty(measure=geometry, arrange=geometry, paint=True)

    def resize(self, width: int, height: int) -> None:
        """Resize the drawing, discarding its ink on a real size change."""
        width, height = max(0, int(width)), max(0, int(height))
        if (width, height) == (self._width, self._height):
            return
        self._width, self._height = width, height
        self._reset_storage()
        self._invalidate(geometry=True)

    def clear(self) -> None:
        """Blank every cell and invalidate layout and paint."""
        self._reset_storage()
        self._invalidate(geometry=True)

    def fill(self, rect: Rect, style: Style | None = None) -> None:
        """Fill a rectangle with one styled blank cell, clipped to the canvas."""
        area = rect.intersect(Rect(width=self._width, height=self._height))
        cell = Cell(" ", style or NONE)
        for y in range(area.y, area.bottom):
            self._cells[y][area.x : area.right] = [cell] * area.width
        self._invalidate()

    # -- cell writes --------------------------------------------------------

    def put(self, x: int, y: int, char: str, style: Style | None = None) -> None:
        """Write one character or grapheme cluster, dropping split wide glyphs."""
        text = sanitize_text(char)
        width = visible_width(text)
        if not text or width <= 0 or not self._inside(x, y, width):
            return
        self._write(x, y, text, width, style or NONE)

    def text(self, x: int, y: int, text: str, style: Style | None = None) -> None:
        """Write text left to right, clipping at the edge without wrapping."""
        text = sanitize_text(text)
        if not text or not 0 <= y < self._height:
            return
        col = x
        previous = 0
        ink = style or NONE
        with self._batch():
            for start, end, width in cell_spans(text):
                if start > previous and col > 0:
                    self._append_combining(col - 1, y, text[previous:start])
                if col < 0:
                    col += width
                    previous = end
                    continue
                if col + width > self._width:
                    break
                self._write(col, y, text[start:end], width, ink)
                col += width
                previous = end
            if previous < len(text) and col > 0:
                self._append_combining(col - 1, y, text[previous:])

    def hline(
        self,
        x: int,
        y: int,
        length: int,
        char: str | None = None,
        style: Style | None = None,
    ) -> None:
        """Draw ``length`` cells to the right from ``(x, y)``."""
        mark = self.glyphs.box.top if char is None else char
        with self._batch():
            for offset in range(max(0, int(length))):
                self.put(x + offset, y, mark, style)

    def vline(
        self,
        x: int,
        y: int,
        length: int,
        char: str | None = None,
        style: Style | None = None,
    ) -> None:
        """Draw ``length`` cells downward from ``(x, y)``."""
        mark = self.glyphs.box.left if char is None else char
        with self._batch():
            for offset in range(max(0, int(length))):
                self.put(x, y + offset, mark, style)

    def box(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        *,
        border: Border | None = None,
        style: Style | None = None,
    ) -> None:
        """Draw a box outline, using the glyph vocabulary unless overridden."""
        if width <= 0 or height <= 0:
            return
        marks = self.glyphs.box if border is None else border
        with self._batch():
            if height == 1:
                for column in range(width):
                    self.put(x + column, y, marks.top, style)
                return
            for column in range(width):
                if width == 1:
                    top, bottom = marks.top, marks.bottom
                elif column == 0:
                    top, bottom = marks.top_left, marks.bottom_left
                elif column == width - 1:
                    top, bottom = marks.top_right, marks.bottom_right
                else:
                    top, bottom = marks.top, marks.bottom
                self.put(x + column, y, top, style)
                self.put(x + column, y + height - 1, bottom, style)
            for row in range(1, height - 1):
                self.put(x, y + row, marks.left, style)
                if width > 1:
                    self.put(x + width - 1, y + row, marks.right, style)

    def blit(self, other: DrawingCanvas, x: int, y: int) -> None:
        """Copy another canvas with its top-left corner at ``(x, y)``."""
        source = (
            [list(row) for row in other._cells] if other is self else other._cells
        )
        with self._batch():
            for source_y, row in enumerate(source):
                for source_x, cell in enumerate(row):
                    if cell.char:
                        self.put(x + source_x, y + source_y, cell.char, cell.style)

    # -- value-space plotting ----------------------------------------------

    def plot(
        self,
        points: Iterable[tuple[float, float]],
        *,
        marker: str | None = None,
        style: Style | None = None,
        y_domain: tuple[float, float] | None = None,
    ) -> None:
        """Plot value-space points onto the selected sub-cell grid.

        Axes normalize independently.  A degenerate axis collapses to its
        first column or bottom row.  ``y_domain`` fixes the vertical mapping
        when the caller already normalized its values.  Half and braille
        plots combine with existing marks; cell plots overwrite with
        ``glyphs.bar_full``.
        """
        mode = self.plot_marker if marker is None else self._check_marker(marker)
        projected = [
            (float(x), float(y))
            for x, y in points
            if math.isfinite(float(x)) and math.isfinite(float(y))
        ]
        if not projected or self._width <= 0 or self._height <= 0:
            return
        columns = self._width * (2 if mode == "braille" else 1)
        rows = self._height * {"cell": 1, "half": 2, "braille": 4}[mode]
        xs = [point[0] for point in projected]
        ys = [point[1] for point in projected]
        min_x, max_x = min(xs), max(xs)
        if y_domain is None:
            min_y, max_y = min(ys), max(ys)
        else:
            min_y, max_y = float(y_domain[0]), float(y_domain[1])
            if (
                not math.isfinite(min_y)
                or not math.isfinite(max_y)
                or min_y > max_y
            ):
                raise ValueError("y_domain must be finite with low <= high")
        ink = style or NONE
        with self._batch():
            for value_x, value_y in projected:
                column = (
                    0
                    if max_x == min_x
                    else round((value_x - min_x) * (columns - 1) / (max_x - min_x))
                )
                row = (
                    rows - 1
                    if max_y == min_y
                    else round((max_y - value_y) * (rows - 1) / (max_y - min_y))
                )
                if mode == "cell":
                    self.put(column, row, self.glyphs.bar_full, ink)
                elif mode == "half":
                    self._mark_half(column, row // 2, row % 2 == 0, ink)
                else:
                    self._mark_braille(
                        column // 2, row // 4, column % 2, row % 4, ink
                    )

    # -- grid internals -----------------------------------------------------

    def _inside(self, x: int, y: int, width: int) -> bool:
        return x >= 0 and 0 <= y < self._height and x + width <= self._width

    def _append_combining(self, x: int, y: int, text: str) -> None:
        if not text or not 0 <= x < self._width or not 0 <= y < self._height:
            return
        cell = self._cells[y][x]
        if not cell.char:
            return
        self._write(x, y, cell.char + text, visible_width(cell.char), cell.style)

    def _blank_wide(self, y: int, x: int) -> None:
        if not 0 <= x < self._width:
            return
        cell = self._cells[y][x]
        if cell.char == "":
            lead = x - 1
            while lead >= 0 and self._cells[y][lead].char == "":
                lead -= 1
            if lead >= 0:
                width = visible_width(self._cells[y][lead].char)
                for column in range(lead, min(self._width, lead + width)):
                    self._cells[y][column] = _BLANK
            return
        width = visible_width(cell.char)
        if width > 1:
            for column in range(x, min(self._width, x + width)):
                self._cells[y][column] = _BLANK

    def _write(self, x: int, y: int, char: str, width: int, style: Style) -> None:
        self._blank_wide(y, x)
        self._cells[y][x] = Cell(char, style)
        for offset in range(1, width):
            self._cells[y][x + offset] = Cell("", style)
        self._invalidate()

    def _mark_half(self, x: int, y: int, top: bool, style: Style) -> None:
        if not 0 <= x < self._width or not 0 <= y < self._height:
            return
        previous = self._cells[y][x].char
        if not previous or visible_width(previous) > 1:
            return
        if top:
            char = _HALF_FULL if previous in (_HALF_BOTTOM, _HALF_FULL) else _HALF_TOP
        else:
            char = _HALF_FULL if previous in (_HALF_TOP, _HALF_FULL) else _HALF_BOTTOM
        self._write(x, y, char, 1, style)

    def _mark_braille(
        self, x: int, y: int, column: int, row: int, style: Style
    ) -> None:
        if not 0 <= x < self._width or not 0 <= y < self._height:
            return
        previous = self._cells[y][x].char
        if not previous or visible_width(previous) > 1:
            return
        bits = ord(previous) - _BRAILLE_BASE if len(previous) == 1 else -1
        if not 0 <= bits <= 0xFF:
            bits = 0
        char = chr(_BRAILLE_BASE + (bits | _BRAILLE_BITS[column][row]))
        self._write(x, y, char, 1, style)

    # -- component protocol -------------------------------------------------

    def surface(self) -> Surface:
        """Return the immutable full-size image, cached until the next write."""
        if self._surface_cache is None:
            rows: list[Line] = []
            for cells in self._cells:
                segments = [
                    Segment(cell.char, cell.style) for cell in cells if cell.char
                ]
                rows.append(Line(fuse(segments)))
            self._surface_cache = Surface(width=self._width, rows=tuple(rows))
        return self._surface_cache

    def measure(self, constraints: Constraints) -> Measurement:
        height = self._height
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(
            width=min(self._width, constraints.max_width),
            height=height,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        Renderer.blit(self.surface(), box.rect, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None

    def __repr__(self) -> str:
        return (
            f"DrawingCanvas({self._width}x{self._height}, "
            f"plot_marker={self._plot_marker!r})"
        )
