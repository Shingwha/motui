"""The one registry driving Home, the palette, CLI pages and snapshots."""

from __future__ import annotations

from motui.core import Theme

from .scene import PAGE_PHASE, SceneHost, SceneSpec
from .sections.components import build_components
from .sections.dashboard import build_dashboard
from .sections.gallery import build_gallery
from .sections.layout import build_layout
from .sections.menu import build_menu
from .sections.preview import PreviewScene
from .sections.themes import build_themes

__all__ = ["JUMPABLE", "SCENES", "SPECS", "SPEC_BY_NAME", "TILES"]


def _preview(
    name: str,
    title: str,
    blurb: str,
    keys: tuple[tuple[str, str], ...] = (),
    *,
    preview_phase: int = PAGE_PHASE,
    jumpable: bool = True,
) -> SceneSpec:
    def factory(theme: Theme, host: SceneHost) -> PreviewScene:
        return PreviewScene(
            SceneSpec(name, title, blurb, factory, keys, preview_phase=preview_phase),
            theme,
            host,
        )

    return SceneSpec(
        name,
        title,
        blurb,
        factory,
        keys,
        preview_phase=preview_phase,
        jumpable=jumpable,
    )


SPECS: tuple[SceneSpec, ...] = (
    _preview(
        "splash",
        "Opening",
        "particle assembly and remixed pixel layers",
        (("enter / any key", "launch"), ("space", "remix layers")),
        preview_phase=240,
        jumpable=False,
    ),
    SceneSpec(
        "menu",
        "Signal Lab",
        "six experiments, one living preview",
        build_menu,
        keys=(
            ("arrows / tab", "select experiment"),
            ("enter / 1-6", "launch"),
            ("g", "component archive"),
            ("esc", "opening"),
        ),
    ),
    SceneSpec(
        "components",
        "Console Foundry",
        "compose a console with real widgets",
        build_components,
        keys=(
            ("tab / shift-tab", "cycle focus"),
            ("arrows / type", "edit controls"),
            ("enter / space", "activate"),
            ("s", "sort probes"),
            ("esc", "close / lab"),
        ),
    ),
    SceneSpec(
        "layout",
        "Viewport Lab",
        "drive constraints, docks and overflow",
        build_layout,
        keys=(("1-4", "select drill"), ("arrows", "adjust geometry"), ("esc", "lab")),
    ),
    _preview(
        "motion",
        "Pulse",
        "a sub-cell rhythm instrument",
        (("space / click", "judge"), ("p", "pause"), ("r", "reset"), ("esc", "lab")),
        preview_phase=96,
    ),
    SceneSpec(
        "dashboard",
        "Deep Space",
        "control a living deep-space uplink",
        build_dashboard,
        keys=(
            ("space", "pause"),
            ("n / r", "interfere / recover"),
            ("arrows / 1-3", "switch relay"),
            ("esc", "lab"),
        ),
    ),
    _preview(
        "terminal",
        "X-Ray",
        "trace input into terminal cells",
        (("arrows", "move probe"), ("enter / space", "emit event"), ("esc", "lab")),
    ),
    SceneSpec(
        "themes",
        "Skin Lab",
        "re-skin the entire Signal Lab",
        build_themes,
        keys=(
            ("1-5 / arrows", "apply global theme"),
            ("c", "compare palettes"),
            ("c-t", "cycle anywhere"),
            ("esc", "lab"),
        ),
    ),
    SceneSpec(
        "gallery",
        "Component Archive",
        "the widget bench in one page",
        build_gallery,
        keys=(("tab", "focus"), ("arrows / type", "operate"), ("esc", "lab")),
    ),
)

SCENES: tuple[str, ...] = tuple(spec.name for spec in SPECS)
JUMPABLE: tuple[str, ...] = tuple(spec.name for spec in SPECS if spec.jumpable)
SPEC_BY_NAME: dict[str, SceneSpec] = {spec.name: spec for spec in SPECS}
TILES: tuple[SceneSpec, ...] = tuple(
    spec
    for spec in SPECS
    if spec.name in {"components", "layout", "motion", "dashboard", "terminal", "themes"}
)
