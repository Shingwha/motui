"""Signal Lab scenes built only from MotUI 3 public namespaces."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from motui.components import (
    Button,
    Checkbox,
    Column,
    ColumnSpec,
    Field,
    Form,
    Input,
    List,
    Option,
    Panel,
    ProgressBar,
    RadioGroup,
    Row,
    ScrollView,
    Select,
    Slider,
    Spinner,
    TableModel,
    TableView,
    Text,
    TreeModel,
    TreeNode,
    TreeView,
)
from motui.core import Constraints, KeyEvent, Measurement, Pos, Rect, Style, Theme
from motui.runtime import Application
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

SCENES = ("menu", "components", "layout", "dashboard", "themes", "gallery")
TITLES = {
    "menu": "Signal Lab",
    "components": "Console Foundry",
    "layout": "Viewport Lab",
    "dashboard": "Deep Space",
    "themes": "Skin Lab",
    "gallery": "Component Archive",
}
_SIGNAL = Theme.signal()
_EMBER = replace(
    _SIGNAL,
    content=replace(_SIGNAL.content, accent=Style(fg="#ff8800")),
)
THEMES = (_SIGNAL, _EMBER, Theme.light(), Theme.flat(), Theme.terminal())


class Showcase(Component):
    """A keyboard-first scene shell with global theme and help controls."""

    focusable = True

    def __init__(
        self,
        scene: str = "menu",
        *,
        theme: Theme | None = None,
        phase: int = 0,
        on_quit: Callable[[], None] | None = None,
    ) -> None:
        if scene not in SCENES:
            raise ValueError(f"unknown scene {scene!r}")
        self.scene = State(scene)
        self.theme = State(theme or THEMES[0])
        self.phase = phase
        self.on_quit = on_quit
        self.help_open = False
        self.motion = True
        self.node = Node()
        self._child: Component = self._build()
        self.scene.subscribe(lambda _value: self._rebuild())
        self.theme.subscribe(lambda _value: self._rebuild())

    def _rebuild(self) -> None:
        self._child = self._build()
        self.node.mark_dirty()

    def _build(self) -> Component:
        name = self.scene.get()
        theme = self.theme.get()
        if name == "menu":
            return self._menu(theme)
        if name == "components":
            return self._components(theme)
        if name == "layout":
            return self._layout(theme)
        if name == "dashboard":
            return self._dashboard(theme)
        if name == "themes":
            return self._themes(theme)
        return self._gallery(theme)

    def _menu(self, theme: Theme) -> Component:
        return Column(
            [
                Text("MOTUI / SIGNAL LAB", style=theme.content.accent),
                Text("A living atlas of terminal interfaces", style=theme.text.muted),
                List(SCENES[1:], max_rows=None, on_activate=self.switch, theme=theme),
                Text(
                    "1-6 launch · arrows select · enter open · ctrl+t theme · q quit",
                    style=theme.text.faint,
                ),
            ],
            gap=1,
        )

    def _components(self, theme: Theme) -> Component:
        name = State("DSN-07")
        enabled = State(True)
        gain = State(6.0)
        form = Form(
            [
                Field("callsign", Input(name, theme=theme), label="Callsign", value=name.get),
                Field("lock", Checkbox("Lock uplink", enabled, theme=theme), value=enabled.get),
                Field("band", RadioGroup(["low", "mid", "high"], theme=theme), value=lambda: "mid"),
                Field("gain", Slider(gain, maximum=10, width=24, theme=theme), value=gain.get),
            ],
            on_submit=lambda _values: None,
            theme=theme,
        )
        return Column(
            [form, Button("Run probe", on_activate=lambda: None, theme=theme)],
            gap=1,
        )

    def _layout(self, theme: Theme) -> Component:
        rows = [("alpha", "ok"), ("beta", "warn"), ("gamma", "idle")]
        table = TableView(
            TableModel(rows),
            [
                ColumnSpec("name", width=10, accessor=lambda row: row[0]),
                ColumnSpec("state", width=8, accessor=lambda row: row[1]),
            ],
            max_rows=None,
            theme=theme,
        )
        return Row(
            [
                Panel(
                    Column(
                        [
                            Text("west pane", style=theme.content.accent),
                            Text("split + dock + scroll"),
                        ]
                    ),
                    title="West",
                    theme=theme,
                ),
                Panel(ScrollView(table, height=6), title="East", theme=theme),
            ],
            gap=1,
        )

    def _dashboard(self, theme: Theme) -> Component:
        rows = [("relay-02", 42, "on"), ("relay-04", 76, "idle"), ("relay-06", 97, "idle")]
        table = TableView(
            TableModel(rows),
            [
                ColumnSpec("relay", width=12, accessor=lambda row: row[0]),
                ColumnSpec("ms", width=6, accessor=lambda row: row[1]),
                ColumnSpec("state", width=8, accessor=lambda row: row[2]),
            ],
            max_rows=None,
            theme=theme,
        )
        return Column(
            [
                Panel(table, title="Deep Space Uplink", theme=theme),
                Row(
                    [
                        ProgressBar(State(0.72), width=30, label="signal", theme=theme),
                        Spinner("live", theme=theme),
                    ],
                    gap=1,
                ),
                List(["signal lock confirmed", "relay sweep complete"], max_rows=None, theme=theme),
            ],
            gap=1,
        )

    def _themes(self, theme: Theme) -> Component:
        return Column(
            [
                Text("SKIN LAB / GLOBAL THEME", style=theme.content.accent),
                Text("ctrl+t cycles Signal, Dark, Light, Flat and Terminal"),
                Row(
                    [
                        Button("Primary", on_activate=lambda: None, theme=theme),
                        Checkbox("Enabled", State(True), theme=theme),
                        Select([Option("Low", 1), Option("High", 2)], theme=theme),
                    ],
                    gap=1,
                ),
                Panel(
                    Text("Every scene and control resolves the same role groups."),
                    title="Semantic roles",
                    theme=theme,
                ),
            ],
            gap=1,
        )

    def _gallery(self, theme: Theme) -> Component:
        tree = TreeView(
            TreeModel(
                [
                    TreeNode(
                        "app", "app", (TreeNode("shell", "shell"), TreeNode("gallery", "gallery"))
                    )
                ],
                expanded=State(frozenset({"app"})),
            ),
            max_rows=None,
            theme=theme,
        )
        table = TableView(
            TableModel([("Tree", "fold"), ("Table", "grid"), ("Slider", "value")]),
            [
                ColumnSpec("widget", width=10, accessor=lambda row: row[0]),
                ColumnSpec("role", width=8, accessor=lambda row: row[1]),
            ],
            max_rows=None,
            theme=theme,
        )
        return Row(
            [
                Panel(tree, title="Tree", theme=theme),
                Panel(table, title="Table", theme=theme),
                Panel(
                    Text(" tab focus\n arrows operate\n enter activate"),
                    title="Controls",
                    theme=theme,
                ),
            ],
            gap=1,
        )

    @property
    def title(self) -> str:
        return TITLES[self.scene.get()]

    def switch(self, name: str) -> None:
        if name in SCENES:
            self.scene.set(name)

    def cycle_theme(self, delta: int = 1) -> None:
        index = THEMES.index(self.theme.get())
        self.theme.set(THEMES[(index + delta) % len(THEMES)])

    def tick(self) -> None:
        if self.motion:
            self.phase += 1
            self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def measure(self, constraints: Constraints) -> Measurement:
        return self._child.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child = self._child.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        self._child.paint(box.children[0], canvas)
        if self.help_open and box.rect.width >= 20 and box.rect.height >= 5:
            text = "F1 help · F2 calm · ctrl+t theme · ctrl+p commands · esc back · q quit"
            canvas.write(
                Pos(x=box.rect.x + 1, y=box.rect.bottom - 1),
                text[: box.rect.width - 2],
                self.theme.get().text.muted,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return self._child.hit_test(box.children[0], pos) if box.children else None

    def on_key(self, event: KeyEvent) -> bool:
        key = event.key
        if key in ("q", "ctrl+c"):
            if self.on_quit:
                self.on_quit()
            return True
        if key in ("f1", "?"):
            self.help_open = not self.help_open
            self.node.mark_dirty(measure=False, arrange=False, paint=True)
            return True
        if key == "f2":
            self.motion = not self.motion
            return True
        if key == "ctrl+t":
            self.cycle_theme()
            return True
        if key == "escape":
            self.switch("menu")
            return True
        if len(key) == 1 and key in "123456":
            self.switch(SCENES[int(key) - 1])
            return True
        hook = getattr(self._child, "on_key", None)
        return bool(hook(event)) if hook else True


def scene_text(name: str, *, width: int = 100, height: int = 30, phase: int = 0) -> str:
    """Render one deterministic scene as plain text."""
    showcase = Showcase(name, phase=phase)
    app = Application(showcase)
    surface = app.render_surface(width, height)
    return "\n".join(row.text.rstrip() for row in surface.rows).rstrip()
