"""Small product-math helpers shared by Signal Lab scenes."""

from __future__ import annotations

__all__ = ["ease_out_back"]


def ease_out_back(t: float) -> float:
    """The compact overshoot curve used by discs, bursts and entrances."""

    c1 = 1.70158
    c3 = c1 + 1.0
    u = t - 1.0
    return 1.0 + c3 * u * u * u + c1 * u * u
