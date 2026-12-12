"""The LIFE ENGINE biofluorescent theme."""

from __future__ import annotations

from dataclasses import replace

from motui.core import ColorPalette, Style, Theme

__all__ = ["LIFE_THEME"]

_BACKGROUND = "#050B10"
_PANEL = "#08131A"
_RAISED = "#0B1C24"
_BORDER = "#12303A"
_TEXT = "#D7F5F2"
_MUTED = "#6E969B"
_ACCENT = "#4DE8D2"
_FOCUS = "#8FFFF2"
_WARNING = "#F2B84B"
_DANGER = "#E36A6A"

_BASE_THEME = Theme.from_palette(
    ColorPalette(
        ink=Style(fg=_TEXT),
        muted=Style(fg=_MUTED),
        faint=Style(fg=_BORDER),
        line=Style(fg=_BORDER),
        surface=Style(bg=_BACKGROUND),
        surface_raised=Style(bg=_PANEL),
        surface_hover=Style(bg=_RAISED),
        surface_active=Style(bg=_RAISED),
        surface_inactive=Style(bg=_PANEL),
        accent=Style(fg=_ACCENT),
        success=Style(fg="#3BC9A5"),
        warning=Style(fg=_WARNING),
        danger=Style(fg=_DANGER),
        code=Style(fg=_FOCUS),
        heading=Style(fg=_TEXT, bold=True),
        link=Style(fg=_FOCUS, underline=True),
        inline_code=Style(fg=_ACCENT),
        marker=Style(fg=_BORDER),
    )
)

LIFE_THEME: Theme = replace(
    _BASE_THEME,
    text=replace(
        _BASE_THEME.text,
        caret=Style(fg=_FOCUS, bg=_RAISED, reverse=True),
        selection=Style(fg=_FOCUS, bg=_RAISED, reverse=True),
    ),
    borders=replace(_BASE_THEME.borders, focus=Style(fg=_FOCUS, bold=True)),
    controls=replace(
        _BASE_THEME.controls,
        hover=Style(fg=_FOCUS, bg=_RAISED, bold=True, underline=True),
        focus=Style(fg=_FOCUS, bg=_RAISED, bold=True, reverse=True),
    ),
)
