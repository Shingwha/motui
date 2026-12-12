"""Contracts for the LIFE ENGINE theme and square-cell field renderer."""

from __future__ import annotations

import pytest
from motui.core import Style, Theme
from motui.render import Surface

from motui_demo.model import HEIGHT, WIDTH, LifeState, Pattern
from motui_demo.theme import LIFE_THEME
from motui_demo.view import AGE_COLORS, age_color, render_surface, trail_color


def _state_with(cells: dict[tuple[int, int], int]) -> LifeState:
    rows = [bytearray(WIDTH) for _ in range(HEIGHT)]
    for (x, y), age in cells.items():
        rows[y][x] = age
    return LifeState(tuple(bytes(row) for row in rows), population=len(cells))


def _style_at(surface: Surface, x: int, y: int) -> Style:
    column = 0
    for segment in surface.rows[y].segments:
        end = column + len(segment.text)
        if column <= x < end:
            return segment.style
        column = end
    raise AssertionError(f"no cell at ({x}, {y})")


def test_life_theme_uses_the_biofluorescent_palette() -> None:
    assert isinstance(LIFE_THEME, Theme)
    assert LIFE_THEME.surfaces.base.bg == "#050B10"
    assert LIFE_THEME.surfaces.raised.bg == "#08131A"
    assert LIFE_THEME.surfaces.active.bg == "#0B1C24"
    assert LIFE_THEME.borders.base.fg == "#12303A"
    assert LIFE_THEME.text.base.fg == "#D7F5F2"
    assert LIFE_THEME.text.muted.fg == "#6E969B"
    assert LIFE_THEME.content.accent.fg == "#4DE8D2"
    assert LIFE_THEME.borders.focus.fg == "#8FFFF2"
    assert LIFE_THEME.status.warning.fg == "#F2B84B"
    assert LIFE_THEME.status.danger.fg == "#E36A6A"


def test_surface_dimensions_and_square_cells() -> None:
    state = _state_with({(0, 0): 1, (1, 1): 2, (2, 0): 3, (2, 1): 4})
    surface = render_surface(state, show_grid=False)

    assert (surface.width, surface.height) == (WIDTH * 2, HEIGHT)
    assert len(surface.rows) == HEIGHT
    assert all(row.width == WIDTH * 2 for row in surface.rows)
    assert surface.rows[0].text[:6] == "██  ██"
    assert "▀" not in surface.rows[0].text
    assert "▄" not in surface.rows[0].text


def test_dead_grid_can_show_dots_or_blank_space() -> None:
    state = _state_with({})
    dotted = render_surface(state, show_grid=True)
    blank = render_surface(state, show_grid=False)

    assert dotted.rows[0].text == "··" * WIDTH
    assert blank.rows[0].text == "  " * WIDTH


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (1, "#8FFFF2"),
        (2, "#3BC9A5"),
        (5, "#3BC9A5"),
        (6, "#2B8F86"),
        (15, "#2B8F86"),
        (16, "#6E5AA6"),
        (255, "#6E5AA6"),
    ],
)
def test_live_cells_use_age_colours(age: int, expected: str) -> None:
    state = _state_with({(3, 4): age})
    surface = render_surface(state, show_grid=False)

    assert AGE_COLORS == ("#8FFFF2", "#3BC9A5", "#2B8F86", "#6E5AA6")
    assert age_color(age) == expected
    assert surface.rows[4].text[6:8] == "██"
    assert _style_at(surface, 6, 4).fg == expected


def test_trail_and_cursor_render_without_errors() -> None:
    trail_rows = [bytearray(WIDTH) for _ in range(HEIGHT)]
    trail_rows[5][4] = 223
    trail = tuple(bytes(row) for row in trail_rows)
    state = _state_with({})

    trailed = render_surface(state, show_grid=False, trail=trail)
    assert trailed.rows[5].text[8:10] == "██"
    assert _style_at(trailed, 8, 5).fg == trail_color(223)
    assert _style_at(trailed, 8, 5).dim is True

    combined = render_surface(
        state,
        show_grid=False,
        trail=trail,
        cursor=(4, 5),
        selected_pattern=Pattern("Dot", "dot", "Test", 1, 1, ((0, 0),), ("O",)),
    )
    assert (combined.width, combined.height) == (WIDTH * 2, HEIGHT)
    cursor_style = _style_at(combined, 8, 5)
    assert cursor_style.reverse is False
    assert cursor_style.fg == "#F2B84B"


def test_cursor_is_visible_on_an_empty_field() -> None:
    surface = render_surface(_state_with({}), show_grid=False, cursor=(0, 0))

    assert surface.rows[0].text[:2] == "██"
    style = _style_at(surface, 0, 0)
    assert style.bold is True
    assert style.fg == "#F2B84B"


def test_zoom_uses_nearest_neighbour_duplication() -> None:
    state = _state_with({(2, 3): 1})
    base = render_surface(state, zoom=1, show_grid=False)
    zoomed = render_surface(state, zoom=2, show_grid=False)

    assert (zoomed.width, zoomed.height) == (WIDTH * 4, HEIGHT * 2)
    expected_row = "".join(char * 2 for char in base.rows[3].text)
    assert zoomed.rows[6].text == expected_row
    assert zoomed.rows[7].text == expected_row
    assert zoomed.rows[6].text[8:12] == "████"


def test_selected_pattern_is_a_dim_ghost_at_the_cursor() -> None:
    pattern = Pattern("Pair", "pair", "Test", 2, 1, ((0, 0), (1, 0)), ("OO",))
    surface = render_surface(
        _state_with({}),
        show_grid=False,
        cursor=(10, 10),
        selected_pattern=pattern,
    )

    assert surface.rows[10].text[18:22] == "████"
    assert _style_at(surface, 18, 10).dim is False
    assert _style_at(surface, 18, 10).bold is True


def test_render_surface_cache_reuses_identical_values() -> None:
    render_surface.cache_clear()
    state = _state_with({(8, 8): 4})

    first = render_surface(state)
    second = render_surface(state)

    assert first is second
    assert render_surface.cache_info().hits == 1
    render_surface.cache_clear()


def test_render_surface_rejects_non_positive_zoom() -> None:
    with pytest.raises(ValueError, match="zoom must be at least 1"):
        render_surface(_state_with({}), zoom=0)
