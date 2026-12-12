"""Theme: terminal-native defaults and palette-derived custom themes.

Ten frozen role groups of :class:`Style` tokens; components read a role token
instead of a palette name. :class:`Theme` and :data:`DEFAULT_THEME` inherit the
terminal's colours. Branded variants are authored with :class:`ColorPalette`
and :meth:`Theme.from_palette`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace

from .style import NONE, Style

__all__ = ["DEFAULT_THEME", "ColorPalette", "Styles", "Theme"]


# ---------------------------------------------------------------------------
# ColorPalette: the custom-colour authoring layer
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ColorPalette:
    """The creation colours a theme is derived from.

    Values may be ANSI colour names or :class:`Color` pairs carrying a
    truecolor value with an ANSI fallback. The defaults are terminal-native.
    """

    ink: Style = NONE
    muted: Style = Style(dim=True)
    faint: Style = Style(dim=True)
    line: Style = NONE
    surface: Style = NONE
    surface_raised: Style = NONE
    surface_hover: Style = NONE
    surface_active: Style = NONE
    surface_inactive: Style = NONE
    accent: Style = Style(fg="blue")
    success: Style = Style(fg="green")
    warning: Style = Style(fg="yellow")
    danger: Style = Style(fg="red")
    code: Style = NONE
    heading: Style = Style(bold=True)
    link: Style = Style(fg="blue", underline=True)
    inline_code: Style = Style(fg="magenta")
    marker: Style = Style(dim=True)


def _inverse_for() -> Style:
    """The text colour that reads on a solid custom accent or dark surface."""
    return Style(fg="#0d1117")


# ---------------------------------------------------------------------------
# Role groups: every field is a Style token, every group is a frozen value
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TextStyles:
    """Foreground text roles."""

    base: Style = NONE
    muted: Style = Style(dim=True)
    faint: Style = Style(dim=True)
    inverse: Style = NONE
    disabled: Style = Style(dim=True)
    caret: Style = Style(reverse=True)
    selection: Style = Style(reverse=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class SurfaceStyles:
    """Background surfaces, from the resting page to the control floor.

    Terminal-native defaults leave page and control surfaces transparent;
    semantic button floors use reverse attributes rather than authored fills.
    """

    base: Style = NONE
    raised: Style = NONE
    hover: Style = NONE
    active: Style = NONE
    selected: Style = NONE
    control: Style = NONE
    accent: Style = Style(reverse=True)
    danger: Style = Style(fg="red", reverse=True)
    inactive: Style = NONE


@dataclass(frozen=True, slots=True, kw_only=True)
class BorderStyles:
    """Frame, grid, focus and danger borders."""

    base: Style = NONE
    grid: Style = NONE
    focus: Style = Style(bold=True, underline=True, reverse=True)
    danger: Style = Style(fg="red")


@dataclass(frozen=True, slots=True, kw_only=True)
class ControlStyles:
    """Interactive control state overlays (no base, no band)."""

    hover: Style = Style(underline=True)
    focus: Style = Style(bold=True, underline=True, reverse=True)
    active: Style = Style(reverse=True)
    disabled: Style = Style(dim=True)

    def overlay(
        self,
        *,
        hovered: bool = False,
        focused: bool = False,
        pressed: bool = False,
        disabled: bool = False,
    ) -> Style:
        """The state overlay a control merges onto its base style:
        ``disabled > pressed > focused > hovered > NONE``."""
        if disabled:
            return self.disabled
        if pressed:
            return self.active
        if focused:
            return self.focus
        if hovered:
            return self.hover
        return NONE


@dataclass(frozen=True, slots=True, kw_only=True)
class RowStyles:
    """Row bands and their state resolution."""

    base: Style = NONE
    hover: Style = Style(underline=True)
    active: Style = Style(reverse=True)
    inactive: Style = Style(dim=True)
    selected: Style = Style(reverse=True)
    marked: Style = Style(underline=True)
    disabled: Style = Style(dim=True)

    def band(
        self,
        *,
        active: bool = False,
        hovered: bool = False,
        focused: bool = True,
        selected: bool = False,
        marked: bool = False,
        disabled: bool = False,
    ) -> Style:
        """The band a row paints: ``disabled > hovered > active (focused ? active :
        inactive) > selected > marked > base``."""
        if disabled:
            return self.disabled
        if hovered:
            return self.hover
        if active:
            return self.active if focused else self.inactive
        if selected:
            return self.selected
        if marked:
            return self.marked
        return self.base


@dataclass(frozen=True, slots=True, kw_only=True)
class StatusStyles:
    """Outcome colours."""

    success: Style = Style(fg="green")
    warning: Style = Style(fg="yellow")
    danger: Style = Style(fg="red")
    info: Style = Style(fg="blue")


@dataclass(frozen=True, slots=True, kw_only=True)
class ContentStyles:
    """Content roles: links, code, headings and inline emphasis."""

    accent: Style = Style(fg="blue")
    link: Style = Style(fg="blue", underline=True)
    code: Style = NONE
    inline_code: Style = Style(fg="magenta")
    headings: tuple[Style, ...] = (
        Style(bold=True, underline=True),
        *(Style(bold=True),) * 5,
    )
    marker: Style = Style(dim=True)
    quote: Style = Style(dim=True)
    strong: Style = Style(bold=True)
    emphasis: Style = Style(italic=True)
    strike: Style = Style(strike=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChromeStyles:
    """The quiet chrome bands: dividers and scrollbars."""

    divider: Style = Style(dim=True)
    scrollbar: Style = Style(dim=True)
    scrollbar_thumb: Style = Style(dim=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class OverlayStyles:
    """Scrim, toast and tooltip bands."""

    scrim: Style = Style(dim=True)
    toast: Style = Style(reverse=True)
    tooltip: Style = Style(reverse=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class SyntaxStyles:
    """Token classes for the syntax highlighter."""

    comment: Style = Style(dim=True, italic=True)
    keyword: Style = Style(fg="blue")
    string: Style = Style(fg="green")
    number: Style = Style(fg="yellow")
    builtin: Style = Style(fg="magenta")


# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Styles:
    """Per-widget role-group overrides; ``None`` inherits the theme group, a
    value replaces it whole."""

    text: TextStyles | None = None
    surfaces: SurfaceStyles | None = None
    borders: BorderStyles | None = None
    controls: ControlStyles | None = None
    rows: RowStyles | None = None
    status: StatusStyles | None = None
    content: ContentStyles | None = None
    chrome: ChromeStyles | None = None
    overlays: OverlayStyles | None = None
    syntax: SyntaxStyles | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Theme:
    """Every semantic style the toolkit renders with, in ten role groups.

    ``Theme()`` is transparent and quiet, using terminal foreground/background
    defaults plus a small set of ANSI colour names. Build custom variants with
    :meth:`from_palette` or ``dataclasses.replace``, never by mutating.
    """

    text: TextStyles = field(default_factory=TextStyles)
    surfaces: SurfaceStyles = field(default_factory=SurfaceStyles)
    borders: BorderStyles = field(default_factory=BorderStyles)
    controls: ControlStyles = field(default_factory=ControlStyles)
    rows: RowStyles = field(default_factory=RowStyles)
    status: StatusStyles = field(default_factory=StatusStyles)
    content: ContentStyles = field(default_factory=ContentStyles)
    chrome: ChromeStyles = field(default_factory=ChromeStyles)
    overlays: OverlayStyles = field(default_factory=OverlayStyles)
    syntax: SyntaxStyles = field(default_factory=SyntaxStyles)

    @property
    def version(self) -> int:
        """A deterministic cache version derived from the theme value."""
        digest = hashlib.blake2b(repr(self).encode("utf-8"), digest_size=8).digest()
        return int.from_bytes(digest, "big")

    def group(self, name: str, styles: Styles | None = None) -> object:
        """The role group ``name``: the ``styles`` override when set, else this
        theme's group."""
        override = getattr(styles, name, None) if styles is not None else None
        return override if override is not None else getattr(self, name)

    def resolve(self, styles: Styles | None = None) -> Theme:
        """Return this theme with every non-``None`` role override applied."""
        if styles is None:
            return self
        groups = {
            name: group
            for name in (
                "text",
                "surfaces",
                "borders",
                "controls",
                "rows",
                "status",
                "content",
                "chrome",
                "overlays",
                "syntax",
            )
            if (group := getattr(styles, name)) is not None
        }
        return replace(self, **groups) if groups else self

    @classmethod
    def from_palette(cls, palette: ColorPalette) -> Theme:
        """Derive every role token from ``palette`` (a pure function).

        The neutral default palette round-trips to ``Theme()``; non-default
        palettes retain their authored surfaces and colours.
        """
        if palette == ColorPalette():
            return cls()
        heading = palette.heading
        return cls(
            text=TextStyles(
                base=palette.ink,
                muted=palette.muted,
                faint=palette.faint,
                inverse=_inverse_for(),
                disabled=palette.faint,
                caret=Style(reverse=True),
                selection=Style(reverse=True),
            ),
            surfaces=SurfaceStyles(
                base=palette.surface,
                raised=palette.surface_raised,
                hover=palette.surface_hover,
                active=palette.surface_active,
                selected=palette.surface_active,
                control=palette.surface_raised,
                accent=Style(bg=palette.accent.fg),
                danger=Style(bg=palette.danger.fg),
                inactive=palette.surface_inactive,
            ),
            borders=BorderStyles(
                base=palette.line,
                grid=palette.line,
                focus=palette.accent,
                danger=palette.danger,
            ),
            controls=ControlStyles(
                hover=Style(bold=True, underline=True),
                focus=Style(bold=True, underline=True, reverse=True),
                active=Style(reverse=True, underline=True),
                disabled=Style(dim=True),
            ),
            rows=RowStyles(
                base=NONE,
                hover=palette.surface_hover,
                active=palette.surface_active,
                inactive=palette.surface_inactive,
                selected=palette.surface_active,
                marked=palette.surface_hover,
                disabled=NONE,
            ),
            status=StatusStyles(
                success=palette.success,
                warning=palette.warning,
                danger=palette.danger,
                info=palette.accent,
            ),
            content=ContentStyles(
                accent=palette.accent,
                link=palette.link,
                code=palette.code,
                inline_code=palette.inline_code,
                headings=(heading.merge(Style(underline=True)), *(heading,) * 5),
                marker=palette.marker,
                quote=palette.line,
                strong=Style(bold=True),
                emphasis=Style(italic=True),
                strike=Style(strike=True),
            ),
            chrome=ChromeStyles(
                divider=palette.line,
                scrollbar=palette.faint,
                scrollbar_thumb=palette.muted,
            ),
            overlays=OverlayStyles(
                scrim=Style(dim=True),
                toast=palette.surface_raised,
                tooltip=palette.surface_raised,
            ),
            syntax=SyntaxStyles(
                comment=palette.muted.merge(Style(italic=True)),
                keyword=palette.accent,
                string=palette.success,
                number=palette.warning,
                builtin=palette.inline_code,
            ),
        )


#: The shipped theme: what every component falls back to. It is identical to
#: ``Theme()`` and inherits the terminal's foreground and background.
DEFAULT_THEME = Theme()
