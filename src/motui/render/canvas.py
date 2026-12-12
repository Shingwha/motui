"""Cell-buffer canvas and pure frame diffing."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Protocol

from ..core import Pos, Rect, Style, cell_spans, is_single_width_text, visible_width
from ..core.style import NONE
from .surface import Line, Segment, Surface, sanitize_text

if TYPE_CHECKING:
    from ..scene import LayoutBox, LayoutTree, PaintTarget, Scene

__all__ = ["Canvas", "OverlayPainter", "Painter", "Renderer"]

_OPAQUE_SPAN_RE = re.compile(r"[^ ]+")


class OverlayPainter(Protocol):
    """Structural overlay painter consumed by the renderer."""

    def paint(self, canvas: PaintTarget, scene: Scene) -> None: ...


def _materialize_row(
    chars: list[str],
    styles: list[Style],
    links: list[str | None],
    actions: list[str | None],
    base_style: Style = NONE,
    style_cache: dict[int, Style] | None = None,
) -> Line:
    segments: list[Segment] = []
    run_start = 0
    run_style = NONE
    run_link: str | None = None
    run_action: str | None = None
    has_run = False

    def flush(start: int, end: int) -> None:
        if end > start:
            if style_cache is None:
                merged = base_style.merge(run_style)
            else:
                key = id(run_style)
                merged = style_cache.get(key)
                if merged is None:
                    merged = base_style.merge(run_style)
                    style_cache[key] = merged
            segments.append(
                Segment._from_sanitized(  # pyright: ignore[reportPrivateUsage]
                    "".join(chars[start:end]),
                    merged,
                    run_link,
                    run_action,
                )
            )

    for index, (char, style, link, action) in enumerate(
        zip(chars, styles, links, actions, strict=True)
    ):
        if not char:
            if has_run:
                flush(run_start, index)
            has_run = False
            continue
        if (
            has_run
            and (style is run_style or style == run_style)
            and link == run_link
            and action == run_action
        ):
            continue
        if has_run:
            flush(run_start, index)
        run_start = index
        run_style = style
        run_link = link
        run_action = action
        has_run = True
    if has_run:
        flush(run_start, len(chars))
    return Line._from_known_width(segments, len(chars)) if segments else Line.filled(  # pyright: ignore[reportPrivateUsage]
        len(chars), base_style
    )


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
        self._base_style = NONE

    def clip(self, rect: Rect) -> Canvas:
        """Return a view with a narrower clip and the same buffer."""
        clipped = self.clip_rect.intersect(rect)
        if clipped == self.clip_rect:
            return self
        view = object.__new__(Canvas)
        view.width = self.width
        view.height = self.height
        view.clip_rect = clipped
        view._chars = self._chars
        view._styles = self._styles
        view._links = self._links
        view._actions = self._actions
        view._base_style = self._base_style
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
        self._write_sanitized(pos, sanitize_text(text), style, link=link, action=action)

    def _write_sanitized(
        self,
        pos: Pos,
        text: str,
        style: Style | None = None,
        *,
        link: str | None = None,
        action: str | None = None,
    ) -> None:
        """Write trusted text; immutable surfaces have already passed the gate."""
        style = style or NONE
        x, y = pos.x, pos.y
        if y < self.clip_rect.y or y >= self.clip_rect.bottom:
            return
        chars = self._chars[y]
        styles = self._styles[y]
        links = self._links[y]
        actions = self._actions[y]
        left, right = self.clip_rect.x, self.clip_rect.right

        if text.isascii() or is_single_width_text(text):
            start = max(x, left)
            end = min(x + len(text), right)
            if start >= end:
                return
            overwritten = chars[start:end]
            if not any(
                char == ""
                or (not char.isascii() and visible_width(char) > 1)
                for char in overwritten
            ):
                source = text[start - x : end - x]
                chars[start:end] = source
                styles[start:end] = [style] * (end - start)
                links[start:end] = [link] * (end - start)
                actions[start:end] = [action] * (end - start)
                return

        def erase(column: int) -> None:
            chars[column] = " "
            styles[column] = NONE
            links[column] = None
            actions[column] = None

        spans = (
            ((index, index + 1, 1) for index in range(len(text)))
            if text.isascii() or is_single_width_text(text)
            else cell_spans(text)
        )
        for cell_start, cell_end, width in spans:
            if width <= 0:
                continue
            if x + width <= left:
                x += width
                continue
            if x < left:
                # The cluster crosses the left clip edge; drop it whole.
                x += width
                continue
            if x + width > right:
                return
            # Erase any old wide glyph intersected by the new cluster, including
            # a lead whose continuation is the first overwritten column.
            for column in range(x, x + width):
                if chars[column] == "":
                    lead = column
                    while lead > 0 and chars[lead - 1] == "":
                        lead -= 1
                    if lead > 0:
                        lead -= 1  # the non-empty lead before its continuations
                    if lead < left:
                        return  # replacing half a glyph would damage outside the clip
                    old_width = visible_width(chars[lead])
                    if lead + old_width > right:
                        return
                    for old_column in range(max(left, lead), min(right, lead + old_width)):
                        erase(old_column)
                elif not chars[column].isascii():
                    old_width = visible_width(chars[column])
                    if old_width > 1:
                        if column + old_width > right:
                            return
                        for old_column in range(column, min(column + old_width, right)):
                            erase(old_column)
            chars[x] = text[cell_start:cell_end]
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
        """Fill the clipped intersection of ``rect`` without splitting wide cells."""
        style = style or NONE
        area = self.clip_rect.intersect(rect)
        width = area.width
        if width <= 0:
            return
        left, right = self.clip_rect.x, self.clip_rect.right

        def wide_lead(chars: list[str], column: int) -> int | None:
            if chars[column] == "":
                lead = column
                while lead > 0 and chars[lead - 1] == "":
                    lead -= 1
                return max(0, lead - 1)
            if not chars[column].isascii() and visible_width(chars[column]) > 1:
                return column
            return None

        # A clipped fill must not erase half of a glyph that crosses its edge.
        full_width = area.x == left and area.right == right
        if not full_width:
            for y in range(area.y, area.bottom):
                chars = self._chars[y]
                for column in range(area.x, area.right):
                    lead = wide_lead(chars, column)
                    if lead is not None:
                        old_width = visible_width(chars[lead])
                        if lead < left or lead + old_width > right:
                            return

            for y in range(area.y, area.bottom):
                chars = self._chars[y]
                styles = self._styles[y]
                links = self._links[y]
                actions = self._actions[y]
                for column in range(area.x, area.right):
                    lead = wide_lead(chars, column)
                    if lead is None:
                        continue
                    old_width = visible_width(chars[lead])
                    for old_column in range(lead, min(self.width, lead + old_width)):
                        chars[old_column] = " "
                        styles[old_column] = NONE
                        links[old_column] = None
                        actions[old_column] = None
        for y in range(area.y, area.bottom):
            chars = self._chars[y]
            styles = self._styles[y]
            links = self._links[y]
            actions = self._actions[y]
            chars[area.x : area.right] = [" "] * width
            styles[area.x : area.right] = [style] * width
            links[area.x : area.right] = [None] * width
            actions[area.x : area.right] = [None] * width

    def merge_style(self, style: Style) -> None:
        """Merge ``style`` underneath every painted cell without changing glyphs."""

        if style != NONE:
            self._base_style = style.merge(self._base_style)

    def surface(self) -> Surface:
        """Materialize the buffer as an immutable surface."""
        style_cache: dict[int, Style] = {}
        lines = [
            _materialize_row(
                self._chars[y],
                self._styles[y],
                self._links[y],
                self._actions[y],
                self._base_style,
                style_cache,
            )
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
        base_style: Style | None = None,
        overlays: Iterable[OverlayPainter] = (),
        scene: Scene | None = None,
    ) -> Surface:
        canvas = Canvas(width, height)
        self.paint_tree(tree.root, canvas)
        if overlays:
            if scene is None:
                raise ValueError("overlay rendering requires a scene")
            for overlay in overlays:
                overlay.paint(canvas, scene)
        resolved_base = (
            getattr(tree.root.node, "base_style", NONE) if base_style is None else base_style
        )
        canvas.merge_style(resolved_base)
        return canvas.surface()

    def paint_tree(self, box: LayoutBox, canvas: PaintTarget) -> None:
        """Paint one retained box and its descendants exactly once.

        Containers paint only their own chrome; child recursion belongs to the
        renderer. Overlay compositions can call this method for a detached
        panel tree without going through :meth:`render`.
        """
        if box.rect.area == 0:
            return
        view = canvas.clip(box.clip_rect)
        box.node.paint(box, view)
        for child in box.children:
            self.paint_tree(child, view)

    def _paint(self, box: LayoutBox, canvas: Canvas) -> None:
        """Backward-compatible internal alias for :meth:`paint_tree`."""
        self.paint_tree(box, canvas)

    @staticmethod
    def blit(
        surface: Surface,
        rect: Rect,
        canvas: PaintTarget,
        *,
        skip_transparent: bool = True,
    ) -> None:
        """Copy an immutable surface into ``rect`` using the shared row model.

        Content components keep their own cached surfaces; this method owns the
        single clipping/segment-writing rule so those components do not each
        carry a subtly different paint loop.
        """
        if rect.width <= 0 or rect.height <= 0:
            return
        target = canvas.clip(rect)
        write = (
            target._write_sanitized  # pyright: ignore[reportPrivateUsage]
            if isinstance(target, Canvas)
            else target.write
        )
        for y, row in enumerate(surface.rows[: rect.height]):
            x = rect.x
            for segment in row.segments:
                if x >= rect.right:
                    break
                if not skip_transparent or (
                    segment.text.strip(" ")
                    or segment.style != NONE
                    or segment.link is not None
                    or segment.action is not None
                ):
                    if (
                        skip_transparent
                        and segment.style == NONE
                        and segment.link is None
                        and segment.action is None
                        and " " in segment.text
                    ):
                        if segment.text.isascii():
                            for match in _OPAQUE_SPAN_RE.finditer(segment.text):
                                write(
                                    Pos(x=x + match.start(), y=rect.y + y),
                                    match.group(),
                                    segment.style,
                                    link=segment.link,
                                    action=segment.action,
                                )
                        else:
                            used = 0
                            run_start: int | None = None
                            run_end = 0
                            run_x = x
                            for start, end, width in cell_spans(segment.text):
                                cluster = segment.text[start:end]
                                if cluster == " ":
                                    if run_start is not None:
                                        write(
                                            Pos(x=run_x, y=rect.y + y),
                                            segment.text[run_start:run_end],
                                            segment.style,
                                            link=segment.link,
                                            action=segment.action,
                                        )
                                        run_start = None
                                else:
                                    if run_start is None:
                                        run_start = start
                                        run_x = x + used
                                    run_end = end
                                used += width
                            if run_start is not None:
                                write(
                                    Pos(x=run_x, y=rect.y + y),
                                    segment.text[run_start:run_end],
                                    segment.style,
                                    link=segment.link,
                                    action=segment.action,
                                )
                    else:
                        write(
                            Pos(x=x, y=rect.y + y),
                            segment.text,
                            segment.style,
                            link=segment.link,
                            action=segment.action,
                        )
                x += segment.width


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
