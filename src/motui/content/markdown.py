"""A small, dependency-free Markdown renderer."""

from __future__ import annotations

from ..core import Constraints, Measurement, Pos, Rect, Theme
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = ["Markdown"]


class Markdown:
    """Render headings, paragraphs, lists, quotes, and fenced code blocks."""

    def __init__(self, text: str = "", *, theme: Theme | None = None) -> None:
        self.text = text
        self.theme = theme
        self.node = Node()

    def _blocks(self) -> list[tuple[str, str]]:
        blocks: list[tuple[str, str]] = []
        paragraph: list[str] = []
        in_code = False
        code: list[str] = []
        for line in self.text.splitlines():
            if line.startswith("```"):
                if in_code:
                    blocks.append(("code", "\n".join(code)))
                    code = []
                    in_code = False
                else:
                    if paragraph:
                        blocks.append(("paragraph", " ".join(paragraph)))
                        paragraph = []
                    in_code = True
                continue
            if in_code:
                code.append(line)
                continue
            if not line.strip():
                if paragraph:
                    blocks.append(("paragraph", " ".join(paragraph)))
                    paragraph = []
                continue
            if line.startswith("#"):
                if paragraph:
                    blocks.append(("paragraph", " ".join(paragraph)))
                    paragraph = []
                level = len(line) - len(line.lstrip("#"))
                blocks.append(("heading", f"{'#' * min(level, 6)} {line[level:].strip()}"))
            elif line.startswith(">"):
                paragraph.append(line[1:].strip())
            elif line.startswith("- ") or line.startswith("* "):
                if paragraph:
                    blocks.append(("paragraph", " ".join(paragraph)))
                    paragraph = []
                blocks.append(("list", line[2:]))
            else:
                paragraph.append(line.strip())
        if in_code:
            blocks.append(("code", "\n".join(code)))
        if paragraph:
            blocks.append(("paragraph", " ".join(paragraph)))
        return blocks

    def measure(self, constraints: Constraints) -> Measurement:
        rows = sum(
            len(text.splitlines()) if kind == "code" else 1
            for kind, text in self._blocks()
        )
        width = max((len(text) for _kind, text in self._blocks()), default=0)
        return Measurement(width=min(width, constraints.max_width), height=rows)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if self.theme is None:
            from ..core import DEFAULT_THEME

            theme = DEFAULT_THEME
        else:
            theme = self.theme
        y = box.rect.y
        for kind, text in self._blocks():
            if kind == "heading":
                canvas.write(
                    Pos(x=box.rect.x, y=y),
                    text[: box.rect.width],
                    theme.content.headings[0],
                )
                y += 1
            elif kind == "list":
                canvas.write(Pos(x=box.rect.x, y=y), f"• {text}"[: box.rect.width], theme.text.base)
                y += 1
            elif kind == "code":
                for line in text.splitlines():
                    canvas.write(Pos(x=box.rect.x, y=y), line[: box.rect.width], theme.content.code)
                    y += 1
            else:
                canvas.write(Pos(x=box.rect.x, y=y), text[: box.rect.width], theme.text.base)
                y += 1

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None
