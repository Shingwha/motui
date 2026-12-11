"""Cell-buffer canvas and pure frame diffing."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol

from ..core import Pos, Rect, Style, visible_width
from .surface import Cell, Line, Segment, Surface, fuse

if TYPE_CHECKING:
    from ..scene import LayoutBox, LayoutTree, PaintTarget, Scene

__all__ = ["Canvas", "OverlayPainter", "Painter", "Renderer"]


class OverlayPainter(Protocol):
    """Structural overlay painter consumed by the renderer."""

    def paint(self, canvas: PaintTarget, scene: Scene) -> None: ...


class Canvas:
    """A clipped mutable cell buffer for one frame."""

    def __init__(self, width: int, height: int, *, clip: Rect | None = None) -> None:
        if width < 0 or height < 0:
            raise ValueError("canvas dimensions must be non-negative")
        self.width = width
        self.height = height
        self.clip_rect = clip or Rect(width=width, height=height)
        self._rows: list[list[Cell]] = [[Cell() for _ in range(width)] for _ in range(height)]

    def clip(self, rect: Rect) -> Canvas:
        """Return a view with a narrower clip and the same buffer."""
        view = object.__new__(Canvas)
        view.width = self.width
        view.height = self.height
        view.clip_rect = self.clip_rect.intersect(rect)
        view._rows = self._rows
        return view

    def write(self, pos: Pos, text: str, style: Style | None = None) -> None:
        """Write text at ``pos``, dropping glyphs that cross the clip."""
        style = style or Style()
        x, y = pos.x, pos.y
        for char in text:
            width = visible_width(char)
            if width <= 0:
                continue
            if not self.clip_rect.contains(Pos(x=x, y=y)):
                return
            if x + width > self.clip_rect.right:
                return
            self._rows[y][x] = Cell(char, style)
            for continuation in range(1, width):
                self._rows[y][x + continuation] = Cell("", style)
            x += width

    def fill(self, rect: Rect, style: Style | None = None) -> None:
        """Fill the clipped intersection of ``rect``."""
        style = style or Style()
        area = self.clip_rect.intersect(rect)
        for y in range(area.y, area.bottom):
            for x in range(area.x, area.right):
                self._rows[y][x] = Cell(" ", style)

    def surface(self) -> Surface:
        """Materialize the buffer as an immutable surface."""
        lines: list[Line] = []
        for row in self._rows:
            segments: list[Segment] = []
            for cell in row:
                if not cell.char:
                    continue
                segments.append(Segment(cell.char, cell.style, link=cell.link, action=cell.action))
            lines.append(Line(fuse(segments)))
        return Surface.of(lines, self.width, pad=False)


class Renderer:
    """Paints a retained layout tree into a canvas."""

    def render(
        self,
        tree: LayoutTree,
        width: int,
        height: int,
        *,
        overlays: Iterable[OverlayPainter] = (),
        scene: Scene | None = None,
    ) -> Surface:
        canvas = Canvas(width, height)
        self._paint(tree.root, canvas)
        if overlays:
            if scene is None:
                raise ValueError("overlay rendering requires a scene")
            for overlay in overlays:
                overlay.paint(canvas, scene)
        return canvas.surface()

    def _paint(self, box: LayoutBox, canvas: Canvas) -> None:
        if box.rect.area == 0:
            return
        view = canvas.clip(box.clip_rect)
        box.node.paint(box, view)
        for child in box.children:
            self._paint(child, view)


class Painter:
    """Pure row differ; terminal adapters consume the changed rows."""

    def __init__(self) -> None:
        self._rows: tuple[Line, ...] = ()

    def reset(self) -> None:
        self._rows = ()

    def paint(self, surface: Surface) -> tuple[tuple[int, Line], ...]:
        """Return ``(row_index, line)`` for every changed row."""
        changed: list[tuple[int, Line]] = []
        for index, line in enumerate(surface.rows):
            if index >= len(self._rows) or self._rows[index] != line:
                changed.append((index, line))
        for index in range(len(surface.rows), len(self._rows)):
            changed.append((index, Line()))
        self._rows = tuple(surface.rows)
        return tuple(changed)
