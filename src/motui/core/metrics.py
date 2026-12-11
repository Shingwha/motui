"""Shared spacing, density, and default-size values for MotUI 3."""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["DEFAULT_METRICS", "Metrics"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Metrics:
    """The small set of layout and density defaults components share."""

    gap: int = 1
    list_rows: int = 8
    table_rows: int = 20
    tree_rows: int = 20
    combo_rows: int = 6
    overlay_width: int = 72
    overlay_height: int = 10
    dialog_margin: int = 2
    scrollbar_width: int = 1


DEFAULT_METRICS = Metrics()
