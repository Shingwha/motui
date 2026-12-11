"""MotUI 3 core value contracts."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from motui.core import (
    DEFAULT_THEME,
    GLYPHS,
    Color,
    Constraints,
    Glyphs,
    Insets,
    Measurement,
    Style,
    Theme,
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


def test_default_theme_is_signal_and_terminal_is_a_distinct_opt_in() -> None:
    assert DEFAULT_THEME == Theme() == Theme.signal() == Theme.dark()
    assert Theme.terminal() != Theme()
    assert DEFAULT_THEME.surfaces.base == Style()
    assert DEFAULT_THEME.surfaces.control != Style()
    assert DEFAULT_THEME.controls.focus == Style(bold=True, underline=True, reverse=True)
    assert Theme.signal() == Theme.dark()
    assert Theme.signal() != Theme.terminal()
    assert Theme().version == Theme.signal().version
    assert Theme().version != Theme.terminal().version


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
