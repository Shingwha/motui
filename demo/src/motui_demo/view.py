"""Square-cell rendering for the 48 by 24 LIFE ENGINE field."""

from __future__ import annotations

from functools import lru_cache

from motui.core import Style
from motui.render import Line, Segment, Surface

from .model import HEIGHT, WIDTH, Grid, LifeState, Pattern

__all__ = ["AGE_COLORS", "TRAIL_COLORS", "age_color", "render_surface", "trail_color"]

_BACKGROUND = "#050B10"
_BORDER = "#12303A"
_FOCUS = "#8FFFF2"
_HOVER = "#F2B84B"

#: Newborn, young, mature and ancient live-cell colours.
AGE_COLORS: tuple[str, str, str, str] = (
    "#8FFFF2",
    "#3BC9A5",
    "#2B8F86",
    "#6E5AA6",
)

#: Trail intensity rises through blue-grey steps as a dead cell fades out.
TRAIL_COLORS: tuple[str, ...] = (
    "#14232D",
    "#182D39",
    "#1D3745",
    "#234252",
    "#2A4E5F",
    "#325B6D",
    "#3C697B",
    "#48788A",
)


def age_color(age: int) -> str:
    """Return the live-cell colour for an age in generations."""
    if age <= 1:
        return AGE_COLORS[0]
    if age <= 5:
        return AGE_COLORS[1]
    if age <= 15:
        return AGE_COLORS[2]
    return AGE_COLORS[3]


def trail_color(intensity: int) -> str:
    """Return a decaying blue-grey colour for a non-zero trail intensity."""
    if intensity <= 0:
        return TRAIL_COLORS[0]
    index = min((intensity - 1) // 32, len(TRAIL_COLORS) - 1)
    return TRAIL_COLORS[index]


def _ghost_cells(
    pattern: Pattern | None,
    cursor: tuple[int, int] | None,
) -> frozenset[tuple[int, int]]:
    if pattern is None or cursor is None:
        return frozenset()
    cursor_x, cursor_y = cursor
    origin_x = cursor_x - pattern.width // 2
    origin_y = cursor_y - pattern.height // 2
    return frozenset(
        (origin_x + x, origin_y + y)
        for x, y in pattern.cells
        if 0 <= origin_x + x < WIDTH and 0 <= origin_y + y < HEIGHT
    )


def _cell(
    x: int,
    y: int,
    state: LifeState,
    trail: Grid | None,
    ghost: frozenset[tuple[int, int]],
    cursor: tuple[int, int] | None,
) -> tuple[str, Style]:
    age = state.grid[y][x]
    if age:
        char = "██"
        style = Style(fg=age_color(age), bg=_BACKGROUND)
    elif (x, y) in ghost:
        char = "██"
        style = Style(fg=_FOCUS, bg=_BACKGROUND, bold=True)
    else:
        intensity = trail[y][x] if trail is not None else 0
        if intensity:
            char = "██"
            style = Style(fg=trail_color(intensity), bg=_BACKGROUND, dim=True)
        else:
            char = "··"
            style = Style(fg=_BORDER, bg=_BACKGROUND)
    if cursor == (x, y):
        if char == "··":
            char = "██"
        style = Style(fg=_HOVER, bg=_BACKGROUND, bold=True)
    return char, style


@lru_cache(maxsize=128)
def render_surface(
    state: LifeState,
    *,
    zoom: int = 1,
    show_grid: bool = True,
    trail: Grid | None = None,
    cursor: tuple[int, int] | None = None,
    selected_pattern: Pattern | None = None,
) -> Surface:
    """Render square cells as two terminal columns by one terminal row."""

    if zoom < 1:
        raise ValueError(f"zoom must be at least 1, got {zoom}")
    ghost = _ghost_cells(selected_pattern, cursor)
    rows: list[Line] = []
    for y in range(HEIGHT):
        segments: list[Segment] = []
        text: list[str] = []
        run_style = Style()
        for x in range(WIDTH):
            char, style = _cell(x, y, state, trail, ghost, cursor)
            if not show_grid and char == "··" and cursor != (x, y):
                char = "  "
            cell_text = char * zoom
            if text and style != run_style:
                segments.append(Segment("".join(text), run_style))
                text = []
            run_style = style
            text.append(cell_text)
        if text:
            segments.append(Segment("".join(text), run_style))
        line = Line(segments)
        rows.extend(line for _ in range(zoom))
    return Surface(width=WIDTH * 2 * zoom, rows=tuple(rows))
