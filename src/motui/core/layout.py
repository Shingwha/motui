"""Pure layout values: constraints, measurements, and layout policies."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

__all__ = [
    "Constraints",
    "HorizontalAlign",
    "LayoutPolicy",
    "Measurement",
    "VerticalAlign",
]


class LayoutPolicy(Enum):
    """How a container allocates space to its children."""

    FLOW = "flow"
    ROW = "row"
    COLUMN = "column"
    STACK = "stack"
    GRID = "grid"
    ALIGN = "align"
    PADDING = "padding"
    SCROLL = "scroll"


class HorizontalAlign(Enum):
    """Horizontal anchoring for one child."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


class VerticalAlign(Enum):
    """Vertical anchoring for one child."""

    TOP = "top"
    MIDDLE = "middle"
    BOTTOM = "bottom"


@dataclass(frozen=True, slots=True, kw_only=True)
class Constraints:
    """Minimum and maximum space offered to a component."""

    min_width: int = 0
    max_width: int = 0
    min_height: int = 0
    max_height: int | None = None

    def __post_init__(self) -> None:
        if self.min_width < 0 or self.max_width < 0:
            raise ValueError("constraint widths must be non-negative")
        if self.min_height < 0:
            raise ValueError("constraint min_height must be non-negative")
        if self.max_height is not None and self.max_height < 0:
            raise ValueError("constraint max_height must be non-negative")
        if self.max_width < self.min_width:
            raise ValueError("max_width must be greater than or equal to min_width")
        if self.max_height is not None and self.max_height < self.min_height:
            raise ValueError("max_height must be greater than or equal to min_height")


@dataclass(frozen=True, slots=True, kw_only=True)
class Measurement:
    """A component's chosen size within a set of constraints."""

    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width < 0 or self.height < 0:
            raise ValueError("measurement dimensions must be non-negative")

    def fits(self, constraints: Constraints) -> bool:
        """Whether this measurement satisfies ``constraints``."""
        return (
            constraints.min_width <= self.width <= constraints.max_width
            and self.height >= constraints.min_height
            and (constraints.max_height is None or self.height <= constraints.max_height)
        )

    def constrain(self, constraints: Constraints) -> Measurement:
        """Clamp this preferred size to the offered constraint bounds."""
        width = max(constraints.min_width, min(self.width, constraints.max_width))
        height = self.height
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        height = max(constraints.min_height, height)
        if width == self.width and height == self.height:
            return self
        return Measurement(width=width, height=height)
