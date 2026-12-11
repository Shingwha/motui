"""The Component Archive scene: a live bench of ordinary MotUI widgets."""

from __future__ import annotations

import math

from motui.components import (
    Align,
    Column,
    ColumnSpec,
    Divider,
    Input,
    Panel,
    ProgressBar,
    Row,
    Slider,
    TableModel,
    TableView,
    Text,
    TreeModel,
    TreeNode,
    TreeView,
)
from motui.content import Markdown
from motui.core import (
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    VerticalAlign,
    WrapMode,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..scene import SceneHost
from ..version import DEMO_BAND

__all__ = ["build_gallery"]

_ROWS: tuple[tuple[str, str], ...] = (
    ("Tree", "fold"),
    ("Table", "grid"),
    ("Slider", "value"),
    ("Input", "type"),
)
_COLUMNS: tuple[ColumnSpec[tuple[str, str]], ...] = (
    ColumnSpec("widget", width=10, accessor=lambda row: row[0]),
    ColumnSpec("role", width=8, accessor=lambda row: row[1]),
)
_MARKDOWN = f"""\
**{DEMO_BAND} in one page**

Every block here is a real widget:

- `Tree` folds
- `Table` selects
- `Slider` steps
- `Input` types
"""


class _GalleryScene(Component):
    """Three-column widget bench with the old demo's partial reset policy."""

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.node = Node()
        self._input_text = State("type here")
        self._slider_value = State(7.0)
        self._progress = State(0.6)
        self._expanded = State(frozenset({"app", "workspace"}))
        self._selected = State[str | None]("Table")

        self._tree = TreeView(
            TreeModel(
                [
                    TreeNode(
                        "app",
                        "app",
                        (
                            TreeNode("shell", "shell"),
                            TreeNode("gallery", "gallery"),
                            TreeNode("inspector", "inspector"),
                        ),
                    ),
                    TreeNode("workspace", "workspace", (TreeNode("runtime", "runtime"),)),
                ],
                expanded=self._expanded,
                selected=State("app"),
            ),
            max_rows=None,
            on_activate=self._tree_activated,
            theme=theme,
        )
        self._table = TableView(
            TableModel(_ROWS, id_key=lambda row: row[0], selected=self._selected),
            _COLUMNS,
            max_rows=None,
            theme=theme,
        )
        self._markdown = Markdown(_MARKDOWN, theme=theme)
        self._progress_bar = ProgressBar(self._progress, label="render", theme=theme)
        self._slider = Slider(self._slider_value, maximum=10, width=20, theme=theme)
        self._input = Input(self._input_text, placeholder="type…", theme=theme)
        self._title = Text(
            "COMPONENT ARCHIVE",
            style=theme.content.accent,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        self._divider = Divider(label="the widget bench", theme=theme)
        self._hint = Text(
            "tab focus · ↑↓ rows · ←→ value · esc menu",
            style=theme.text.faint,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        controls = Column(
            [self._markdown, self._progress_bar, self._slider, self._input],
            gap=0,
        )
        body = Row(
            [
                Panel(self._tree, title="tree", theme=theme),
                Panel(self._table, title="table", theme=theme),
                Panel(controls, title="controls", theme=theme),
            ],
            gap=1,
        )
        self._root = Align(
            Column([self._title, self._divider, body, self._hint], gap=1),
            vertical=VerticalAlign.MIDDLE,
        )

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        return (self._tree, self._table, self._slider, self._input)

    def enter(self) -> None:
        """Reset only focus, input text and table selection, as in v2.1.2."""

        self._input_text.set("type here")
        self._table.select_id("Table")
        self.host.refresh_focus()
        self.node.mark_dirty()

    def tick(self, phase: int, dt: float = 0.0) -> None:
        del dt
        self._progress.set(0.55 + 0.4 * math.sin(phase / 60))

    def measure(self, constraints: Constraints) -> Measurement:
        return self._root.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child = self._root.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.rect.contains(pos):
            return None
        return self._root.hit_test(box.children[0], pos)

    def on_key(self, event: KeyEvent) -> bool:
        del event
        return False

    def _tree_activated(self, node: TreeNode) -> None:
        if node.children:
            self._tree.model.toggle(node.id)


def build_gallery(theme: Theme, host: SceneHost) -> Component:
    """Build the Component Archive with public MotUI components only."""

    return _GalleryScene(theme, host)
