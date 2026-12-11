"""Cell-buffer canvas and pure frame diffing."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol

from ..core import Pos, Rect, Style, visible_width
from ..core.style import NONE
from .surface import Line, Segment, Surface, sanitize_text

if TYPE_CHECKING:
    from ..scene import LayoutBox, LayoutTree, PaintTarget, Scene

__all__ = ["Canvas", "OverlayPainter", "Painter", "Renderer"]


class OverlayPainter(Protocol):
    """Structural overlay painter consumed by the renderer."""

    def paint(self, canvas: PaintTarget, scene: Scene) -> None: ...


def _materialize_row(
    chars: list[str],
    styles: list[Style],
    links: list[str | None],
    actions: list[str | None],
) -> Line:
    segments: list[Segment] = []
    run_text: list[str] = []
    run_style = NONE
    run_link: str | None = None
    run_action: str | None = None
    has_run = False
    for char, style, link, action in zip(chars, styles, links, actions, strict=True):
        if not char:
            if has_run and run_text:
                segments.append(Segment("".join(run_text), run_style, run_link, run_action))
            run_text = []
            has_run = False
            continue
        if (
            has_run
            and (style is run_style or style == run_style)
            and link == run_link
            and action == run_action
        ):
            run_text.append(char)
        else:
            if has_run and run_text:
                segments.append(Segment("".join(run_text), run_style, run_link, run_action))
            run_style = style
            run_link = link
            run_action = action
            run_text = [char]
            has_run = True
    if has_run and run_text:
        segments.append(Segment("".join(run_text), run_style, run_link, run_action))
    return Line(segments) if segments else Line.filled(len(chars))


class Canvas:
    """A clipped mutable cell buffer for one frame.

    The buffer keeps parallel primitive arrays instead of one dataclass per
    cell. Blank rows share immutable defaults, and materialization creates one
    segment per styled run rather than one per cell.
    """

    def __init__(self, width: int, height: int, *, clip: Rect | None = None) -> None:
        if width < 0 or height < 0:
            raise ValueError("canvas dimensions must be non-negative")
        self.width = width
        self.height = height
        self.clip_rect = clip or Rect(width=width, height=height)
        self._chars: list[list[str]] = [[" "] * width for _ in range(height)]
        self._styles: list[list[Style]] = [[NONE] * width for _ in range(height)]
        self._links: list[list[str | None]] = [[None] * width for _ in range(height)]
        self._actions: list[list[str | None]] = [[None] * width for _ in range(height)]

    def clip(self, rect: Rect) -> Canvas:
        """Return a view with a narrower clip and the same buffer."""
        view = object.__new__(Canvas)
        view.width = self.width
        view.height = self.height
        view.clip_rect = self.clip_rect.intersect(rect)
        view._chars = self._chars
        view._styles = self._styles
        view._links = self._links
        view._actions = self._actions
        return view

    def write(
        self,
        pos: Pos,
        text: str,
        style: Style | None = None,
        *,
        link: str | None = None,
        action: str | None = None,
    ) -> None:
        """Write text at ``pos``, dropping glyphs that cross the clip."""
        style = style or NONE
        # Sanitize once per write, not per cell.
        text = sanitize_text(text)
        x, y = pos.x, pos.y
        if y < self.clip_rect.y or y >= self.clip_rect.bottom:
            return
        chars = self._chars[y]
        styles = self._styles[y]
        links = self._links[y]
        actions = self._actions[y]
        left, right = self.clip_rect.x, self.clip_rect.right
        for char in text:
            width = 1 if ord(char) < 0x80 else visible_width(char)
            if width <= 0:
                continue
            if x < left or x + width > right:
                return
            chars[x] = char
            styles[x] = style
            links[x] = link
            actions[x] = action
            for continuation in range(1, width):
                chars[x + continuation] = ""
                styles[x + continuation] = style
                links[x + continuation] = link
                actions[x + continuation] = action
            x += width

    def fill(self, rect: Rect, style: Style | None = None) -> None:
        """Fill the clipped intersection of ``rect``."""
        style = style or NONE
        area = self.clip_rect.intersect(rect)
        width = area.width
        if width <= 0:
            return
        for y in range(area.y, area.bottom):
            self._chars[y][area.x : area.right] = [" "] * width
            self._styles[y][area.x : area.right] = [style] * width
            self._links[y][area.x : area.right] = [None] * width
            self._actions[y][area.x : area.right] = [None] * width

    def surface(self) -> Surface:
        """Materialize the buffer as an immutable surface."""
        lines = [
            _materialize_row(self._chars[y], self._styles[y], self._links[y], self._actions[y])
            for y in range(self.height)
        ]
        return Surface(width=self.width, rows=tuple(lines))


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
