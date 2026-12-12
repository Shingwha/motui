"""Panel, collapsible, and two-axis scroll containers for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from ..core import (
    DEFAULT_THEME,
    GLYPHS,
    Axis,
    Border,
    Constraints,
    Glyphs,
    Insets,
    KeyEvent,
    Measurement,
    MouseEvent,
    Pos,
    Rect,
    Theme,
    ellipsize_tail,
    fit_text,
    pair_seat,
    visible_width,
)
from ..scene import Component, Hit, LayoutBox, Node, PaintTarget
from ..state import State
from .scroll import ScrollModel

__all__ = ["Collapsible", "Panel", "ScrollView"]

ContentExtent = int | Callable[[], int]


def _clamp_measurement(width: int, height: int, constraints: Constraints) -> Measurement:
    limited_height = (
        height if constraints.max_height is None else min(height, constraints.max_height)
    )
    return Measurement(
        width=max(constraints.min_width, min(width, constraints.max_width)),
        height=max(constraints.min_height, limited_height),
    )


class Panel:
    """A framed, padded container with an optional title in its top border.

    ``frame=True`` and ``padding=1`` restore the compact MotUI 2 default.
    ``frame=False`` removes only the border; padding still applies.  Insets
    are subtracted before child measurement and are clipped gracefully when
    the granted rectangle is smaller than the frame plus padding.
    """

    def __init__(
        self,
        child: Component,
        *,
        title: str = "",
        frame: bool = True,
        padding: int = 1,
        border: Border | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
    ) -> None:
        if padding < 0:
            raise ValueError("panel padding must be non-negative")
        self.child = child
        self.title = title
        self.frame = frame
        self.padding = padding
        self.glyphs = glyphs or GLYPHS
        self.border = border or self.glyphs.box
        self.theme = theme or DEFAULT_THEME
        self.node = Node()

    @property
    def insets(self) -> Insets:
        """The resolved frame-plus-padding insets."""
        edge = self.padding + (1 if self.frame else 0)
        return Insets(left=edge, right=edge, top=edge, bottom=edge)

    def measure(self, constraints: Constraints) -> Measurement:
        horizontal = self.padding * 2 + (2 if self.frame else 0)
        vertical = horizontal
        child = self.child.measure(
            Constraints(
                min_width=max(0, constraints.min_width - horizontal),
                max_width=max(0, constraints.max_width - horizontal),
                min_height=max(0, constraints.min_height - vertical),
                max_height=None
                if constraints.max_height is None
                else max(0, constraints.max_height - vertical),
            )
        )
        return _clamp_measurement(child.width + horizontal, child.height + vertical, constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        horizontal = self.padding * 2 + (2 if self.frame else 0)
        vertical = horizontal
        inner = Rect(
            x=rect.x + min(self.padding + (1 if self.frame else 0), rect.width),
            y=rect.y + min(self.padding + (1 if self.frame else 0), rect.height),
            width=max(0, rect.width - horizontal),
            height=max(0, rect.height - vertical),
        )
        child = self.child.arrange(
            inner, Constraints(max_width=inner.width, max_height=inner.height)
        )
        return LayoutBox(self, rect, inner, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        rect = box.rect
        if not self.frame or rect.width <= 0 or rect.height <= 0:
            return
        style = self.theme.borders.base
        if rect.width >= 2 and rect.height >= 2:
            canvas.write(Pos(x=rect.x, y=rect.y), self.border.top_left, style)
            canvas.write(
                Pos(x=rect.x + 1, y=rect.y),
                self.border.top * (rect.width - 2),
                style,
            )
            canvas.write(Pos(x=rect.right - 1, y=rect.y), self.border.top_right, style)
            for y in range(rect.y + 1, rect.bottom - 1):
                canvas.write(Pos(x=rect.x, y=y), self.border.left, style)
                canvas.write(Pos(x=rect.right - 1, y=y), self.border.right, style)
            canvas.write(Pos(x=rect.x, y=rect.bottom - 1), self.border.bottom_left, style)
            canvas.write(
                Pos(x=rect.x + 1, y=rect.bottom - 1),
                self.border.bottom * (rect.width - 2),
                style,
            )
            canvas.write(
                Pos(x=rect.right - 1, y=rect.bottom - 1),
                self.border.bottom_right,
                style,
            )
        elif rect.width == 1:
            for y in range(rect.y, rect.bottom):
                mark = self.border.left
                if y == rect.y:
                    mark = self.border.top_left
                elif y == rect.bottom - 1:
                    mark = self.border.bottom_left
                canvas.write(Pos(x=rect.x, y=y), mark, style)
        else:
            canvas.write(Pos(x=rect.x, y=rect.y), self.border.top_left, style)
            canvas.write(
                Pos(x=rect.x + 1, y=rect.y),
                self.border.top * (rect.width - 2),
                style,
            )
            canvas.write(Pos(x=rect.right - 1, y=rect.y), self.border.top_right, style)
        if self.title and rect.width >= 6:
            label = ellipsize_tail(self.title, rect.width - 5)
            if label:
                remaining = max(0, rect.width - 5 - visible_width(label))
                title_rule = self.border.top + f" {label} " + self.border.top * remaining
                canvas.write(Pos(x=rect.x + 1, y=rect.y), title_rule, style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.content_rect.contains(pos):
            return None
        return self.child.hit_test(box.children[0], pos)


class Collapsible:
    """A titled section whose body can be folded."""

    focusable = True
    activatable = True

    def __init__(
        self,
        body: Component,
        *,
        title: str = "",
        state: State[bool] | None = None,
        on_change: Callable[[bool], None] | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
    ) -> None:
        self.body = body
        self.title = title
        self.state = state or State(True)
        self.on_change = on_change
        self.focused = False
        self.theme = theme or DEFAULT_THEME
        self.glyphs = glyphs or GLYPHS
        self.node = Node()
        self.state.subscribe(lambda _value: self.node.mark_dirty())

    @property
    def header(self) -> str:
        """The width-stable fold marker and title."""
        if not self.title:
            return ""
        marker = pair_seat(
            self.glyphs.fold_open if self.state.get() else self.glyphs.fold_closed,
            self.glyphs.fold_open if not self.state.get() else self.glyphs.fold_closed,
        )
        return marker + self.title

    def measure(self, constraints: Constraints) -> Measurement:
        header = 1 if self.title else 0
        collapsed = not self.state.get()
        available_height = (
            None
            if constraints.max_height is None
            else max(0, constraints.max_height - header)
        )
        child = self.body.measure(
            Constraints(
                max_width=constraints.max_width,
                max_height=0 if collapsed else available_height,
            )
        )
        height = header if collapsed else child.height + header
        return _clamp_measurement(child.width, height, constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        header = 1 if self.title and rect.height > 0 else 0
        if self.state.get() and rect.height > header:
            body_rect = Rect(
                x=rect.x, y=rect.y + header, width=rect.width, height=rect.height - header
            )
            child = self.body.arrange(
                body_rect,
                Constraints(max_width=body_rect.width, max_height=body_rect.height),
            )
            return LayoutBox(self, rect, body_rect, rect, (child,), self.node.version)
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def toggle(self) -> bool:
        value = not self.state.get()
        if self.state.set(value) and self.on_change:
            self.on_change(value)
        return True

    def on_key(self, event: KeyEvent) -> bool:
        return event.key in ("enter", "space") and self.toggle()

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self.title and box.rect.height > 0:
            style = self.theme.text.base.merge(self.theme.controls.overlay(focused=self.focused))
            canvas.write(box.rect.origin, fit_text(self.header, box.rect.width), style)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if self.title and box.rect.contains(pos) and pos.y == box.rect.y:
            return Hit(self, box, pos)
        if box.children and box.children[0].rect.contains(pos):
            return self.body.hit_test(box.children[0], pos)
        return None


class ScrollView:
    """A clipped one- or two-axis window over one child.

    ``width``/``height`` are preferred outer dimensions.  ``content_width``
    and ``content_height`` override the child's natural extent and may be
    zero-argument callables for dynamic content.  Scrollbars are opt-in and
    consume one cell from the corresponding viewport edge.
    """

    focusable = True

    def __init__(
        self,
        child: Component,
        *,
        height: int | None = None,
        width: int | None = None,
        axes: Sequence[Axis] | Axis = (Axis.Y,),
        offset: State[int] | None = None,
        x_offset: State[int] | None = None,
        model: ScrollModel | None = None,
        scrollbars: bool = False,
        content_width: ContentExtent | None = None,
        content_height: ContentExtent | None = None,
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        sticky: bool | None = None,
    ) -> None:
        if height is not None and height < 0:
            raise ValueError("scroll view height must be non-negative")
        if width is not None and width < 0:
            raise ValueError("scroll view width must be non-negative")
        requested = (axes,) if isinstance(axes, Axis) else tuple(axes)
        if not requested or any(axis not in (Axis.X, Axis.Y) for axis in requested):
            raise ValueError("scroll view axes must contain Axis.X and/or Axis.Y")
        self.axes = tuple(dict.fromkeys(requested))
        self.child = child
        self.height = height
        self.width = width
        self.scrollbars = scrollbars
        self.content_width = content_width
        self.content_height = content_height
        self.theme = theme or DEFAULT_THEME
        self.glyphs = glyphs or GLYPHS
        self.model = (
            model
            if model is not None
            else ScrollModel(offset, x_offset=x_offset, sticky=bool(sticky))
        )
        if model is not None and sticky is not None:
            self.model.sticky = sticky
        self.offset = self.model.offset
        self.x_offset = self.model.x_offset
        self.node = Node()
        for state in (
            self.offset,
            self.model.extent,
            self.model.viewport,
            self.x_offset,
            self.model.x_extent,
            self.model.x_viewport,
        ):
            state.subscribe(lambda _value: self.node.mark_dirty())
        self._rect = Rect()
        self._viewport_rect = Rect()
        self._show_x = False
        self._show_y = False
        self._content_width = 0
        self._content_height = 0
        self._drag_axis: Axis | None = None
        self._drag_grab = 0

    @property
    def sticky(self) -> bool:
        """The reveal policy used by this view's scroll model."""
        return self.model.sticky

    @sticky.setter
    def sticky(self, value: bool) -> None:
        self.model.sticky = value

    @staticmethod
    def _extent(value: ContentExtent | None, fallback: int) -> int:
        resolved: object = value() if callable(value) else value
        if resolved is None:
            resolved = fallback
        if type(resolved) is not int:
            raise TypeError("content extent must be an int or a callable returning int")
        if resolved < 0:
            raise ValueError("content extent must be non-negative")
        return resolved

    def _geometry(
        self, width: int, height: int, content_width: int, content_height: int
    ) -> tuple[bool, bool, int, int]:
        show_x = bool(
            self.scrollbars and Axis.X in self.axes and width > 0 and content_width > width
        )
        show_y = bool(
            self.scrollbars and Axis.Y in self.axes and height > 0 and content_height > height
        )
        # A scrollbar on one axis can make the other axis overflow.  Resolve
        # that fixed point before granting the child its viewport.
        for _ in range(4):
            viewport_width = max(0, width - (1 if show_y else 0))
            viewport_height = max(0, height - (1 if show_x else 0))
            next_x = bool(
                self.scrollbars
                and Axis.X in self.axes
                and viewport_width > 0
                and content_width > viewport_width
            )
            next_y = bool(
                self.scrollbars
                and Axis.Y in self.axes
                and viewport_height > 0
                and content_height > viewport_height
            )
            if (next_x, next_y) == (show_x, show_y):
                break
            show_x, show_y = next_x, next_y
        viewport_width = max(0, width - (1 if show_y else 0))
        viewport_height = max(0, height - (1 if show_x else 0))
        return show_x, show_y, viewport_width, viewport_height

    def measure(self, constraints: Constraints) -> Measurement:
        child = self.child.measure(
            Constraints(max_width=constraints.max_width, max_height=constraints.max_height)
        )
        self._extent(self.content_width, child.width)
        content_height = self._extent(self.content_height, child.height)
        width = constraints.max_width if self.width is None else self.width
        height = content_height if self.height is None else self.height
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return _clamp_measurement(width, height, constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child = self.child.measure(Constraints(max_width=rect.width))
        content_width = self._extent(self.content_width, child.width)
        content_height = self._extent(self.content_height, child.height)
        show_x, show_y, viewport_width, viewport_height = self._geometry(
            rect.width, rect.height, content_width, content_height
        )
        if self.content_height is None and viewport_width != rect.width:
            child = self.child.measure(Constraints(max_width=viewport_width))
            content_height = child.height
            show_x, show_y, viewport_width, viewport_height = self._geometry(
                rect.width, rect.height, content_width, content_height
            )
        viewport = Rect(x=rect.x, y=rect.y, width=viewport_width, height=viewport_height)
        if Axis.Y in self.axes:
            self.model.extent.set(content_height)
            self.model.viewport.set(viewport_height)
        if Axis.X in self.axes:
            self.model.x_extent.set(content_width)
            self.model.x_viewport.set(viewport_width)
        x_offset = self.x_offset.get() if Axis.X in self.axes else 0
        y_offset = self.offset.get() if Axis.Y in self.axes else 0
        child_rect = Rect(
            x=rect.x - x_offset,
            y=rect.y - y_offset,
            width=content_width,
            height=content_height,
        )
        child_box = self.child.arrange(
            child_rect,
            Constraints(max_width=content_width, max_height=content_height),
        )
        child_box = replace(child_box, clip_rect=child_box.clip_rect.intersect(viewport))
        self._rect = rect
        self._viewport_rect = viewport
        self._show_x = show_x
        self._show_y = show_y
        self._content_width = content_width
        self._content_height = content_height
        return LayoutBox(
            self,
            rect,
            viewport,
            rect,
            (child_box,),
            self.node.version,
        )

    def _thumb(self, axis: Axis) -> tuple[int, int, int]:
        track = self._viewport_rect.height if axis is Axis.Y else self._viewport_rect.width
        extent = self.model.extent.get() if axis is Axis.Y else self.model.x_extent.get()
        viewport = self.model.viewport.get() if axis is Axis.Y else self.model.x_viewport.get()
        maximum = max(0, extent - viewport)
        if track <= 0 or maximum <= 0:
            return 0, 0, track
        size = max(1, min(track, track * max(1, viewport) // max(1, extent)))
        offset = self.offset.get() if axis is Axis.Y else self.x_offset.get()
        start = offset * (track - size) // maximum
        return start, size, track

    def _paint_scrollbar(self, axis: Axis, canvas: PaintTarget) -> None:
        start, size, track = self._thumb(axis)
        if track <= 0:
            return
        track_style = self.theme.chrome.scrollbar
        thumb_style = self.theme.chrome.scrollbar_thumb
        if axis is Axis.Y:
            x = self._rect.right - 1
            mark = self.glyphs.vertical_rule
            thumb = self.glyphs.bar_full
            for row in range(track):
                canvas.write(
                    Pos(x=x, y=self._rect.y + row),
                    thumb if start <= row < start + size else mark,
                    thumb_style if start <= row < start + size else track_style,
                )
        else:
            y = self._rect.bottom - 1
            mark = self.glyphs.horizontal_rule
            thumb = self.glyphs.bar_full
            chars = [
                thumb if start <= column < start + size else mark for column in range(track)
            ]
            canvas.write(Pos(x=self._rect.x, y=y), "".join(chars), thumb_style)
            if size < track:
                canvas.write(Pos(x=self._rect.x, y=y), mark * start, track_style)
                end = start + size
                canvas.write(
                    Pos(x=self._rect.x + end, y=y), mark * (track - end), track_style
                )

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self._show_y:
            self._paint_scrollbar(Axis.Y, canvas)
        if self._show_x:
            self._paint_scrollbar(Axis.X, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.rect.contains(pos):
            return None
        local = Pos(x=pos.x - box.rect.x, y=pos.y - box.rect.y)
        vertical_bar = (
            Axis.Y in self.axes
            and box.content_rect.width < box.rect.width
            and local.x == box.rect.width - 1
            and 0 <= local.y < box.content_rect.height
        )
        horizontal_bar = (
            Axis.X in self.axes
            and box.content_rect.height < box.rect.height
            and local.y == box.rect.height - 1
            and 0 <= local.x < box.content_rect.width
        )
        if vertical_bar or horizontal_bar:
            return Hit(self, box, pos)
        if not box.content_rect.contains(pos):
            return None
        if not box.children:
            return Hit(self, box, pos)
        child_box = box.children[0]
        content_pos = Pos(
            x=pos.x + (box.content_rect.x - child_box.rect.x),
            y=pos.y + (box.content_rect.y - child_box.rect.y),
        )
        hit = self.child.hit_test(child_box, content_pos)
        # Passive children still belong to this scroll window.  Claiming the
        # hit keeps wheel routing and focus ownership on the visible viewport.
        return hit if hit is not None else Hit(self, box, pos)

    def _scrollbar_axis(self, local: Pos) -> Axis | None:
        if (
            self._show_y
            and local.x == self._rect.width - 1
            and 0 <= local.y < self._viewport_rect.height
        ):
            return Axis.Y
        if (
            self._show_x
            and local.y == self._rect.height - 1
            and 0 <= local.x < self._viewport_rect.width
        ):
            return Axis.X
        return None

    def _move_drag(self, axis: Axis, local: Pos) -> bool:
        coordinate = local.y if axis is Axis.Y else local.x
        _start, _size, track = self._thumb(axis)
        maximum = self.model.max_offset if axis is Axis.Y else self.model.max_x_offset
        travel = track - _size
        target = 0 if travel <= 0 else max(0, coordinate - self._drag_grab) * maximum // travel
        return self.model.scroll_to(target) if axis is Axis.Y else self.model.scroll_to_x(target)

    def _begin_drag(self, axis: Axis, local: Pos) -> bool:
        start, size, _track = self._thumb(axis)
        coordinate = local.y if axis is Axis.Y else local.x
        if start <= coordinate < start + size:
            self._drag_grab = coordinate - start
        else:
            self._drag_grab = size // 2
        self._drag_axis = axis
        self._move_drag(axis, local)
        return True

    def on_click(self, pos: Pos) -> bool:
        """Claim a static content click; scrollbar presses use ``on_drag``."""
        if self._rect.area <= 0:
            return False
        return self._viewport_rect.contains(Pos(x=self._rect.x + pos.x, y=self._rect.y + pos.y))

    def on_hover(self, pos: Pos) -> bool:
        return self._scrollbar_axis(pos) is not None

    def on_drag(self, pos: Pos, phase: str) -> bool:
        """Drag a scrollbar using coordinates local to this view's origin."""
        if phase == "press":
            axis = self._scrollbar_axis(pos)
            return axis is not None and self._begin_drag(axis, pos)
        if phase == "release":
            dragged = self._drag_axis is not None
            self._drag_axis = None
            self._drag_grab = 0
            return dragged
        if self._drag_axis is None or phase != "motion":
            return False
        self._move_drag(self._drag_axis, pos)
        return True

    def on_wheel(self, event: MouseEvent) -> bool:
        """Scroll one cell for a supported wheel direction on an active axis."""
        if event.button == "wheel_up" and Axis.Y in self.axes:
            return self.model.scroll_by(-1)
        if event.button == "wheel_down" and Axis.Y in self.axes:
            return self.model.scroll_by(1)
        if event.button == "wheel_left" and Axis.X in self.axes:
            return self.model.scroll_by_x(-1)
        if event.button == "wheel_right" and Axis.X in self.axes:
            return self.model.scroll_by_x(1)
        return False

    def on_mouse(self, event: MouseEvent) -> bool:
        """Handle wheel, scrollbar press, captured motion, and release."""
        if event.button.startswith("wheel_"):
            return self.on_wheel(event)
        local = Pos(x=event.x - self._rect.x, y=event.y - self._rect.y)
        if self._drag_axis is not None and event.kind in ("motion", "release"):
            return self.on_drag(local, event.kind)
        if not self._rect.contains(Pos(x=event.x, y=event.y)):
            return False
        if event.kind == "press":
            if self.on_drag(local, "press"):
                return True
            return self.on_click(local)
        if event.kind == "motion":
            return self.on_hover(local)
        return False

    def on_key(self, event: KeyEvent) -> bool:
        """Handle arrows, pages, and home/end on the configured axes."""
        if event.key == "up" and Axis.Y in self.axes:
            self.model.scroll_by(-1)
            return True
        if event.key == "down" and Axis.Y in self.axes:
            self.model.scroll_by(1)
            return True
        if event.key == "left" and Axis.X in self.axes:
            self.model.scroll_by_x(-1)
            return True
        if event.key == "right" and Axis.X in self.axes:
            self.model.scroll_by_x(1)
            return True
        if event.key in ("pgup", "page_up") and Axis.Y in self.axes:
            self.model.scroll_by(-max(1, self.model.viewport.get()))
            return True
        if event.key in ("pgdn", "page_down") and Axis.Y in self.axes:
            self.model.scroll_by(max(1, self.model.viewport.get()))
            return True
        if event.key == "home":
            if Axis.Y in self.axes:
                self.model.scroll_to(0)
                return True
            if Axis.X in self.axes:
                self.model.scroll_to_x(0)
                return True
        if event.key == "end":
            if Axis.Y in self.axes:
                self.model.scroll_to(self.model.max_offset)
                return True
            if Axis.X in self.axes:
                self.model.scroll_to_x(self.model.max_x_offset)
                return True
        return False

    def scroll_by_rows(self, delta: int) -> bool:
        return self.model.scroll_by(delta)

    def scroll_to_row(self, row: int) -> bool:
        return self.model.scroll_to(row)

    def scroll_by(self, delta: int) -> bool:
        return self.model.scroll_by(delta)

    def scroll_to(self, row: int) -> bool:
        return self.model.scroll_to(row)

    def scroll_by_x(self, delta: int) -> bool:
        return self.model.scroll_by_x(delta)

    def scroll_to_x(self, column: int) -> bool:
        return self.model.scroll_to_x(column)

    def scroll_x_by(self, delta: int) -> bool:
        return self.model.scroll_by_x(delta)

    def reveal(self, rect: Rect) -> bool:
        return self.model.reveal(rect, sticky=self.sticky)
