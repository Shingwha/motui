"""The version the showcase displays, read from its distribution metadata."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

__all__ = ["DEMO_BAND", "DEMO_VERSION"]


def _detected_version() -> str:
    try:
        return version("motui-demo")
    except PackageNotFoundError:
        return "3.0.0"


DEMO_VERSION = _detected_version()
DEMO_BAND = ".".join(DEMO_VERSION.split(".")[:2])
