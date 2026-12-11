"""Optional content components for MotUI 3.

These parsers and drawing surfaces are deliberately outside the core component
facade. Applications import them from :mod:`motui.content` when needed.
"""

from .code import Code, Highlighter, RegexHighlighter, default_highlighter, highlight
from .diff import Diff
from .drawing import DrawingCanvas
from .markdown import Markdown
from .pixel import (
    Ink,
    LayerName,
    Marker,
    PixelCanvas,
    PixelLayer,
    PixelPalette,
    Raster,
    quantize,
)
from .sparkline import Sparkline

__all__ = [
    "Code",
    "Diff",
    "DrawingCanvas",
    "Highlighter",
    "Ink",
    "LayerName",
    "Markdown",
    "Marker",
    "PixelCanvas",
    "PixelLayer",
    "PixelPalette",
    "Raster",
    "RegexHighlighter",
    "Sparkline",
    "default_highlighter",
    "highlight",
    "quantize",
]
