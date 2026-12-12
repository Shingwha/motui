"""Model-backed unified diff views with context and line-number gutters."""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Theme,
    WrapMode,
)
from ..core.glyphs import Glyphs
from ..render import Line, Segment
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Diff"]

_SAME = "same"
_DELETE = "delete"
_INSERT = "insert"
_HUNK = "hunk"
_ELIDE = "elide"


@dataclass(frozen=True, slots=True)
class _Edit:
    kind: str
    text: str
    before: int | None
    after: int | None


@dataclass(frozen=True, slots=True)
class _Row:
    kind: str
    text: str
    gutter: str | None = None


def _wrap_mode(value: WrapMode | str) -> WrapMode:
    return value if isinstance(value, WrapMode) else WrapMode(value)


def _range(start: int, count: int) -> str:
    """One side of a unified-diff range."""
    return f"{start + 1 if count else start},{count}"


class Diff:
    """A line-level unified diff of two texts.

    ``context`` controls how many unchanged lines surround each change;
    separated hunks are joined by an elision row.  ``line_numbers`` adds the
    relevant side's right-aligned line number and gutter.
    """

    def __init__(
        self,
        before: str,
        after: str,
        *,
        context: int = 3,
        line_numbers: bool = False,
        wrap: WrapMode | str = WrapMode.ELLIPSIS,
        glyphs: Glyphs = GLYPHS,
        theme: Theme | None = None,
    ) -> None:
        if context < 0:
            raise ValueError(f"context must be >= 0, got {context}")
        self._before = before
        self._after = after
        self._context = int(context)
        self._line_numbers = bool(line_numbers)
        self._wrap = _wrap_mode(wrap)
        self._glyphs = glyphs
        self._theme = theme
        self.node = Node()
        self._rows: tuple[_Row, ...] = ()
        self._rendered_key: tuple[object, ...] | None = None
        self._rendered_rows: tuple[Line, ...] = ()
        self._rebuild()

    @property
    def before(self) -> str:
        return self._before

    @before.setter
    def before(self, value: str) -> None:
        self._before = value
        self._rebuild()

    @property
    def after(self) -> str:
        return self._after

    @after.setter
    def after(self, value: str) -> None:
        self._after = value
        self._rebuild()

    @property
    def context(self) -> int:
        return self._context

    @context.setter
    def context(self, value: int) -> None:
        if value < 0:
            raise ValueError(f"context must be >= 0, got {value}")
        self._context = int(value)
        self._rebuild()

    @property
    def line_numbers(self) -> bool:
        return self._line_numbers

    @line_numbers.setter
    def line_numbers(self, value: bool) -> None:
        self._line_numbers = bool(value)
        self._rebuild()

    @property
    def wrap(self) -> WrapMode:
        return self._wrap

    @wrap.setter
    def wrap(self, value: WrapMode | str) -> None:
        self._wrap = _wrap_mode(value)
        self._rendered_key = None
        self.node.mark_dirty()

    @property
    def glyphs(self) -> Glyphs:
        return self._glyphs

    @glyphs.setter
    def glyphs(self, value: Glyphs) -> None:
        self._glyphs = value
        self._rebuild()

    @property
    def theme(self) -> Theme | None:
        return self._theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        self._theme = value
        self._rendered_key = None
        self.node.mark_dirty()

    def _rebuild(self) -> None:
        self._rows = self._build()
        self._rendered_key = None
        self.node.mark_dirty()

    def _build(self) -> tuple[_Row, ...]:
        before = self._before.splitlines()
        after = self._after.splitlines()
        edits: list[_Edit] = []
        matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                edits.extend(
                    _Edit(_SAME, before[index], index + 1, j1 + offset + 1)
                    for offset, index in enumerate(range(i1, i2))
                )
            elif tag == "delete":
                edits.extend(
                    _Edit(_DELETE, before[index], index + 1, None)
                    for index in range(i1, i2)
                )
            elif tag == "insert":
                edits.extend(
                    _Edit(_INSERT, after[index], None, index + 1)
                    for index in range(j1, j2)
                )
            else:
                edits.extend(
                    _Edit(_DELETE, before[index], index + 1, None)
                    for index in range(i1, i2)
                )
                edits.extend(
                    _Edit(_INSERT, after[index], None, index + 1)
                    for index in range(j1, j2)
                )
        regions: list[tuple[int, int]] = []
        index = 0
        while index < len(edits):
            if edits[index].kind == _SAME:
                index += 1
                continue
            start = index
            while index < len(edits) and edits[index].kind != _SAME:
                index += 1
            regions.append((start, index))
        if not regions:
            return ()
        windows: list[tuple[int, int]] = []
        for region_index, (start, stop) in enumerate(regions):
            previous_stop = regions[region_index - 1][1] if region_index else 0
            next_start = (
                regions[region_index + 1][0]
                if region_index + 1 < len(regions)
                else len(edits)
            )
            windows.append(
                (
                    max(previous_stop, start - self._context),
                    min(next_start, stop + self._context),
                )
            )
        hunks: list[tuple[int, int]] = []
        for start, stop in windows:
            if hunks and start <= hunks[-1][1]:
                hunks[-1] = (hunks[-1][0], max(hunks[-1][1], stop))
            else:
                hunks.append((start, stop))
        gutter_width = len(str(max(len(before), len(after), 1)))
        rows: list[_Row] = []
        previous_stop = 0
        cursor = 0
        before_count = 0
        after_count = 0
        for start, stop in hunks:
            if rows:
                skipped = start - previous_stop
                rows.append(
                    _Row(
                        _ELIDE,
                        f"… {skipped} line" + ("" if skipped == 1 else "s"),
                    )
                )
            while cursor < start:
                edit = edits[cursor]
                if edit.before is not None:
                    before_count += 1
                if edit.after is not None:
                    after_count += 1
                cursor += 1
            b_start = before_count
            a_start = after_count
            while cursor < stop:
                edit = edits[cursor]
                if edit.before is not None:
                    before_count += 1
                if edit.after is not None:
                    after_count += 1
                cursor += 1
            window = edits[start:stop]
            b_count = before_count - b_start
            a_count = after_count - a_start
            rows.append(
                _Row(
                    _HUNK,
                    f"@@ -{_range(b_start, b_count)} +{_range(a_start, a_count)} @@",
                )
            )
            for edit in window:
                if edit.kind == _SAME:
                    marker = self._glyphs.diff_context
                    number = edit.before
                elif edit.kind == _DELETE:
                    marker = self._glyphs.diff_remove
                    number = edit.before
                else:
                    marker = self._glyphs.diff_add
                    number = edit.after
                gutter = (
                    f"{number:>{gutter_width}} " if number is not None else None
                )
                text = marker + edit.text if edit.kind == _SAME else f"{marker} {edit.text}"
                rows.append(_Row(edit.kind, text, gutter))
            previous_stop = stop
        return tuple(rows)

    def _render_rows(self, width: int) -> tuple[Line, ...]:
        theme = self._theme or DEFAULT_THEME
        key = (width, self._wrap, theme, self._glyphs, self._line_numbers, self._rows)
        if self._rendered_key == key:
            return self._rendered_rows
        styles = {
            _SAME: theme.text.base,
            _DELETE: theme.status.danger,
            _INSERT: theme.status.success,
            _HUNK: theme.text.muted,
            _ELIDE: theme.text.muted,
        }
        rendered: list[Line] = []
        for row in self._rows:
            segments: list[Segment] = []
            if self._line_numbers and row.gutter is not None:
                segments.append(Segment(row.gutter, theme.text.muted))
            segments.append(Segment(row.text, styles[row.kind]))
            rendered.extend(Line(segments).reflow(self._wrap, width))
        self._rendered_rows = tuple(rendered)
        self._rendered_key = key
        return self._rendered_rows

    def measure(self, constraints: Constraints) -> Measurement:
        rows = self._render_rows(constraints.max_width)
        height = len(rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        width = max((row.width for row in rows), default=0)
        return Measurement(width=min(width, constraints.max_width), height=height).constrain(
            constraints
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for y, row in enumerate(self._render_rows(box.rect.width)[: box.rect.height]):
            x = box.rect.x
            for segment in row.segments:
                if x >= box.rect.right:
                    break
                canvas.write(
                    Pos(x=x, y=box.rect.y + y),
                    segment.text,
                    segment.style,
                    link=segment.link,
                    action=segment.action,
                )
                x += segment.width

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None

    def __repr__(self) -> str:
        return f"Diff({len(self._rows)} rows, context={self._context})"
