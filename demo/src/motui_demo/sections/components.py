"""The Console Foundry scene: live controls beside their generated source."""

from __future__ import annotations

from collections.abc import Callable

from motui.components import (
    Button,
    ButtonSpec,
    Checkbox,
    Column,
    ColumnSpec,
    Dialog,
    Input,
    Padding,
    Panel,
    RadioGroup,
    Row,
    Slider,
    TableModel,
    TableView,
    Tabs,
    Text,
    TrackSpec,
)
from motui.content import Code, RegexHighlighter
from motui.core import Constraints, Insets, KeyEvent, Measurement, Pos, Rect, Style, Theme, WrapMode
from motui.render import Line
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..scene import SceneHost

__all__ = ["build_components"]

_PAGES = ("console", "probes", "actions")
_PROBES: tuple[tuple[str, str, str], ...] = (
    ("andromeda", "42 ms", "0.99"),
    ("borealis", "68 ms", "0.94"),
    ("cygnus", "31 ms", "0.97"),
    ("draco", "91 ms", "0.88"),
    ("europa", "55 ms", "0.96"),
)
_COLUMNS: tuple[ColumnSpec[tuple[str, str, str]], ...] = (
    ColumnSpec("probe", accessor=lambda row: row[0], sort_key=lambda row: row[0]),
    ColumnSpec("ping", accessor=lambda row: row[1], sort_key=lambda row: int(row[1].split()[0])),
    ColumnSpec("lock", accessor=lambda row: row[2], sort_key=lambda row: float(row[2])),
)
_HOT = Style(bold=True)
_TOAST_TICKS = 180


class _SceneInput(Input):
    """Expose read-only pages through the focus capability's disabled flag."""

    @property
    def disabled(self) -> bool:
        return self.read_only


class _PickTable(TableView[tuple[str, str, str]]):
    """Keep the v2 demo's click-to-pick behavior without changing TableView."""

    def on_click(self, pos: Pos) -> bool:
        changed = super().on_click(pos)
        if changed:
            self.activate()
        return changed


class _SourceHighlighter:
    """Highlight Python and bold the lines owned by the focused control."""

    def __init__(
        self,
        theme: Theme,
        owners: Callable[[], tuple[int, ...]],
        focused: Callable[[], int],
    ) -> None:
        self._engine = RegexHighlighter(theme=theme)
        self._owners = owners
        self._focused = focused

    def highlight(self, code: str, lang: str) -> list[Line]:
        lines = self._engine.highlight(code, lang)
        owners = self._owners()
        focused = self._focused()
        return [
            Line(segment.with_style(segment.style.merge(_HOT)) for segment in line.segments)
            if index < len(owners) and owners[index] == focused
            else line
            for index, line in enumerate(lines)
        ]


class _ComponentsScene(Component):
    """Composite scene with page-local controls and a live Code panel."""

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.node = Node()
        self._phase = 0
        self._page = 0
        self._sort_col = -1
        self._focus_owner = 0
        self._toast: tuple[str, int, str] | None = None
        self._dialog: Dialog | None = None
        self._resetting = False
        self._status = State("actions land here")

        self._name = State("DSN-07")
        self._band = State(1)
        self._locked = State(False)
        self._gain = State(6.0)
        self._selected = State[str | None]("andromeda")

        self._tabs = Tabs(
            list(_PAGES),
            state=State(0),
            on_change=self._tab_changed,
            theme=theme,
        )
        self._input = _SceneInput(
            self._name,
            on_change=lambda _text: self._refresh_source(),
            placeholder="callsign…",
            theme=theme,
        )
        self._radio = RadioGroup(
            ["low", "mid", "high"],
            state=self._band,
            on_change=lambda _value: self._refresh_source(),
            theme=theme,
        )
        self._checkbox = Checkbox(
            "lock uplink",
            state=self._locked,
            on_change=lambda _value: self._refresh_source(),
            theme=theme,
        )
        self._slider = Slider(
            self._gain,
            maximum=10,
            width=20,
            on_change=lambda _value: self._refresh_source(),
            theme=theme,
        )
        self._table = _PickTable(
            TableModel(_PROBES, id_key=lambda row: row[0], selected=self._selected),
            _COLUMNS,
            max_rows=None,
            on_activate=self._picked,
            theme=theme,
        )
        self._save = Button(
            "save preset",
            on_activate=lambda: self._notify("preset saved"),
            theme=theme,
        )
        self._confirm = Button("arm uplink…", on_activate=self._open_dialog, theme=theme)

        self._source = self._snippet()
        self._owners = tuple(owner for _text, owner in self._source)
        self._code = Code(
            "\n".join(text for text, _owner in self._source),
            language="python",
            line_numbers=False,
            wrap=WrapMode.CLIP,
            highlighter=_SourceHighlighter(theme, lambda: self._owners, lambda: self._focus_owner),
            theme=theme,
        )
        self._left_col = Column([], gap=1)
        self._left = Panel(
            Padding(self._left_col, insets=Insets(left=1, right=1)),
            title="widgets",
            padding=0,
            theme=theme,
        )
        self._right = Panel(self._code, title="the whole story", theme=theme)
        self._body = Row(
            [self._left, self._right],
            gap=1,
            tracks=(TrackSpec("fixed", 36), TrackSpec("flex", 1)),
        )
        self._heading = Row(
            [
                Text(
                    "CONSOLE FOUNDRY",
                    style=theme.content.accent,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
                Text(
                    "· real controls beside their live source",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
            ],
            gap=1,
        )
        self._status_line = Text(
            self._status,
            style=theme.text.faint,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        self._hint = Text(
            "tab focus · enter activate · s sort · esc menu · q quit",
            style=theme.text.faint,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        self._root = Column(
            [self._heading, self._tabs, self._body, self._status_line, self._hint],
            tracks=(
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
                TrackSpec("flex", 1),
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
            ),
        )
        self._mount_page()

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        return (
            self._tabs,
            self._input,
            self._radio,
            self._checkbox,
            self._slider,
            self._table,
            self._save,
            self._confirm,
        )

    def enter(self) -> None:
        """Restore the first-visit state required by the cached scene shell."""

        self._resetting = True
        try:
            if self._dialog is not None:
                self._dialog.close()
                self._dialog = None
        finally:
            self._resetting = False
        self._phase = 0
        self._page = 0
        self._sort_col = -1
        self._toast = None
        self._status.set("actions land here")
        self.host.clear_toasts()
        self.host.set_status("--")
        self._tabs.state.set(0)
        self._name.set("DSN-07")
        self._band.set(1)
        self._locked.set(False)
        self._gain.set(6.0)
        self._table.model.clear_sort()
        self._table.model.rows.set(_PROBES)
        self._table.select_id("andromeda")
        self._mount_page()
        self._refresh_source()
        self.node.mark_dirty()

    def tick(self, phase: int, dt: float = 0.0) -> None:
        del dt
        self._phase = phase
        if self._toast is not None and phase - self._toast[1] >= _TOAST_TICKS:
            self._toast = None
            self._status.set("actions land here")
            self.host.set_status("--")
            self.node.mark_dirty(measure=False, arrange=False, paint=True)
        self._refresh_focus_source()

    def measure(self, constraints: Constraints) -> Measurement:
        left = min(44, max(30, constraints.max_width * 45 // 100))
        self._body.tracks = (TrackSpec("fixed", left), TrackSpec("flex", 1))
        return self._root.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        left = min(44, max(30, rect.width * 45 // 100))
        self._body.tracks = (TrackSpec("fixed", left), TrackSpec("flex", 1))
        child = self._root.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        return None

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.rect.contains(pos):
            return None
        return self._root.hit_test(box.children[0], pos)

    def on_key(self, event: KeyEvent) -> bool:
        if event.key == "s" and self._page == 1:
            self._sort()
            return True
        return False

    def _tab_changed(self, name: str) -> None:
        self._page = _PAGES.index(name)
        self._mount_page()
        self._refresh_source()
        self.node.mark_dirty()

    def _mount_page(self) -> None:
        console = self._page == 0
        probes = self._page == 1
        self._input.read_only = not console
        self._radio.disabled = not console
        self._checkbox.disabled = not console
        self._slider.disabled = not console
        self._table.disabled = not probes
        self._save.disabled = self._page != 2
        self._confirm.disabled = self._page != 2
        if console:
            children: list[Component] = [
                self._label("callsign"),
                self._input,
                self._label("band"),
                self._radio,
                self._label("link"),
                self._checkbox,
                self._label("gain"),
                self._slider,
            ]
        elif probes:
            children = [self._label("s sorts · enter picks"), self._table]
        else:
            children = [self._label("actions"), self._save, self._confirm]
        self._left_col.children = children
        self._left_col.node.mark_dirty()
        self.host.refresh_focus()

    def _label(self, text: str) -> Text:
        return Text(text, style=self.theme.text.muted, wrap=WrapMode.CLIP, theme=self.theme)

    def _snippet(self) -> list[tuple[str, int]]:
        if self._page == 0:
            return [
                (f"callsign = Input({self._name.get()!r})", 1),
                ("band = RadioGroup(['low', 'mid', 'high'],", 2),
                (f"                 index={self._band.get()})", 2),
                ("lock = Checkbox('lock uplink',", 3),
                (f"          checked={self._locked.get()})", 3),
                (f"gain = Slider({self._gain.get():g}, maximum=10)", 4),
            ]
        if self._page == 1:
            plain = ("probes = Table(rows, headers=['probe', 'ping', 'lock'])", 1)
            if self._sort_col < 0:
                return [plain, ("# 5 live probes · not sorted yet (s sorts)", 1)]
            column = self._table.columns[self._sort_col].title
            return [plain, (f"probes.sort_by({self._sort_col})  # by {column} asc", 1)]
        return [
            ("save = Button('save preset')", 1),
            ("save.take()   # -> a toast", 1),
            ("ask = Dialog(body, title='arm the uplink?',", 2),
            ("             buttons=[('arm signal', 'ok'), ('cancel', None)])", 2),
            ("ask.take()     # -> a toast", 2),
        ]

    def _refresh_source(self) -> None:
        self._source = self._snippet()
        self._owners = tuple(owner for _text, owner in self._source)
        self._code.text = "\n".join(text for text, _owner in self._source)

    def _refresh_focus_source(self) -> None:
        owner = 0
        for index, target in enumerate(self.focus_targets[1:], start=1):
            if getattr(target, "focused", False):
                owner = (
                    index if self._page == 0 else (1 if target in (self._table, self._save) else 2)
                )
                break
        if owner != self._focus_owner:
            self._focus_owner = owner
            self._refresh_source()

    def _sort(self) -> None:
        self._sort_col += 1
        if self._sort_col >= len(_COLUMNS):
            self._sort_col = -1
            self._table.model.clear_sort()
        else:
            self._table.model.sort_by(self._sort_col, _COLUMNS)
        self._refresh_source()
        self.node.mark_dirty()

    def _picked(self, row: tuple[str, str, str]) -> None:
        self._notify(f"picked {row[0]}", "info")

    def _notify(self, message: str, level: str = "success") -> None:
        self._toast = (message, self._phase, level)
        self._status.set(message)
        self.host.toast(message, level=level)
        self.host.set_status(message)
        self.node.mark_dirty()

    def _open_dialog(self) -> None:
        if self._dialog is not None:
            self._dialog.close()
        self._dialog = self.host.show_dialog(
            Text("route DSN-07 through relay-04?", theme=self.theme),
            title="arm the uplink?",
            buttons=(ButtonSpec("arm signal", "ok"), ButtonSpec("cancel")),
            on_close=self._dialog_closed,
        )

    def _dialog_closed(self, value: object | None) -> None:
        self._dialog = None
        if self._resetting:
            return
        if value == "ok":
            self._notify("uplink armed")
        else:
            self._notify("uplink remains safe", "info")


def build_components(theme: Theme, host: SceneHost) -> Component:
    """Build the Console Foundry with public MotUI components only."""

    return _ComponentsScene(theme, host)
