"""The curated MotUI 3 root facade is small, explicit, and legacy-free."""

from __future__ import annotations

import motui
from motui import Application, Button, Column, Component, Constraints, Text, Theme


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
    assert Theme.terminal() is not None
    assert Component is not None


def test_root_facade_has_no_2x_names() -> None:
    for name in ("App", "Widget", "DEFAULT_THEME", "Styles", "ScrollPanel", "headless_tui"):
        assert not hasattr(motui, name), name
