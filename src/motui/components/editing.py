"""Shared grapheme-aware text editing and editor component behaviour."""

from __future__ import annotations

import contextlib
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Constraints,
    Glyphs,
    KeyEvent,
    Measurement,
    PasteEvent,
    Pos,
    Rect,
    Style,
    Styles,
    Theme,
    fit_text,
    index_bounds_at_columns,
    visible_width,
)
from ..scene import Hit, LayoutBox, Node, PaintTarget
from ..state import State, Subscription

__all__ = ["TextEditModel", "TextEditor", "grapheme_boundaries", "grapheme_spans"]


def grapheme_spans(text: str) -> Iterator[tuple[int, int]]:
    """Yield half-open ``(start, end)`` spans for extended grapheme clusters.

    Indices are ordinary Python string offsets.  The scanner keeps combining
    marks, variation selectors, emoji modifiers, regional-indicator pairs,
    keycaps and ZWJ emoji sequences intact, and treats CRLF as one cluster.
    """
    index = 0
    length = len(text)
    while index < length:
        start = index
        char = text[index]
        index += 1
        if char == "\r" and index < length and text[index] == "\n":
            index += 1
        elif 0x1F1E6 <= ord(char) <= 0x1F1FF and index < length:
            following = text[index]
            if 0x1F1E6 <= ord(following) <= 0x1F1FF:
                index += 1
        while index < length:
            following = text[index]
            code = ord(following)
            if following == "\u200d":
                index += 1
                if index < length:
                    index += 1
                continue
            if (
                unicodedata.category(following).startswith("M")
                or 0xFE00 <= code <= 0xFE0F
                or 0xE0100 <= code <= 0xE01EF
                or 0x1F3FB <= code <= 0x1F3FF
                or 0xE0020 <= code <= 0xE007F
            ):
                index += 1
                continue
            break
        yield start, index


def grapheme_boundaries(text: str) -> tuple[int, ...]:
    """Return every legal caret/selection boundary in ``text``."""
    return (0, *(end for _start, end in grapheme_spans(text)))


def _boundary_at_or_before(text: str, index: int) -> int:
    index = max(0, min(index, len(text)))
    for boundary in reversed(grapheme_boundaries(text)):
        if boundary <= index:
            return boundary
    return 0


@dataclass(frozen=True, slots=True)
class _Snapshot:
    text: str
    caret: int
    anchor: int | None


class TextEditModel:
    """Text, grapheme caret/selection, and undo history over a ``State[str]``.

    Editing methods return whether they changed text.  Caret and selection
    movement is observable through :attr:`caret` and :attr:`selection`; hosts
    repaint after handling input.  External ``State.set`` calls clamp the
    caret to a grapheme boundary without being mistaken for a second edit.
    """

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        history_limit: int = 1000,
    ) -> None:
        if history_limit < 1:
            raise ValueError("history_limit must be positive")
        self.state = state if state is not None else State("")
        self.on_change = on_change
        self._history_limit = history_limit
        self._text = self.state.get()
        self._caret = len(self._text)
        self._anchor: int | None = None
        self._undo: list[_Snapshot] = []
        self._redo: list[_Snapshot] = []
        self._subscription: Subscription = self.state.subscribe(self._on_external)

    def close(self) -> None:
        """Stop synchronizing caret state with the external observable."""
        self._subscription.cancel()

    @property
    def text(self) -> str:
        return self._text

    @property
    def caret(self) -> int:
        return self._caret

    @caret.setter
    def caret(self, index: int) -> None:
        self.set_caret(index)

    @property
    def selection_anchor(self) -> int | None:
        return self._anchor

    @property
    def selection(self) -> tuple[int, int] | None:
        if self._anchor is None or self._anchor == self._caret:
            return None
        return min(self._anchor, self._caret), max(self._anchor, self._caret)

    @property
    def selection_start(self) -> int:
        selection = self.selection
        return selection[0] if selection is not None else self._caret

    @property
    def selection_end(self) -> int:
        selection = self.selection
        return selection[1] if selection is not None else self._caret

    @property
    def has_selection(self) -> bool:
        return self.selection is not None

    @property
    def selected_text(self) -> str:
        selection = self.selection
        return self._text[selection[0] : selection[1]] if selection is not None else ""

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def set_caret(self, index: int, anchor: int | None = None) -> bool:
        caret = _boundary_at_or_before(self._text, index)
        selected_anchor = None if anchor is None else _boundary_at_or_before(self._text, anchor)
        changed = caret != self._caret or selected_anchor != self._anchor
        self._caret = caret
        self._anchor = selected_anchor
        return changed

    def select(self, start: int, end: int) -> bool:
        return self.set_caret(end, start)

    def select_all(self) -> bool:
        return self.set_caret(len(self._text), 0)

    def clear_selection(self) -> bool:
        return self.set_caret(self._caret)

    def insert(self, value: str) -> bool:
        if not value:
            return False
        start, end = self.selection or (self._caret, self._caret)
        text = self._text[:start] + value + self._text[end:]
        return self._commit(text, start + len(value), None)

    def set_text(self, value: str) -> bool:
        if value == self._text:
            return False
        return self._commit(value, len(value), None)

    def delete_range(self, start: int, end: int) -> bool:
        start = _boundary_at_or_before(self._text, start)
        end = _boundary_at_or_before(self._text, end)
        if end < start:
            start, end = end, start
        if start == end:
            return False
        return self._commit(self._text[:start] + self._text[end:], start, None)

    def delete_backward(self) -> bool:
        if self.has_selection:
            start, end = self.selection or (self._caret, self._caret)
            return self._commit(self._text[:start] + self._text[end:], start, None)
        if self._caret == 0:
            return False
        boundaries = grapheme_boundaries(self._text)
        position = boundaries.index(self._caret)
        start = boundaries[position - 1]
        return self._commit(self._text[:start] + self._text[self._caret :], start, None)

    def backspace(self) -> bool:
        return self.delete_backward()

    def delete_forward(self) -> bool:
        if self.has_selection:
            start, end = self.selection or (self._caret, self._caret)
            return self._commit(self._text[:start] + self._text[end:], start, None)
        if self._caret == len(self._text):
            return False
        boundaries = grapheme_boundaries(self._text)
        position = boundaries.index(self._caret)
        end = boundaries[position + 1]
        return self._commit(self._text[: self._caret] + self._text[end:], self._caret, None)

    def delete(self) -> bool:
        return self.delete_forward()

    def move(self, offset: int, *, extend: bool = False) -> bool:
        if offset == 0:
            return self.set_caret(self._caret, self._caret if extend else None)
        if self.has_selection and not extend:
            selection = self.selection
            assert selection is not None
            self._caret = selection[1] if offset > 0 else selection[0]
            self._anchor = None
            return True
        anchor = self._anchor
        if extend and anchor is None:
            anchor = self._caret
        boundaries = grapheme_boundaries(self._text)
        current = boundaries.index(self._caret)
        position = max(0, min(current + offset, len(boundaries) - 1))
        changed = position != current or anchor != self._anchor
        self._caret = boundaries[position]
        self._anchor = anchor
        return changed

    def move_left(self, *, extend: bool = False) -> bool:
        return self.move(-1, extend=extend)

    def move_right(self, *, extend: bool = False) -> bool:
        return self.move(1, extend=extend)

    def line_start(self, index: int | None = None) -> int:
        at = self._caret if index is None else index
        return self._text.rfind("\n", 0, at) + 1

    def line_end(self, index: int | None = None) -> int:
        at = self._caret if index is None else index
        end = self._text.find("\n", at)
        return len(self._text) if end < 0 else end

    def home(self, *, extend: bool = False) -> bool:
        return self._move_to(self.line_start(), extend=extend)

    def end(self, *, extend: bool = False) -> bool:
        return self._move_to(self.line_end(), extend=extend)

    def document_home(self, *, extend: bool = False) -> bool:
        return self._move_to(0, extend=extend)

    def document_end(self, *, extend: bool = False) -> bool:
        return self._move_to(len(self._text), extend=extend)

    def delete_to_line_start(self) -> bool:
        if self.has_selection:
            start, end = self.selection or (self._caret, self._caret)
            return self._commit(self._text[:start] + self._text[end:], start, None)
        start = self.line_start()
        if start == self._caret:
            return False
        return self._commit(self._text[:start] + self._text[self._caret :], start, None)

    def delete_to_line_end(self) -> bool:
        if self.has_selection:
            start, end = self.selection or (self._caret, self._caret)
            return self._commit(self._text[:start] + self._text[end:], start, None)
        end = self.line_end()
        if end == self._caret:
            return False
        return self._commit(self._text[: self._caret] + self._text[end:], self._caret, None)

    def row_column(self, index: int | None = None) -> tuple[int, int]:
        at = self._caret if index is None else index
        row = self._text.count("\n", 0, at)
        return row, at - self.line_start(at)

    def index_at_row_column(self, row: int, column: int) -> int:
        lines = self._text.split("\n")
        if not lines:
            return 0
        row = max(0, min(row, len(lines) - 1))
        start = sum(len(line) + 1 for line in lines[:row])
        return _boundary_at_or_before(self._text, start + max(0, column))

    def undo(self) -> bool:
        if not self._undo:
            return False
        snapshot = self._undo.pop()
        self._redo.append(self._snapshot())
        self._apply(snapshot)
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        snapshot = self._redo.pop()
        self._undo.append(self._snapshot())
        self._apply(snapshot)
        return True

    def _move_to(self, index: int, *, extend: bool) -> bool:
        target = _boundary_at_or_before(self._text, index)
        anchor = self._anchor
        if extend and anchor is None:
            anchor = self._caret
        elif not extend:
            anchor = None
        changed = target != self._caret or anchor != self._anchor
        self._caret = target
        self._anchor = anchor
        return changed

    def _snapshot(self) -> _Snapshot:
        return _Snapshot(self._text, self._caret, self._anchor)

    def _record(self, snapshot: _Snapshot) -> None:
        if self._undo and self._undo[-1] == snapshot:
            return
        self._undo.append(snapshot)
        if len(self._undo) > self._history_limit:
            del self._undo[: len(self._undo) - self._history_limit]

    def _commit(self, text: str, caret: int, anchor: int | None) -> bool:
        if text == self._text:
            self._caret = _boundary_at_or_before(text, caret)
            self._anchor = None if anchor is None else _boundary_at_or_before(text, anchor)
            return False
        self._record(self._snapshot())
        self._redo.clear()
        self._text = text
        self._caret = _boundary_at_or_before(text, caret)
        self._anchor = None if anchor is None else _boundary_at_or_before(text, anchor)
        self.state.set(text)
        if self.on_change is not None:
            self.on_change(text)
        return True

    def _apply(self, snapshot: _Snapshot) -> None:
        changed = snapshot.text != self._text
        self._text = snapshot.text
        self._caret = _boundary_at_or_before(snapshot.text, snapshot.caret)
        self._anchor = (
            None
            if snapshot.anchor is None
            else _boundary_at_or_before(snapshot.text, snapshot.anchor)
        )
        self.state.set(snapshot.text)
        if changed and self.on_change is not None:
            self.on_change(snapshot.text)

    def _on_external(self, value: str) -> None:
        if value == self._text:
            return
        self._record(self._snapshot())
        self._redo.clear()
        self._text = value
        self._caret = _boundary_at_or_before(value, min(self._caret, len(value)))
        self._anchor = None


class TextEditor:
    """Shared keyboard, pointer, viewport, and painting behaviour for editors."""

    focusable = True

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        prompt: str = "",
        secret: bool = False,
        read_only: bool = False,
        placeholder: str = "",
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        self.model = TextEditModel(state, on_change=on_change)
        self.text = self.model.state
        self.on_change = on_change
        self.prompt = prompt
        self.secret = secret
        self.read_only = read_only
        self.placeholder = placeholder
        self.focused = False
        self.hovered = False
        self.pressed = False
        self.glyphs = glyphs or GLYPHS
        self.styles = styles
        self.theme = (theme or DEFAULT_THEME).resolve(styles)
        self.node = Node()
        self._multiline = False
        self._scroll_x = 0
        self._scroll_y = 0
        self._goal_column: int | None = None
        self._box = LayoutBox(self, Rect(), Rect(), Rect())
        self._text_subscription = self.text.subscribe(lambda _value: self.node.mark_dirty())

    def close(self) -> None:
        """Release the editor model's external-state subscription."""
        self.model.close()
        self._text_subscription.cancel()

    def __del__(self) -> None:
        with contextlib.suppress(Exception):
            self.close()

    @property
    def caret(self) -> int:
        return self.model.caret

    @property
    def selection(self) -> tuple[int, int] | None:
        return self.model.selection

    def _surface_style(self) -> Style:
        return self.theme.surfaces.control.merge(
            self.theme.controls.overlay(
                hovered=self.hovered,
                pressed=self.pressed,
                disabled=self.read_only,
            )
        )

    def _style(self) -> Style:
        style = self._surface_style().merge(self.theme.text.base)
        if self.read_only:
            style = style.merge(self.theme.text.disabled)
        return style

    def _prompt_style(self) -> Style:
        style = self._surface_style().merge(self.theme.content.accent)
        if self.read_only:
            style = style.merge(self.theme.text.disabled)
        return style

    def _placeholder_style(self) -> Style:
        style = self._surface_style().merge(self.theme.text.muted)
        if self.read_only:
            style = style.merge(self.theme.text.disabled)
        return style

    def _normalize(self, value: str) -> str:
        return value

    def insert(self, value: str) -> bool:
        if self.read_only:
            return False
        changed = self.model.insert(self._normalize(value))
        if changed:
            self._goal_column = None
            self.node.mark_dirty()
        return changed

    def set_text(self, value: str) -> bool:
        if self.read_only:
            return False
        changed = self.model.set_text(self._normalize(value))
        if changed:
            self._goal_column = None
            self.node.mark_dirty()
        return changed

    def delete_backward(self) -> bool:
        if self.read_only:
            return False
        changed = self.model.delete_backward()
        if changed:
            self._goal_column = None
            self.node.mark_dirty()
        return changed

    def delete_forward(self) -> bool:
        if self.read_only:
            return False
        changed = self.model.delete_forward()
        if changed:
            self._goal_column = None
            self.node.mark_dirty()
        return changed

    def on_key(self, event: KeyEvent) -> bool:
        if event.kind == "release":
            return False
        key = event.key
        modifiers = event.modifiers
        ctrl = "ctrl" in modifiers or key.startswith("c-")
        shift = "shift" in modifiers or key.startswith("s-")
        if key in ("c-a", "c-s-a") or (ctrl and key.lower() == "a"):
            self.model.select_all()
            self._goal_column = None
            self.node.mark_dirty()
            return True
        if ctrl and shift and key in ("c-s-z", "z"):
            changed = False if self.read_only else self.model.redo()
        elif ctrl and key in ("c-z", "z"):
            changed = False if self.read_only else self.model.undo()
        elif ctrl and key in ("c-y", "y"):
            changed = False if self.read_only else self.model.redo()
        elif key in ("undo", "redo"):
            changed = (
                False
                if self.read_only
                else (self.model.undo() if key == "undo" else self.model.redo())
            )
        elif ctrl and key in ("c-u", "u"):
            changed = False if self.read_only else self.model.delete_to_line_start()
        elif ctrl and key in ("c-k", "k"):
            changed = False if self.read_only else self.model.delete_to_line_end()
        elif key in ("left", "s-left"):
            changed = self.model.move_left(extend=shift)
        elif key in ("right", "s-right"):
            changed = self.model.move_right(extend=shift)
        elif key in ("home", "s-home") or (ctrl and key in ("home", "c-home")):
            if ctrl:
                changed = self.model.document_home(extend=shift)
            else:
                changed = self.model.home(extend=shift)
        elif key in ("end", "s-end") or (ctrl and key in ("end", "c-end")):
            if ctrl:
                changed = self.model.document_end(extend=shift)
            else:
                changed = self.model.end(extend=shift)
        elif key == "up":
            changed = self._move_vertical(-1, extend=shift)
        elif key == "down":
            changed = self._move_vertical(1, extend=shift)
        elif key == "backspace":
            changed = self.delete_backward()
        elif key == "delete":
            changed = self.delete_forward()
        elif key == "enter" and self._multiline:
            changed = self.insert("\n")
        elif key == "space" and not event.char and not modifiers:
            changed = self.insert(" ")
        elif event.char and not (modifiers & {"ctrl", "alt", "super"}):
            changed = self.insert(event.char)
        elif len(key) == 1 and key.isprintable() and not modifiers:
            changed = self.insert(key)
        else:
            return False
        if changed and key in ("left", "right", "s-left", "s-right"):
            self._goal_column = None
        self.node.mark_dirty()
        return True

    def on_paste(self, event: PasteEvent) -> bool:
        return self.insert(event.text)

    def _move_vertical(self, delta: int, *, extend: bool) -> bool:
        if not self._multiline:
            changed = self.model.end(extend=extend) if delta > 0 else self.model.home(extend=extend)
            return changed
        row, _column = self.model.row_column()
        if self._goal_column is None:
            line_start = self.model.line_start()
            self._goal_column = visible_width(self.model.text[line_start : self.model.caret])
        target_row = max(0, min(row + delta, self.model.text.count("\n")))
        lines = self.model.text.split("\n")
        target_line = lines[target_row]
        target_column = index_bounds_at_columns(target_line, self._goal_column)[0]
        anchor = self.model.selection_anchor
        if anchor is None:
            anchor = self.model.caret
        changed = self.model.set_caret(
            self.model.index_at_row_column(target_row, target_column),
            anchor if extend else None,
        )
        return changed

    def on_hover(self, pos: Pos) -> bool:
        if not self.hovered:
            self.hovered = True
            self.node.mark_dirty()
        return True

    def on_hover_leave(self, pos: Pos) -> bool:
        if self.hovered:
            self.hovered = False
            self.node.mark_dirty()
        return True

    def on_press(self, pos: Pos) -> bool:
        self.pressed = True
        self._dock(pos)
        self.node.mark_dirty()
        return True

    def on_release(self, pos: Pos) -> bool:
        self.pressed = False
        self.node.mark_dirty()
        return True

    def on_click(self, pos: Pos) -> bool:
        self.pressed = False
        self._dock(pos)
        self.node.mark_dirty()
        return True

    def on_drag(self, pos: Pos, phase: str) -> bool:
        if phase == "press":
            self.model.set_caret(self.model.caret, self.model.caret)
        elif phase == "motion":
            self._dock(pos, extend=True)
        elif phase == "release":
            self.pressed = False
        self.node.mark_dirty()
        return True

    def _dock(self, pos: Pos, *, extend: bool = False) -> bool:
        lines = self.model.text.split("\n")
        if self._multiline:
            row = max(0, pos.y + self._scroll_y)
            row = min(row, len(lines) - 1)
            prompt_width = visible_width(self.prompt) if row == 0 else 0
            line = lines[row]
        else:
            row = 0
            prompt_width = visible_width(self.prompt)
            line = self.model.text
        column = max(0, pos.x - prompt_width + self._scroll_x)
        local = index_bounds_at_columns(line, column)[0]
        index = self.model.index_at_row_column(row, local) if self._multiline else local
        changed = self.model.set_caret(index, self.model.caret if extend else None)
        self._goal_column = None
        self._ensure_visible()
        return changed

    def _lines(self) -> list[str]:
        return self.model.text.split("\n")

    def _ensure_visible(self) -> None:
        box = self._box.rect
        if box.height <= 0:
            return
        row, _column = self.model.row_column()
        if self._multiline:
            if row < self._scroll_y:
                self._scroll_y = row
            elif row >= self._scroll_y + box.height:
                self._scroll_y = row - box.height + 1
            self._scroll_y = max(0, min(self._scroll_y, max(0, len(self._lines()) - box.height)))
        line_start = self.model.line_start()
        caret_column = visible_width(self.model.text[line_start : self.model.caret])
        prompt_width = visible_width(self.prompt) if row == 0 or not self._multiline else 0
        viewport = max(0, box.width - prompt_width)
        max_scroll = max(0, caret_column + 1 - viewport)
        if caret_column < self._scroll_x:
            self._scroll_x = caret_column
        elif caret_column >= self._scroll_x + viewport:
            self._scroll_x = caret_column - viewport + 1
        self._scroll_x = max(0, min(self._scroll_x, max_scroll))

    def measure(self, constraints: Constraints) -> Measurement:
        return Measurement(
            width=constraints.max_width,
            height=0 if constraints.max_height == 0 else 1,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        self._box = LayoutBox(self, rect, rect, rect, version=self.node.version)
        self._ensure_visible()
        return self._box

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self._box = box
        self._ensure_visible()
        style = self._style()
        if box.rect.width <= 0 or box.rect.height <= 0:
            return
        lines = self._lines()
        if not self.model.text and self.placeholder and not self.secret:
            canvas.write(box.rect.origin, self.prompt, self._prompt_style())
            placeholder_x = box.rect.x + visible_width(self.prompt)
            if placeholder_x < box.rect.right:
                canvas.write(
                    Pos(x=placeholder_x, y=box.rect.y),
                    fit_text(self.placeholder, box.rect.right - placeholder_x),
                    self._placeholder_style(),
                )
            if self.focused:
                x = placeholder_x - self._scroll_x
                if box.rect.x <= x < box.rect.right:
                    caret_text = self.placeholder[:1] or " "
                    canvas.write(
                        Pos(x=x, y=box.rect.y),
                        caret_text,
                        style.merge(self.theme.text.caret),
                    )
            return
        selection = self.model.selection
        for visible_row in range(box.rect.height):
            row = visible_row + self._scroll_y
            if row >= len(lines):
                break
            line = lines[row]
            line_start = sum(len(item) + 1 for item in lines[:row])
            prefix = self.prompt if row == 0 or not self._multiline else ""
            prompt_width = visible_width(prefix)
            if prefix:
                canvas.write(
                    Pos(x=box.rect.x, y=box.rect.y + visible_row),
                    prefix,
                    self._prompt_style(),
                )
            self._paint_line(
                box,
                canvas,
                row,
                line_start,
                line,
                prefix,
                prompt_width,
                visible_row,
                style,
                selection,
            )

    def _paint_line(
        self,
        box: LayoutBox,
        canvas: PaintTarget,
        row: int,
        line_start: int,
        line: str,
        prefix: str,
        prompt_width: int,
        visible_row: int,
        style: Style,
        selection: tuple[int, int] | None,
    ) -> None:
        del prefix
        viewport_left = box.rect.x + prompt_width
        viewport_right = box.rect.right
        if viewport_right <= viewport_left:
            return
        x = 0
        caret = self.model.caret
        caret_painted = False
        spans = (
            ((index, index + 1) for index in range(len(line)))
            if self.secret
            else grapheme_spans(line)
        )
        for start, end in spans:
            source_start = line_start + start
            source_end = line_start + end
            cluster = "*" if self.secret else line[start:end]
            width = 1 if self.secret else visible_width(cluster)
            screen_x = viewport_left + x - self._scroll_x
            caret_here = self.focused and not caret_painted and caret == source_start
            selected = (
                selection is not None and source_start < selection[1] and source_end > selection[0]
            )
            cell_style = style.merge(self.theme.text.selection) if selected else style
            if caret_here:
                cell_style = cell_style.merge(self.theme.text.caret)
                caret_painted = True
            if width > 0 and viewport_left <= screen_x and screen_x + width <= viewport_right:
                canvas.write(Pos(x=screen_x, y=box.rect.y + visible_row), cluster, cell_style)
            x += width
        if (
            self.focused
            and not caret_painted
            and caret == line_start + len(line)
            and viewport_left <= viewport_left + x - self._scroll_x < viewport_right
        ):
            canvas.write(
                Pos(x=viewport_left + x - self._scroll_x, y=box.rect.y + visible_row),
                " ",
                style.merge(self.theme.text.caret),
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return Hit(self, box, pos) if box.rect.contains(pos) else None
