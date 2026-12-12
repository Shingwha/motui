"""The curated MotUI 3 root facade is small, explicit, and legacy-free."""

from __future__ import annotations

import motui
import motui.core as core_module
import motui.core.theme as theme_module
from motui import Application, Button, Column, Component, Constraints, Text, Theme
from motui.runtime import auto_theme


def test_root_facade_is_an_explicit_snapshot() -> None:
    assert motui.__all__ == [
        "Application",
        "Button",
        "ButtonKind",
        "Collapsible",
        "Column",
        "Command",
        "CommandPalette",
        "Component",
        "ComponentEvent",
        "Constraints",
        "Dialog",
        "Divider",
        "Field",
        "Flow",
        "Form",
        "Glyphs",
        "Input",
        "List",
        "ListModel",
        "Notice",
        "Option",
        "Panel",
        "RichText",
        "Row",
        "ScrollModel",
        "ScrollView",
        "Select",
        "Sized",
        "Split",
        "StatusLine",
        "Style",
        "Table",
        "Tabs",
        "Text",
        "TextArea",
        "TextEditModel",
        "Theme",
        "TrackSpec",
        "Tree",
    ]


def test_root_facade_exposes_the_representative_application_api() -> None:
    app = Application(Column([Text("MotUI 3"), Button("Quit", on_activate=lambda: None)]))
    assert app.render_surface(40, 6).rows[0].text.startswith("MotUI 3")
    assert Constraints(max_width=40).max_width == 40
    assert Theme() is not None
    assert Component is not None


def test_root_facade_has_no_2x_names() -> None:
    for name in ("App", "Widget", "DEFAULT_THEME", "Styles", "ScrollPanel", "headless_tui"):
        assert not hasattr(motui, name), name


def test_theme_public_api_is_defaults_and_palette_authoring() -> None:
    assert theme_module.__all__ == ["DEFAULT_THEME", "ColorPalette", "Styles", "Theme"]
    assert not hasattr(core_module, "DARK_PALETTE")
    assert not hasattr(core_module, "LIGHT_PALETTE")
    for name in ("dark", "light", "flat", "terminal", "signal", "auto"):
        assert not hasattr(Theme, name), name


def test_auto_theme_ignores_environment_and_returns_terminal_default(monkeypatch) -> None:
    monkeypatch.setenv("TERM_BACKGROUND", "light")
    monkeypatch.setenv("COLORFGBG", "0;15")
    assert auto_theme() == Theme()
    assert auto_theme({"TERM_BACKGROUND": "dark", "COLORFGBG": "15;0"}) == Theme()
