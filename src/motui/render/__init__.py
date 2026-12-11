"""Immutable surfaces, canvas painting, and pure frame diffing."""

from .canvas import Canvas, Painter, Renderer
from .surface import (
    ELLIPSIS,
    Cell,
    Line,
    Segment,
    Surface,
    action_at,
    cut_line,
    fuse,
    overlay,
    rest,
    slice_line,
    wrap_line,
)

__all__ = [
    "ELLIPSIS",
    "Canvas",
    "Cell",
    "Line",
    "Painter",
    "Renderer",
    "Segment",
    "Surface",
    "action_at",
    "cut_line",
    "fuse",
    "overlay",
    "rest",
    "slice_line",
    "wrap_line",
]
