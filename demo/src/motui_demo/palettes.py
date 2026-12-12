"""The four global Signal Lab product palettes.

These are Demo-owned themes built through MotUI 3's public
``ColorPalette`` / ``Theme.from_palette`` API.  The kernel default remains
terminal-native and transparent.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from motui.content import PixelPalette
from motui.core import NONE, Color, ColorPalette, Style, Theme

__all__ = ["DEMO_THEMES", "DemoTheme", "pixel_palette", "style_rgb"]


@dataclass(frozen=True, slots=True)
class DemoTheme:
    """One named global theme shown in Skin Lab and the status bar."""

    name: str
    label: str
    note: str
    theme: Theme


def _color(value: str, ansi: str) -> Style:
    return Style(fg=Color(value, ansi=ansi))


def _background(value: str, ansi: str = "black") -> Style:
    return Style(bg=Color(value, ansi=ansi))


def _palette(
    *,
    ink: str,
    muted: str,
    faint: str,
    line: str,
    raised: str,
    hover: str,
    active: str,
    inactive: str,
    accent: str,
    success: str,
    warning: str,
    danger: str,
    secondary: str,
    light: bool = False,
    accent_ansi: str | None = None,
    secondary_ansi: str | None = None,
) -> ColorPalette:
    foreground = "bright_black" if light else "bright_white"
    accent_anchor = accent_ansi or ("cyan" if light else "bright_cyan")
    secondary_anchor = secondary_ansi or ("magenta" if light else "bright_magenta")
    return ColorPalette(
        ink=_color(ink, foreground),
        muted=_color(muted, "bright_black"),
        faint=_color(faint, "bright_black"),
        line=_color(line, "bright_black"),
        surface=_background(inactive, "bright_white" if light else "black"),
        surface_raised=_background(raised, "bright_white" if light else "black"),
        surface_hover=_background(hover, "bright_white" if light else "black"),
        surface_active=_background(active, "bright_white" if light else "black"),
        surface_inactive=_background(inactive, "bright_white" if light else "black"),
        accent=_color(accent, accent_anchor),
        success=_color(success, "green" if light else "bright_green"),
        warning=_color(warning, "yellow" if light else "bright_yellow"),
        danger=_color(danger, "red" if light else "bright_red"),
        code=_color(ink, foreground),
        heading=_color(accent, accent_anchor),
        link=_color(secondary, secondary_anchor),
        inline_code=_color(secondary, secondary_anchor),
        marker=_color(muted, "bright_black"),
    )


def _mono_palette() -> ColorPalette:
    """A transparent monochrome theme with a single phosphor-green accent."""

    accent = Style(fg=Color((141, 255, 154), ansi="bright_green"))
    return ColorPalette(
        ink=NONE,
        muted=Style(dim=True),
        faint=Style(dim=True),
        line=NONE,
        surface=NONE,
        surface_raised=NONE,
        surface_hover=NONE,
        surface_active=Style(reverse=True),
        surface_inactive=NONE,
        accent=accent,
        success=accent,
        warning=Style(fg=Color((255, 209, 102), ansi="bright_yellow")),
        danger=Style(fg=Color((255, 128, 102), ansi="bright_red")),
        code=Style(fg=Color((200, 247, 197), ansi="bright_white")),
        heading=accent.merge(Style(bold=True)),
        link=accent.merge(Style(underline=True)),
        inline_code=Style(fg=Color((200, 247, 197), ansi="bright_white")),
        marker=Style(dim=True),
    )


_BASE_THEMES: tuple[DemoTheme, ...] = (
    DemoTheme(
        "signal",
        "Signal / Cyan",
        "electric cyan, ultraviolet and cold ink",
        Theme.from_palette(
            _palette(
                ink="#e6f4f2",
                muted="#93aeb8",
                faint="#657f8a",
                line="#355765",
                raised="#111e25",
                hover="#17313b",
                active="#1d414d",
                inactive="#0b141a",
                accent="#4de8d2",
                success="#8bea9a",
                warning="#ffd166",
                danger="#ff6b8b",
                secondary="#b7a0ff",
                accent_ansi="bright_cyan",
                secondary_ansi="bright_magenta",
            )
        ),
    ),
    DemoTheme(
        "aurora",
        "Aurora / Violet",
        "violet ionosphere with mint afterglow",
        Theme.from_palette(
            _palette(
                ink="#eee8ff",
                muted="#b3a8d1",
                faint="#7e729e",
                line="#5d4f7d",
                raised="#1e1830",
                hover="#2a2242",
                active="#382d55",
                inactive="#151122",
                accent="#c4a1ff",
                success="#76edc4",
                warning="#ffc47d",
                danger="#ff7eaa",
                secondary="#74d9ff",
                accent_ansi="bright_magenta",
                secondary_ansi="bright_blue",
            )
        ),
    ),
    DemoTheme(
        "paper",
        "Paper / Blueprint",
        "technical ink on a warm drafting sheet",
        Theme.from_palette(
            _palette(
                ink="#18313b",
                muted="#526872",
                faint="#6e8189",
                line="#9aafb2",
                raised="#ede9dd",
                hover="#e5e9e2",
                active="#d5e4df",
                inactive="#f6f3ea",
                accent="#087f8c",
                success="#38761d",
                warning="#9a6100",
                danger="#b42348",
                secondary="#6651a3",
                light=True,
                accent_ansi="cyan",
                secondary_ansi="magenta",
            )
        ),
    ),
    DemoTheme(
        "mono",
        "Mono / Phosphor",
        "transparent terminal colors with phosphor-green accents",
        Theme.from_palette(_mono_palette()),
    ),
)


_SELECTED_COLORS = {
    "signal": "#173b49",
    "aurora": "#342851",
    "paper": "#dde7e1",
}


def _with_selected_theme(item: DemoTheme) -> DemoTheme:
    color = _SELECTED_COLORS.get(item.name)
    if color is None:
        return item
    theme = item.theme
    selected = _background(color, "bright_white" if item.name == "paper" else "black")
    return DemoTheme(
        item.name,
        item.label,
        item.note,
        replace(theme, rows=replace(theme.rows, selected=selected)),
    )


DEMO_THEMES: tuple[DemoTheme, ...] = tuple(_with_selected_theme(item) for item in _BASE_THEMES)


def style_rgb(style: Style, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    """Resolve a theme style to RGB for the demo's pixel palettes."""

    value = style.fg.value if isinstance(style.fg, Color) else style.fg
    if isinstance(value, tuple):
        return (int(value[0]), int(value[1]), int(value[2]))
    if isinstance(value, str) and value.startswith("#") and len(value) == 7:
        return (
            int(value[1:3], 16),
            int(value[3:5], 16),
            int(value[5:7], 16),
        )
    return fallback


def _cool(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return (
        round(color[0] * 0.38),
        round(color[1] * 0.38),
        round(color[2] * 0.38),
    )


def pixel_palette(theme: Theme) -> PixelPalette:
    """The eight-slot palette used by the rhythm and pixel scenes."""

    pairs = (
        style_rgb(theme.content.accent, (77, 232, 210)),
        style_rgb(theme.content.inline_code, (183, 160, 255)),
        style_rgb(theme.status.success, (139, 234, 154)),
        style_rgb(theme.status.warning, (255, 209, 102)),
        style_rgb(theme.status.danger, (255, 107, 139)),
        (235, 250, 255),
        style_rgb(theme.text.muted, (138, 168, 181)),
        style_rgb(theme.text.faint, (82, 108, 124)),
    )
    return PixelPalette(
        slots={index + 1: (color, _cool(color)) for index, color in enumerate(pairs)}
    )
