"""The Viewport Lab: four hands-on constraint drills.

The scene is deliberately clock-free.  Every number in the readout comes from
retained layout geometry or a public ``ScrollModel``, so a replay is identical.
"""

from __future__ import annotations

from motui.components import (
    Column,
    ColumnSpec,
    Divider,
    Panel,
    Row,
    ScrollView,
    Sized,
    Spacer,
    Split,
    TableModel,
    TableView,
    Tabs,
    Text,
    TextArea,
    TrackSpec,
)
from motui.content import Code
from motui.core import (
    Axis,
    Constraints,
    KeyEvent,
    Measurement,
    Pos,
    Rect,
    Theme,
    WrapMode,
    fit_text,
    visible_width,
)
from motui.scene import Component, Hit, LayoutBox, Node, PaintTarget
from motui.state import State

from ..scene import SceneHost

__all__ = ["LayoutScene", "build_layout"]

_DRILLS = ("split", "dock", "scroll", "wide table")
_SASH_STEPS = 24
_STRIP_WIDTH = 7

_LONG_CODE = '''\
"""uplink.py -- one console, both axes wide."""

UPLINK = {
    "station": "DSN-07",
    "sector": "N-42",
    # One measured line, wider than any pane -- scroll right to its tail:
    "mission": (
        "maintain the deep-space signal through solar wind, reroute packets "
        "across the relay mesh, and recover a clean lock"
    ),
    "relays": {"andromeda": 42, "borealis": 68, "cygnus": 31},
}

def mean_ping(uplink):
    return sum(uplink["relays"].values()) / len(uplink["relays"])
'''

_NOTES = """\
relay checklist
---------------
[ ] confirm DSN-07 carrier lock
[ ] verify the N-42 handoff before the next solar-wind packet
[ ] keep this long note intact: the editor owns its caret and horizontal
    overflow, while the code pane keeps an independent two-axis scroll model
[ ] record the recovered bit-error rate and relay latency
"""

_WIDE_HEADERS = (
    "vessel",
    "home port",
    "tonnage",
    "crew",
    "range nm",
    "launched",
    "flag",
    "cargo",
    "notes",
    "outcome",
)
_WIDE_ROWS: tuple[tuple[str, ...], ...] = (
    (
        "Argo",
        "Iolcus",
        "84",
        "52",
        "1200",
        "1263 BC",
        "Thessaly",
        "wool",
        "heroic complement, one keel",
        "reached Colchis",
    ),
    (
        "Pequod",
        "Nantucket",
        "358",
        "30",
        "18000",
        "1841",
        "United States",
        "oil",
        "three-year whaling cruise",
        "sunk by the white whale",
    ),
    (
        "Nautilus",
        "Nantes",
        "1400",
        "22",
        "25000",
        "1870",
        "France",
        "specimens",
        "electric drive, library aft",
        "circumnavigated",
    ),
    (
        "Endurance",
        "London",
        "348",
        "28",
        "10000",
        "1912",
        "United Kingdom",
        "none",
        "bespoke for polar ice",
        "crushed, all hands saved",
    ),
    (
        "Rainbow",
        "Rotterdam",
        "2600",
        "35",
        "30000",
        "1928",
        "Netherlands",
        "reefer",
        "fast cargo, cold chain",
        "on schedule",
    ),
)

_CODE_ROWS = tuple(_LONG_CODE.splitlines())
_CODE_WIDTH = max((visible_width(line) for line in _CODE_ROWS), default=0) + 3
_CODE_HEIGHT = len(_CODE_ROWS)


def _wide_column(title: str, index: int) -> ColumnSpec[tuple[str, ...]]:
    return ColumnSpec(
        title,
        intrinsic=True,
        overflow="overflow",
        accessor=lambda row: row[index],
        sort_key=lambda row: row[index],
    )


class LayoutScene:
    """A small composite whose body changes with the selected constraint drill."""

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.node = Node(id="layout-scene")
        self._drill = State(0)
        self._sash = State(12)
        self._dock = State("north")
        self._notes = State(_NOTES)

        self.tabs = Tabs(_DRILLS, self._drill, theme=theme)
        self._heading = Row(
            [
                Text(
                    "VIEWPORT LAB",
                    style=theme.content.accent,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
                Text(
                    "· one console, every constraint",
                    style=theme.text.faint,
                    theme=theme,
                    wrap=WrapMode.CLIP,
                ),
            ],
            gap=1,
        )
        self._code = Code(
            _LONG_CODE,
            language="python",
            line_numbers=True,
            wrap=WrapMode.OVERFLOW,
            theme=theme,
        )
        self._code_scroll = ScrollView(
            self._code,
            axes=(Axis.X, Axis.Y),
            scrollbars=True,
            content_width=_CODE_WIDTH,
            content_height=_CODE_HEIGHT,
            theme=theme,
        )
        self._notes_area = TextArea(self._notes, theme=theme)
        self._table = TableView(
            TableModel(_WIDE_ROWS),
            tuple(_wide_column(title, index) for index, title in enumerate(_WIDE_HEADERS)),
            max_rows=len(_WIDE_ROWS),
            theme=theme,
        )
        self._wide_scroll = ScrollView(
            self._table,
            axes=(Axis.X,),
            scrollbars=True,
            content_width=lambda: self._table.natural_width,
            theme=theme,
        )

        self._body: Component = self._make_body()
        self._content = self._make_content()
        self._drill.subscribe(self._geometry_changed)
        self._sash.subscribe(self._geometry_changed)
        self._dock.subscribe(self._geometry_changed)

    @property
    def children(self) -> tuple[Component, ...]:
        return (self._content,)

    @property
    def focus_targets(self) -> tuple[Component, ...]:
        targets: list[Component] = [self.tabs]
        if self.drill == 2:
            targets.extend((self._code_scroll, self._notes_area))
        elif self.drill == 3:
            targets.append(self._wide_scroll)
        return tuple(targets)

    @property
    def drill(self) -> int:
        return self._drill.get()

    @property
    def split(self) -> int:
        return self._sash.get()

    @property
    def dock(self) -> str:
        return self._dock.get()

    @property
    def code_scroll(self) -> ScrollView:
        return self._code_scroll

    @property
    def wide_scroll(self) -> ScrollView:
        return self._wide_scroll

    def enter(self) -> None:
        """Reset every drill and both retained scroll positions."""

        self._drill.set(0)
        self._sash.set(12)
        self._dock.set("north")
        self._notes.set(_NOTES)
        self._code_scroll.scroll_to_row(0)
        self._code_scroll.scroll_to_x(0)
        self._wide_scroll.scroll_to_row(0)
        self._wide_scroll.scroll_to_x(0)
        self._rebuild()
        self.host.set_status("viewport lab · reset")

    def _geometry_changed(self, _value: object) -> None:
        self._rebuild()

    def _rebuild(self) -> None:
        self._body = self._make_body()
        self._content = self._make_content()
        self.node.mark_dirty()
        self.host.refresh_focus()

    def _make_content(self) -> Column:
        return Column(
            [self._heading, self.tabs, self._body, Spacer(height=2)],
            tracks=(
                TrackSpec("fixed", 1),
                TrackSpec("fixed", 1),
                TrackSpec("flex", 1),
                TrackSpec("fixed", 2),
            ),
        )

    def _make_body(self) -> Component:
        if self._drill.get() == 0:
            return self._split_body()
        if self._drill.get() == 1:
            return self._dock_body()
        if self._drill.get() == 2:
            return self._scroll_body()
        return self._wide_body()

    def _share_card(self, name: str) -> Column:
        return Column(
            [
                Text(f"the {name} pane", style=self.theme.content.accent, theme=self.theme),
                Text("weighted share of the available width", theme=self.theme),
                Text("resize me with the arrows", style=self.theme.text.faint, theme=self.theme),
            ],
            gap=1,
        )

    def _split_body(self) -> Split:
        sash = self._sash.get()
        return Split(
            Panel(self._share_card("west"), title="west", theme=self.theme),
            Panel(self._share_card("east"), title="east", theme=self.theme),
            weights=(float(sash), float(_SASH_STEPS - sash)),
            gap=1,
        )

    def _dock_body(self) -> Component:
        side = self._dock.get()
        free = Panel(
            Column(
                [
                    Text(
                        f"docked {side}",
                        style=self.theme.content.accent,
                        theme=self.theme,
                    ),
                    Text("the free area takes the remaining flex track", theme=self.theme),
                ],
                gap=1,
            ),
            title="free area",
            theme=self.theme,
        )
        if side in ("north", "south"):
            strip = Sized(Divider(label=f"dock · {side}", theme=self.theme), height=1)
            children = (strip, free) if side == "north" else (free, strip)
            return Column(
                children,
                tracks=(TrackSpec("fixed", 1), TrackSpec("flex", 1)),
            )
        strip = Sized(
            Panel(
                Text("dock", style=self.theme.content.accent, theme=self.theme),
                title=side,
                padding=0,
                theme=self.theme,
            ),
            width=_STRIP_WIDTH,
        )
        children = (strip, free) if side == "west" else (free, strip)
        return Row(
            children,
            tracks=(TrackSpec("fixed", _STRIP_WIDTH), TrackSpec("flex", 1)),
        )

    def _scroll_body(self) -> Split:
        return Split(
            Panel(
                self._code_scroll,
                title="CODE / TWO-AXIS OVERFLOW",
                theme=self.theme,
            ),
            Panel(
                self._notes_area,
                title="TEXTAREA / EDITABLE OVERFLOW",
                theme=self.theme,
            ),
            weights=(3.0, 2.0),
            gap=1,
        )

    def _wide_body(self) -> Panel:
        return Panel(
            self._wide_scroll,
            title="VESSEL MANIFEST / HORIZONTAL OVERFLOW",
            theme=self.theme,
        )

    def measure(self, constraints: Constraints) -> Measurement:
        return self._content.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        child = self._content.arrange(rect, constraints)
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width <= 0 or box.rect.height <= 0:
            return
        readout = self._readout(box)
        hint = "esc lab · q quit · 1-4 pick the drill · enter reset"
        canvas.write(
            Pos(x=box.rect.x, y=box.rect.bottom - 2),
            fit_text(readout, box.rect.width),
            self.theme.text.faint,
        )
        canvas.write(
            Pos(x=box.rect.x, y=box.rect.bottom - 1),
            fit_text(hint, box.rect.width),
            self.theme.text.faint,
        )

    def _readout(self, box: LayoutBox) -> str:
        body = box.children[0].children[2]
        if self._drill.get() == 0:
            west = body.children[0].rect.width if body.children else 0
            east = body.children[1].rect.width if len(body.children) > 1 else 0
            return f"sash {self._sash.get()}/{_SASH_STEPS} · west {west} / east {east} · ←→ move it"
        if self._drill.get() == 1:
            side = self._dock.get()
            free_index = 1 if side in ("north", "west") else 0
            free = body.children[free_index].rect if body.children else body.rect
            return f"dock {side} · free {free.width} x {free.height} · ↑↓←→ re-dock"
        if self._drill.get() == 2:
            model = self._code_scroll.model
            return (
                f"row {model.offset.get()}/{model.extent.get()}"
                f" · col {model.x_offset.get()}/{model.x_extent.get()}"
                " · arrows walk the file"
            )
        model = self._wide_scroll.model
        return f"col {model.x_offset.get()}/{model.x_extent.get()} · → walks to the last column"

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.children or not box.rect.contains(pos):
            return None
        return self._content.hit_test(box.children[0], pos)

    def tick(self, phase: int, dt: float) -> None:
        del phase, dt

    def on_key(self, event: KeyEvent) -> bool:
        if event.kind == "release":
            return False
        key = event.key
        if key in {"1", "2", "3", "4"}:
            self._drill.set(int(key) - 1)
            self.host.set_status(f"viewport / {_DRILLS[self._drill.get()]}")
            return True
        if key == "enter":
            self.enter()
            return True
        if self._drill.get() == 0:
            if key == "left":
                self._sash.set(max(4, self._sash.get() - 1))
                return True
            if key == "right":
                self._sash.set(min(_SASH_STEPS - 4, self._sash.get() + 1))
                return True
            return False
        if self._drill.get() == 1:
            sides = {"up": "north", "down": "south", "left": "west", "right": "east"}
            if key not in sides:
                return False
            self._dock.set(sides[key])
            self.host.set_status(f"viewport / dock {sides[key]}")
            return True
        if self._drill.get() == 2:
            if key == "left":
                self._code_scroll.scroll_by_x(-4)
                return True
            if key == "right":
                self._code_scroll.scroll_by_x(4)
                return True
            if key in {"up", "down", "pgup", "pgdn", "page_up", "page_down", "home", "end"}:
                self._code_scroll.on_key(event)
                return True
            return False
        if key == "left":
            self._wide_scroll.scroll_by_x(-4)
            return True
        if key == "right":
            self._wide_scroll.scroll_by_x(4)
            return True
        if key in {"up", "down", "home", "end"}:
            self._table.on_key(event)
            return True
        return False


def build_layout(theme: Theme, host: SceneHost) -> Component:
    """Build the static Viewport Lab scene."""

    return LayoutScene(theme, host)
