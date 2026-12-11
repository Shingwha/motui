"""Shared scroll model for clipped component windows."""

from __future__ import annotations

from ..state import State

__all__ = ["ScrollModel"]


class ScrollModel:
    """Vertical offset, content extent, and viewport as one explicit model."""

    def __init__(self, offset: State[int] | None = None) -> None:
        self.offset = offset or State(0)
        self.extent = State(0)
        self.viewport = State(0)
        self.offset.subscribe(self._clamp)
        self.extent.subscribe(self._clamp)
        self.viewport.subscribe(self._clamp)

    @property
    def max_offset(self) -> int:
        return max(0, self.extent.get() - self.viewport.get())

    def _clamp(self, _value: object) -> None:
        target = max(0, min(self.offset.get(), self.max_offset))
        if target != self.offset.get():
            self.offset.set(target)

    def scroll_to(self, row: int) -> bool:
        return self.offset.set(max(0, min(row, self.max_offset)))

    def scroll_by(self, delta: int) -> bool:
        return self.scroll_to(self.offset.get() + delta)
