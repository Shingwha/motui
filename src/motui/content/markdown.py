"""A small, dependency-free Markdown renderer."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    WrapMode,
    pair_seat,
    visible_width,
)
from ..core.glyphs import Glyphs
from ..core.style import NONE
from ..render import Line, Segment, action_at, fuse
from ..scene import Hit, LayoutBox, Node, PaintTarget
from .code import Highlighter, default_engine_for_theme

__all__ = ["Markdown"]

_ATX_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_FENCE_RE = re.compile(r"^\s*```")
_INFO_RE = re.compile(r"^\s*`{3,}(.*)$")
_LIST_RE = re.compile(r"^(\s*)(?:([-*+])|(\d+)\.)\s+(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\](?:[ \t]+(.*))?$")
_QUOTE_RE = re.compile(r"^\s*> ?(.*)$")
_BREAK_RE = re.compile(r"^ {0,3}(?:(?:-\s*){3,}|(?:\*\s*){3,})$")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]*)\)")
_DELIM_CELL_RE = re.compile(r"^:?-+:?$")
_ROW_SPLIT_RE = re.compile(r"(?<!\\)\|")
_TODO_ACTION = "todo:"


@dataclass(frozen=True, slots=True)
class _Context:
    theme: Theme
    glyphs: Glyphs
    highlighter: Highlighter
    actions: bool
    wrap: WrapMode


class _IdentityKey:
    """Hash a cache component by identity without requiring it to be hashable."""

    __slots__ = ("value",)

    def __init__(self, value: object) -> None:
        self.value = value

    def __hash__(self) -> int:
        return id(self.value)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _IdentityKey) and self.value is other.value


def _overlay(base: Style, style: Style) -> Style:
    """Colored roles are absolute; attribute-only roles enrich their base."""
    if style.fg is not None or style.bg is not None:
        return style
    return base.merge(style)


def _inline(
    text: str,
    ctx: _Context,
    base: Style = NONE,
    *,
    action: str | None = None,
    link: str | None = None,
) -> list[Segment]:
    out: list[Segment] = []
    literal_from = 0
    pos = 0
    while pos < len(text):
        matched = _match_inline(text, pos, ctx, base, action=action, link=link)
        if matched is None:
            pos += 1
            continue
        end, segments = matched
        if pos > literal_from:
            out.append(Segment(text[literal_from:pos], base, link=link, action=action))
        out.extend(segments)
        pos = end
        literal_from = end
    if literal_from < len(text):
        out.append(Segment(text[literal_from:], base, link=link, action=action))
    return fuse(out)


def _match_inline(
    text: str,
    pos: int,
    ctx: _Context,
    base: Style,
    *,
    action: str | None,
    link: str | None,
) -> tuple[int, list[Segment]] | None:
    char = text[pos]
    if char == "\\" and pos + 1 < len(text) and text[pos + 1] in r"\`*_~[]":
        return pos + 2, [Segment(text[pos + 1], base, link=link, action=action)]
    if char == "`":
        end = text.find("`", pos + 1)
        if end < 0:
            return None
        style = _overlay(base, ctx.theme.content.inline_code)
        return end + 1, [Segment(text[pos + 1 : end], style, link=link, action=action)]
    if char == "[":
        matched = _LINK_RE.match(text, pos)
        if matched is None:
            return None
        url = matched.group(2)
        label = matched.group(1)
        style = _overlay(base, ctx.theme.content.link)
        target = url or link
        label_action = (url or action) if ctx.actions else action
        return matched.end(), _inline(
            label, ctx, style, action=label_action, link=target
        )
    for delimiter, role in (
        ("**", ctx.theme.content.strong),
        ("__", ctx.theme.content.strong),
        ("~~", ctx.theme.content.strike),
    ):
        if not text.startswith(delimiter, pos):
            continue
        end = text.find(delimiter, pos + len(delimiter))
        if end <= pos + len(delimiter):
            continue
        style = _overlay(base, role)
        return end + len(delimiter), _inline(
            text[pos + len(delimiter) : end], ctx, style, action=action, link=link
        )
    if char in "*_":
        if text.startswith(char * 2, pos):
            return None
        end = text.find(char, pos + 1)
        if end <= pos + 1 or char in text[pos + 1 : end]:
            return None
        if pos > 0 and (text[pos - 1].isalnum() or text[pos - 1] == "_"):
            return None
        if end + 1 < len(text) and (text[end + 1].isalnum() or text[end + 1] == "_"):
            return None
        style = _overlay(base, ctx.theme.content.emphasis)
        return end + 1, _inline(
            text[pos + 1 : end], ctx, style, action=action, link=link
        )
    return None


def _wrap_inline(
    text: str, width: int, ctx: _Context, base: Style = NONE
) -> list[Line]:
    line = Line(_inline(text, ctx, base))
    if width <= 0:
        return [Line()]
    return line.reflow(ctx.wrap, width)


def _fit_row(row: Line, width: int, ctx: _Context) -> Line:
    return row if ctx.wrap is WrapMode.OVERFLOW else row.cut_width(width)


def _split_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if "|" not in stripped:
        return None
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [cell.replace("\\|", "|").strip() for cell in _ROW_SPLIT_RE.split(stripped)]


def _table_delimiter(lines: list[str], index: int) -> list[str] | None:
    if index + 1 >= len(lines):
        return None
    header = _split_row(lines[index])
    delimiter = _split_row(lines[index + 1])
    if header is None or delimiter is None or len(header) != len(delimiter):
        return None
    if not all(_DELIM_CELL_RE.fullmatch(cell) for cell in delimiter):
        return None
    return delimiter


def _table_end(lines: list[str], index: int) -> int:
    end = index + 2
    while end < len(lines) and lines[end].strip() and "|" in lines[end]:
        end += 1
    return end


def _block_kind(lines: list[str], index: int) -> str:
    line = lines[index]
    if _FENCE_RE.match(line):
        return "fence"
    if _ATX_RE.match(line):
        return "heading"
    if _table_delimiter(lines, index) is not None:
        return "table"
    if _BREAK_RE.match(line):
        return "break"
    if _QUOTE_RE.match(line):
        return "quote"
    if _LIST_RE.match(line):
        return "list"
    return "paragraph"


def _column_widths(natural: list[int], available: int) -> list[int]:
    if available >= sum(natural):
        return list(natural)
    if available <= 0:
        return [0] * len(natural)
    count = len(natural)
    widths = [1] * count if available >= count else [
        1 if index < available else 0 for index in range(count)
    ]
    remaining = available - sum(widths)
    while remaining > 0:
        progressed = False
        for index, maximum in enumerate(natural):
            if remaining <= 0:
                break
            if widths[index] < maximum:
                widths[index] += 1
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return widths


def _align_cell(line: Line, width: int, alignment: str) -> Line:
    line = line.cut_width(width)
    missing = max(0, width - line.width)
    if alignment == "right":
        left, right = missing, 0
    elif alignment == "center":
        left = missing // 2
        right = missing - left
    else:
        left, right = 0, missing
    segments: list[Segment] = []
    if left:
        segments.append(Segment(" " * left))
    segments.extend(line.segments)
    if right:
        segments.append(Segment(" " * right))
    return Line(segments)


def _render_table(lines: list[str], width: int, ctx: _Context) -> list[Line]:
    header = _split_row(lines[0]) or []
    delimiter = _split_row(lines[1]) or []
    body = [_split_row(raw) or [] for raw in lines[2:]]
    count = len(header)
    if count == 0:
        return []
    alignments = [
        "center"
        if cell.startswith(":") and cell.endswith(":")
        else "right"
        if cell.endswith(":")
        else "left"
        for cell in delimiter
    ]
    rendered: list[list[Line]] = []
    for row_index, cells in enumerate([header, *body]):
        base = (
            ctx.theme.text.base.merge(ctx.theme.content.strong)
            if row_index == 0
            else ctx.theme.text.base
        )
        rendered.append(
            [
                Line(_inline(cells[column] if column < len(cells) else "", ctx, base))
                for column in range(count)
            ]
        )
    natural = [
        max((row[column].width for row in rendered), default=0)
        for column in range(count)
    ]
    separator = ctx.glyphs.separator
    separator_width = visible_width(separator)
    available = max(0, width - separator_width * (count - 1))
    widths = _column_widths(natural, available)
    out: list[Line] = []
    for row in rendered:
        segments: list[Segment] = []
        for column, cell in enumerate(row):
            if column:
                segments.append(Segment(separator, ctx.theme.content.marker))
            alignment = alignments[column] if column < len(alignments) else "left"
            segments.extend(_align_cell(cell, widths[column], alignment).segments)
        out.append(Line(fuse(segments)).cut_width(width))
    return out


def _prefix_segments(
    level: int,
    marker: str,
    ctx: _Context,
    *,
    task: bool = False,
) -> tuple[list[Segment], int]:
    indent = "  " * level
    segments: list[Segment] = []
    if indent:
        segments.append(Segment(indent, ctx.theme.content.marker))
    if marker:
        segments.append(
            Segment(
                marker,
                ctx.theme.content.marker,
                action=_TODO_ACTION if task and ctx.actions else None,
            )
        )
    return segments, visible_width(indent + marker)


def _render_list(lines: list[str], start: int, width: int, ctx: _Context) -> tuple[list[Line], int]:
    first = _LIST_RE.match(lines[start])
    assert first is not None
    base_indent = len(first.group(1))
    items: list[tuple[re.Match[str], list[str]]] = []
    index = start
    while index < len(lines):
        matched = _LIST_RE.match(lines[index])
        if matched is not None and len(matched.group(1)) == base_indent:
            items.append((matched, []))
            index += 1
            continue
        leading = len(lines[index]) - len(lines[index].lstrip(" "))
        if items and lines[index].strip() and leading > base_indent:
            items[-1][1].append(lines[index])
            index += 1
            continue
        break
    out: list[Line] = []
    for matched, continuation in items:
        indent, bullet, number, content = matched.groups()
        level = len(indent) // 2
        source_marker = f"{number}." if number is not None else bullet
        assert source_marker is not None
        task = None if number is not None else _TASK_RE.match(content)
        if task is not None:
            checked = task.group(1) in "xX"
            done, pending = ctx.glyphs.check_on, ctx.glyphs.check_off
            marker = pair_seat(done if checked else pending, pending if checked else done)
            content = task.group(2) or ""
        elif number is not None:
            marker = f"{number}. "
        elif ctx.glyphs.bullets:
            marker = ctx.glyphs.bullets[min(level, len(ctx.glyphs.bullets) - 1)] + " "
        else:
            marker = f"{bullet} "
        prefix, prefix_width = _prefix_segments(
            level, marker, ctx, task=task is not None
        )
        budget = max(1, width - prefix_width)
        body_rows = _wrap_inline(content, budget, ctx, ctx.theme.text.base)
        for row_index, row in enumerate(body_rows):
            lead = prefix if row_index == 0 else [Segment(" " * prefix_width)]
            out.append(_fit_row(Line([*lead, *row.segments]), width, ctx))
        if continuation:
            strip = len(indent) + len(source_marker) + 1
            inner = [
                raw[min(strip, len(raw) - len(raw.lstrip(" "))) :]
                for raw in continuation
            ]
            nested = _render_blocks(inner, budget, ctx, gap=0)
            out.extend(
                _fit_row(
                    Line((Segment(" " * prefix_width), *row.segments)), width, ctx
                )
                for row in nested
            )
    return out, index


def _render_blocks(
    lines: list[str], width: int, ctx: _Context, *, gap: int = 1
) -> list[Line]:
    out: list[Line] = []
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        kind = _block_kind(lines, index)
        block: list[Line]
        if kind == "paragraph":
            end = index + 1
            while (
                end < len(lines)
                and lines[end].strip()
                and _block_kind(lines, end) == "paragraph"
            ):
                end += 1
            text = " ".join(raw.strip() for raw in lines[index:end])
            block = _wrap_inline(text, width, ctx, ctx.theme.text.base)
        elif kind == "heading":
            matched = _ATX_RE.match(lines[index])
            assert matched is not None
            level = len(matched.group(1))
            text = f"{matched.group(1)} {matched.group(2).strip()}"
            block = _wrap_inline(
                text, width, ctx, ctx.theme.content.headings[level - 1]
            )
            end = index + 1
        elif kind == "fence":
            end = index + 1
            while end < len(lines) and not _FENCE_RE.match(lines[end]):
                end += 1
            closed = end < len(lines)
            body_end = end
            if closed:
                end += 1
            info = _INFO_RE.match(lines[index])
            language = info.group(1).split()[0] if info and info.group(1).split() else ""
            code = "\n".join(lines[index + 1 : body_end])
            block = []
            for row in ctx.highlighter.highlight(code, language):
                block.extend(row.reflow(ctx.wrap, width) if width > 0 else [Line()])
        elif kind == "table":
            end = _table_end(lines, index)
            block = _render_table(lines[index:end], width, ctx)
        elif kind == "break":
            block = [Line.from_text(ctx.glyphs.horizontal_rule * width, ctx.theme.chrome.divider)]
            end = index + 1
        elif kind == "quote":
            end = index + 1
            while end < len(lines) and _QUOTE_RE.match(lines[end]):
                end += 1
            inner = [
                matched.group(1) if (matched := _QUOTE_RE.match(raw)) else ""
                for raw in lines[index:end]
            ]
            nested = _render_blocks(inner, max(1, width - 2), ctx, gap=0)
            block = []
            marker = ctx.glyphs.quote + " "
            for row in nested:
                if not row.text.strip():
                    block.append(Line())
                else:
                    lead = Segment(marker, ctx.theme.content.quote)
                    block.append(_fit_row(Line((lead, *row.segments)), width, ctx))
        else:
            block, end = _render_list(lines, index, width, ctx)
        if block:
            if out and gap > 0:
                out.append(Line())
            out.extend(block)
        index = end
    return out


def _stamp_tasks(rows: list[Line]) -> list[Line]:
    ordinal = 0
    out: list[Line] = []
    for row in rows:
        segments: list[Segment] = []
        for segment in row.segments:
            if segment.action == _TODO_ACTION:
                segment = Segment(
                    segment.text,
                    segment.style,
                    link=segment.link,
                    action=f"{_TODO_ACTION}{ordinal}",
                )
                ordinal += 1
            segments.append(segment)
        out.append(Line(segments))
    return out


def _wrap_mode(value: WrapMode | str) -> WrapMode:
    return value if isinstance(value, WrapMode) else WrapMode(value)


class Markdown:
    """Render headings, paragraphs, lists, quotes, tables, and fenced code."""

    def __init__(
        self,
        text: str = "",
        *,
        wrap: WrapMode | str = WrapMode.WORD,
        actions: bool = True,
        on_action: Callable[[str], None] | None = None,
        gap: int = 1,
        highlighter: Highlighter | None = None,
        glyphs: Glyphs = GLYPHS,
        theme: Theme | None = None,
    ) -> None:
        self._text = text
        self._wrap = _wrap_mode(wrap)
        self._actions = bool(actions)
        self._on_action = on_action
        self._gap = max(0, int(gap))
        self._highlighter = highlighter
        self._glyphs = glyphs
        self._theme = theme
        self._cached_key: tuple[object, ...] | None = None
        self._cached_rows: tuple[Line, ...] = ()
        self._rows_cache: dict[tuple[object, ...], tuple[Line, ...]] = {}
        self._retained_width = 0
        self.node = Node()

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        self._text = value
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def wrap(self) -> WrapMode:
        return self._wrap

    @wrap.setter
    def wrap(self, value: WrapMode | str) -> None:
        self._wrap = _wrap_mode(value)
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def actions(self) -> bool:
        return self._actions

    @actions.setter
    def actions(self, value: bool) -> None:
        self._actions = bool(value)
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def gap(self) -> int:
        return self._gap

    @gap.setter
    def gap(self, value: int) -> None:
        self._gap = max(0, int(value))
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def highlighter(self) -> Highlighter | None:
        return self._highlighter

    @highlighter.setter
    def highlighter(self, value: Highlighter | None) -> None:
        self._highlighter = value
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def glyphs(self) -> Glyphs:
        return self._glyphs

    @glyphs.setter
    def glyphs(self, value: Glyphs) -> None:
        self._glyphs = value
        self._cached_key = None
        self.node.mark_dirty()

    @property
    def theme(self) -> Theme | None:
        return self._theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        self._theme = value
        self._cached_key = None
        self.node.mark_dirty()

    def _context(self) -> _Context:
        theme = self._theme or DEFAULT_THEME
        engine = (
            self._highlighter
            if self._highlighter is not None
            else default_engine_for_theme(theme)
        )
        return _Context(theme, self._glyphs, engine, self._actions, self._wrap)

    def _rows(self, width: int) -> tuple[Line, ...]:
        self._retained_width = width
        key = (
            self._text,
            width,
            self._wrap,
            self._actions,
            self._gap,
            self._glyphs,
            self._theme,
            _IdentityKey(self._highlighter),
        )
        if self._cached_key == key:
            return self._cached_rows
        rows = self._rows_cache.get(key)
        if rows is None:
            rows = tuple(
                _stamp_tasks(
                    _render_blocks(self._text.splitlines(), width, self._context(), gap=self._gap)
                )
            )
            if len(self._rows_cache) >= 8:
                self._rows_cache.pop(next(iter(self._rows_cache)))
            self._rows_cache[key] = rows
        self._cached_rows = rows
        self._cached_key = key
        return self._cached_rows

    def measure(self, constraints: Constraints) -> Measurement:
        rows = self._rows(constraints.max_width)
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
        for y, row in enumerate(self._rows(box.rect.width)[: box.rect.height]):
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

    def on_action(self, action: str) -> bool:
        """Invoke the optional action handler; return whether it was handled."""
        if self._on_action is None:
            return False
        self._on_action(action)
        return True

    def on_click(self, pos: Pos) -> bool:
        """Resolve a local click against the retained rows' action spans."""
        if not self._actions:
            return False
        rows = self._rows(self._retained_width)
        if not 0 <= pos.y < len(rows):
            return False
        hit = action_at(rows[pos.y], pos.x)
        return self.on_action(hit[0]) if hit is not None else False

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not self._actions or not box.rect.contains(pos):
            return None
        row_index = pos.y - box.rect.y
        rows = self._rows(box.rect.width)
        if not 0 <= row_index < len(rows):
            return None
        if action_at(rows[row_index], pos.x - box.rect.x) is None:
            return None
        return Hit(self, box, pos)

    def __repr__(self) -> str:
        return f"Markdown({self._text!r})"
