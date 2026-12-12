"""MotUI 3 core value contracts."""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields

import pytest

from motui.core import (
    COLOR_NAMES,
    DEFAULT_THEME,
    GLYPHS,
    Color,
    ColorPalette,
    Constraints,
    Glyphs,
    Insets,
    Measurement,
    Style,
    Theme,
    fit_text,
    visible_width,
    wrap_text,
)


def test_geometry_values_are_frozen_and_validate_insets() -> None:
    insets = Insets(left=1, right=2, top=3, bottom=4)
    assert insets.left == 1
    with pytest.raises(FrozenInstanceError):
        insets.left = 0  # type: ignore[misc]
    with pytest.raises(ValueError):
        Insets(top=-1)


def test_constraints_and_measurements_validate_ranges() -> None:
    constraints = Constraints(min_width=2, max_width=5, min_height=1, max_height=4)
    assert Measurement(width=3, height=2).fits(constraints)
    assert not Measurement(width=1, height=2).fits(constraints)
    assert not Measurement(width=3, height=5).fits(constraints)
    with pytest.raises(ValueError):
        Constraints(min_width=6, max_width=5)
    with pytest.raises(ValueError):
        Measurement(width=-1, height=0)


def test_style_is_pure_frozen_and_mergeable() -> None:
    style = Style(fg="red", bold=True)
    assert style.merge(Style(fg="blue", underline=True)) == Style(
        fg="blue", bold=True, underline=True
    )
    assert style == Style(fg="red", bold=True)
    assert hash(style) == hash(Style(fg="red", bold=True))
    with pytest.raises(ValueError):
        Style(fg="chartreuse")
    with pytest.raises(ValueError):
        Color("#ffffff", ansi="chartreuse")


def test_default_theme_is_terminal_native() -> None:
    theme = DEFAULT_THEME
    assert theme == Theme()
    assert Theme.from_palette(ColorPalette()) == theme

    assert theme.text.base == Style()
    assert theme.text.muted == Style(dim=True)
    assert theme.text.faint == Style(dim=True)
    assert theme.text.disabled == Style(dim=True)
    assert theme.text.caret == Style(reverse=True)
    assert theme.text.selection == Style(reverse=True)

    assert all(
        getattr(theme.surfaces, role.name) == Style()
        for role in fields(theme.surfaces)
        if role.name not in {"accent", "danger"}
    )
    assert all(
        getattr(theme.surfaces, role.name).bg is None for role in fields(theme.surfaces)
    )
    assert theme.surfaces.accent == Style(reverse=True)
    assert theme.surfaces.danger == Style(fg="red", reverse=True)
    assert theme.borders.base == Style()
    assert theme.borders.grid == Style()
    assert theme.borders.focus == Style(bold=True, underline=True, reverse=True)
    assert theme.borders.danger == Style(fg="red")

    assert theme.controls.overlay(hovered=True) == Style(underline=True)
    assert theme.controls.overlay(focused=True) == Style(bold=True, underline=True, reverse=True)
    assert theme.controls.overlay(pressed=True) == Style(reverse=True)
    assert theme.controls.overlay(disabled=True) == Style(dim=True)
    assert theme.rows.band(hovered=True) == Style(underline=True)
    assert theme.rows.band(active=True) == Style(reverse=True)
    assert theme.rows.band(active=True, focused=False) == Style(dim=True)
    assert theme.rows.band(selected=True) == Style(reverse=True)

    assert theme.status.success == Style(fg="green")
    assert theme.status.warning == Style(fg="yellow")
    assert theme.status.danger == Style(fg="red")
    assert theme.status.info == Style(fg="blue")
    assert theme.content.accent == Style(fg="blue")
    assert theme.content.link == Style(fg="blue", underline=True)
    assert theme.content.code == Style()
    assert theme.content.inline_code == Style(fg="magenta")
    assert theme.content.headings == (
        Style(bold=True, underline=True),
        *(Style(bold=True),) * 5,
    )

    assert theme.syntax.comment == Style(dim=True, italic=True)
    assert theme.syntax.keyword == Style(fg="blue")
    assert theme.syntax.string == Style(fg="green")
    assert theme.syntax.number == Style(fg="yellow")
    assert theme.syntax.builtin == Style(fg="magenta")
    assert theme.overlays.scrim == Style(dim=True)
    assert theme.overlays.toast == Style(reverse=True)
    assert theme.overlays.tooltip == Style(reverse=True)


def test_default_theme_uses_no_rgb_colours() -> None:
    for group_field in fields(Theme):
        group = getattr(DEFAULT_THEME, group_field.name)
        for role_field in fields(group):
            value = getattr(group, role_field.name)
            styles = value if isinstance(value, tuple) else (value,)
            for style in styles:
                assert isinstance(style, Style)
                for colour in (style.fg, style.bg):
                    assert colour is None or (
                        isinstance(colour, str) and colour in COLOR_NAMES
                    )


def test_theme_version_is_deterministic_and_tracks_palette_changes() -> None:
    assert Theme().version == DEFAULT_THEME.version
    custom = Theme.from_palette(ColorPalette(accent=Style(fg="magenta")))
    assert custom.version != Theme().version


def test_glyph_packs_are_distinct_and_width_safe() -> None:
    assert Glyphs.unicode() == GLYPHS
    assert Glyphs.ascii().box.top_left == "+"
    assert Glyphs.minimal().cursor == ""
    for glyph in (*GLYPHS.spinner, *GLYPHS.bullets):
        assert visible_width(glyph) == 1


def test_text_width_and_wrapping_use_display_columns() -> None:
    assert visible_width("树") == 2
    assert visible_width("e\u0301") == 1
    assert wrap_text("alpha beta", 6) == ["alpha", "beta"]
    assert wrap_text("abc", 0) == [""]


def test_fit_text_fast_path_preserves_ascii_and_cluster_boundaries() -> None:
    assert fit_text("abcdef", 3) == "abc"
    assert fit_text("树a", 1) == ""
    assert fit_text("e\u0301x", 1) == "e\u0301"
