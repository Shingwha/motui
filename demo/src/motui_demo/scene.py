"""Shared scene metadata and the product-level host contract."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from motui.components import ButtonSpec, Dialog
from motui.core import Theme
from motui.render import Line
from motui.scene import Component

__all__ = [
    "PAGE_PHASE",
    "START_PHASE",
    "TICK_HZ",
    "Miniature",
    "SceneFactory",
    "SceneHost",
    "SceneSpec",
]

TICK_HZ = 60
START_PHASE = 0
PAGE_PHASE = 20

Miniature = Callable[[int, int, Theme], Sequence[Line]]


class SceneHost(Protocol):
    """Services a Signal Lab scene may request from the shell."""

    @property
    def seed(self) -> int | None: ...

    def switch(self, name: str) -> None: ...

    def set_theme(self, index: int) -> None: ...

    def cycle_theme(self, step: int = 1) -> None: ...

    def quit(self) -> None: ...

    def toast(self, message: str, *, level: str = "info") -> None: ...

    def clear_toasts(self) -> None: ...

    def set_status(self, note: str) -> None: ...

    def refresh_focus(self) -> None: ...

    def show_dialog(
        self,
        body: Component,
        *,
        title: str,
        buttons: Sequence[ButtonSpec] = (),
        on_close: Callable[[object | None], None] | None = None,
    ) -> Dialog: ...


SceneFactory = Callable[[Theme, SceneHost], Component]


@dataclass(frozen=True, slots=True)
class SceneSpec:
    """One registry entry shared by Home, CLI, palette and snapshots."""

    name: str
    title: str
    blurb: str
    factory: SceneFactory
    keys: tuple[tuple[str, str], ...] = ()
    mini: Miniature | None = None
    preview_phase: int = PAGE_PHASE
    jumpable: bool = True
