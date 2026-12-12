"""Terminal row-diff painter for MotUI 3 surfaces."""

from __future__ import annotations

from ..core.style import NONE
from ..render import Line, Segment, Surface, cut_line
from .ansi import (
    CLEAR_LINE,
    begin_sync_update,
    clear_screen,
    cursor_position,
    end_sync_update,
)
from .render import styled_line
from .screen import Screen

__all__ = ["TerminalPainter"]


def _row_write(index: int, styled: str) -> str:
    return cursor_position(index + 1, 1) + CLEAR_LINE + styled


def _trim_trailing_blanks(line: Line) -> Line:
    """Avoid writing filler that the preceding clear-line already supplies."""
    segments = line.segments
    if not segments:
        return line
    last = segments[-1]
    if (
        last.link is not None
        or last.action is not None
        or last.style != NONE
        or not last.text.endswith(" ")
    ):
        return line
    trimmed = list(segments)
    while trimmed:
        segment = trimmed[-1]
        if segment.link is not None or segment.action is not None or segment.style != NONE:
            break
        text = segment.text.rstrip(" ")
        if text:
            trimmed[-1] = Segment(text, segment.style)
            break
        trimmed.pop()
    return Line(trimmed)


def _same_source(left: Line, right: Line) -> bool:
    """Line equality ignores actions; painter metadata must not."""
    if left is right:
        return True
    if left != right:
        return False
    return all(
        first.action == second.action
        for first, second in zip(left.segments, right.segments, strict=True)
    )


class TerminalPainter:
    """Paint changed rows with one write and one flush per frame."""

    def __init__(self, screen: Screen, *, sync: bool = True) -> None:
        self._screen = screen
        self._sync = sync
        self._rows: list[Line] = []
        self._source_rows: list[Line] = []
        self._width: int | None = None
        self._height: int | None = None
        self._anchor: tuple[int, int] | None = None
        self._anchor_emitted: tuple[int, int] | None = None

    def set_cursor(self, row: int, col: int) -> None:
        self._anchor = (row, col)

    def reset(self) -> None:
        self._rows = []
        self._source_rows = []
        self._width = self._height = None
        self._anchor_emitted = None

    def _clamped_anchor(self, width: int, height: int) -> tuple[int, int] | None:
        if self._anchor is None:
            return None
        row, col = self._anchor
        return (
            max(0, min(row, height - 1)),
            max(0, min(col, width - 1)),
        )

    def paint(self, surface: Surface, *, refresh_size: bool = True) -> None:
        """Paint one surface, writing only rows that changed."""
        if refresh_size:
            self._screen.refresh_size()
        width, height = self._screen.width, self._screen.height
        full = (width, height) != (self._width, self._height)
        source_rows = list(surface.rows[:height])
        if len(source_rows) < height:
            source_rows.extend(Line() for _ in range(height - len(source_rows)))
        rows: list[Line] = []
        changed: list[int] = []
        for index, row in enumerate(source_rows):
            previous_source = self._source_rows[index] if index < len(self._source_rows) else None
            if not full and previous_source is not None and _same_source(previous_source, row):
                rows.append(self._rows[index])
                continue
            prepared = _trim_trailing_blanks(
                cut_line(row, 0, width) if row.width > width else row
            )
            rows.append(prepared)
            previous = self._rows[index] if index < len(self._rows) else None
            if full or previous is None or previous != prepared:
                changed.append(index)

        if self._screen.live:
            mode = self._screen.color_mode
            writes: list[str] = []
            if full:
                writes.append(clear_screen())
                writes.extend(
                    _row_write(index, styled_line(row, mode))
                    for index, row in enumerate(rows)
                )
            else:
                writes.extend(
                    _row_write(index, styled_line(rows[index], mode)) for index in changed
                )
            anchor = self._clamped_anchor(width, height)
            if writes:
                if anchor is not None:
                    writes.append(cursor_position(anchor[0] + 1, anchor[1] + 1))
                self._emit("".join(writes))
                self._anchor_emitted = anchor
            elif anchor is not None and anchor != self._anchor_emitted:
                self._emit(cursor_position(anchor[0] + 1, anchor[1] + 1))
                self._anchor_emitted = anchor

        self._rows = rows
        self._source_rows = source_rows
        self._width = width
        self._height = height

    def _emit(self, payload: str) -> None:
        if not payload:
            return
        if self._sync:
            payload = begin_sync_update() + payload + end_sync_update()
        self._screen.write(payload)
        self._screen.flush()

    @property
    def rows(self) -> list[Line]:
        return list(self._rows)
