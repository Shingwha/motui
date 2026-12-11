"""Shared two-axis scroll model for clipped component windows."""

from __future__ import annotations

from ..core import Rect
from ..state import State

__all__ = ["ScrollModel"]


class ScrollModel:
    """Explicit x/y offsets, content extents, and viewports.

    The original ``offset``/``extent``/``viewport`` names remain the vertical
    axis.  Offsets are clamped whenever any related state changes.  ``sticky``
    is the default policy for :meth:`reveal`; normal reveal moves only enough
    to make a rect visible, while sticky reveal also aligns a partially visible
    edge.  It defaults to ``False``.
    """

    def __init__(
        self,
        offset: State[int] | None = None,
        *,
        x_offset: State[int] | None = None,
        sticky: bool = False,
    ) -> None:
        self.offset = offset if offset is not None else State(0)
        self.extent = State(0)
        self.viewport = State(0)
        self.x_offset = x_offset if x_offset is not None else State(0)
        self.x_extent = State(0)
        self.x_viewport = State(0)
        self.sticky = sticky
        self.offset.subscribe(self._clamp)
        self.extent.subscribe(self._clamp)
        self.viewport.subscribe(self._clamp)
        self.x_offset.subscribe(self._clamp)
        self.x_extent.subscribe(self._clamp)
        self.x_viewport.subscribe(self._clamp)

    @property
    def max_offset(self) -> int:
        """Largest vertical offset for the current extent and viewport."""
        return max(0, self.extent.get() - self.viewport.get())

    @property
    def max_x_offset(self) -> int:
        """Largest horizontal offset for the current extent and viewport."""
        return max(0, self.x_extent.get() - self.x_viewport.get())

    def _clamp(self, _value: object) -> None:
        vertical = max(0, min(self.offset.get(), self.max_offset))
        horizontal = max(0, min(self.x_offset.get(), self.max_x_offset))
        if vertical != self.offset.get():
            self.offset.set(vertical)
        if horizontal != self.x_offset.get():
            self.x_offset.set(horizontal)

    def scroll_to(self, row: int) -> bool:
        """Move the vertical offset to an absolute, clamped row."""
        return self.offset.set(max(0, min(row, self.max_offset)))

    def scroll_by(self, delta: int) -> bool:
        """Move the vertical offset by a relative number of rows."""
        return self.scroll_to(self.offset.get() + delta)

    def scroll_to_x(self, column: int) -> bool:
        """Move the horizontal offset to an absolute, clamped column."""
        return self.x_offset.set(max(0, min(column, self.max_x_offset)))

    def scroll_by_x(self, delta: int) -> bool:
        """Move the horizontal offset by a relative number of columns."""
        return self.scroll_to_x(self.x_offset.get() + delta)

    # ``scroll_x_by`` is the horizontal face used by wheel routing.
    def scroll_x_by(self, delta: int) -> bool:
        return self.scroll_by_x(delta)

    def _reveal_axis(
        self,
        position: int,
        extent: int,
        offset: State[int],
        content_extent: State[int],
        viewport: State[int],
        sticky: bool,
    ) -> bool:
        start = max(0, position)
        size = max(0, extent)
        if size == 0:
            size = 1
        end = start + size
        current = offset.get()
        visible = viewport.get()
        maximum = max(0, content_extent.get() - visible)
        target = current
        if visible <= 0:
            target = 0
        elif end <= current:
            target = end - visible
        elif start >= current + visible:
            target = start
        elif sticky:
            if end > current + visible:
                target = end - visible
            elif start < current:
                target = start
        target = max(0, min(target, maximum))
        return offset.set(target)

    def reveal_x(
        self, column: int, width: int = 1, *, sticky: bool | None = None
    ) -> bool:
        """Reveal a horizontal content range, optionally aligning partial edges."""
        return self._reveal_axis(
            column,
            width,
            self.x_offset,
            self.x_extent,
            self.x_viewport,
            self.sticky if sticky is None else sticky,
        )

    def reveal_y(
        self, row: int, height: int = 1, *, sticky: bool | None = None
    ) -> bool:
        """Reveal a vertical content range, optionally aligning partial edges."""
        return self._reveal_axis(
            row,
            height,
            self.offset,
            self.extent,
            self.viewport,
            self.sticky if sticky is None else sticky,
        )

    def reveal(self, rect: Rect, *, sticky: bool | None = None) -> bool:
        """Reveal a content-coordinate rectangle on both axes.

        With ``sticky=None`` the model's default is used.  Normal mode moves
        only when the rect is outside the viewport; sticky mode also aligns a
        partially visible rect to its nearest top/left or bottom/right edge.
        """
        policy = self.sticky if sticky is None else sticky
        horizontal = self.reveal_x(rect.x, rect.width, sticky=policy)
        vertical = self.reveal_y(rect.y, rect.height, sticky=policy)
        return horizontal or vertical
