"""Multi-line text input for MotUI 3."""

from __future__ import annotations

from collections.abc import Callable

from ..core import Constraints, Glyphs, Measurement, Styles, Theme, visible_width
from ..state import State
from .editing import TextEditor

__all__ = ["TextArea"]


class TextArea(TextEditor):
    """A multi-line, state-backed editor with selection and viewport following."""

    def __init__(
        self,
        state: State[str] | None = None,
        *,
        on_change: Callable[[str], None] | None = None,
        prompt: str = "",
        secret: bool = False,
        read_only: bool = False,
        max_rows: int | None = None,
        placeholder: str = "",
        theme: Theme | None = None,
        glyphs: Glyphs | None = None,
        styles: Styles | None = None,
    ) -> None:
        super().__init__(
            state,
            on_change=on_change,
            prompt=prompt,
            secret=secret,
            read_only=read_only,
            placeholder=placeholder,
            theme=theme,
            glyphs=glyphs,
            styles=styles,
        )
        self.max_rows = None if max_rows is None else max(0, max_rows)
        self._multiline = True

    def _normalize(self, value: str) -> str:
        return value.replace("\r\n", "\n").replace("\r", "\n")

    def measure(self, constraints: Constraints) -> Measurement:
        lines = self._lines()
        width = max((visible_width(line) for line in lines), default=0)
        if lines and self.prompt:
            width += visible_width(self.prompt)
        height = len(lines)
        if self.max_rows is not None:
            height = min(height, self.max_rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(width=min(width, constraints.max_width), height=height).constrain(
            constraints
        )
