"""A controllable deep-space uplink built from live MotUI data views."""

from __future__ import annotations

import math
from collections.abc import Sequence

from motui.components import (
    Column,
    ColumnSpec,
    List,
    Panel,
    ProgressBar,
    Row,
    Sized,
    Spacer,
    TableModel,
    TableView,
    Text,
    TrackSpec,
)
from motui.content import Sparkline
from motui.core import (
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

__all__ = ["DashboardScene", "build_dashboard"]

_CHANNELS = ("relay-02 / N-42", "relay-04 / K-17", "relay-07 / A-09")
_RELAY_IDS = ("02", "04", "07")
_STAGES = (
    (0, "SIGNAL LOCKED", "nominal"),
    (240, "SOLAR WIND RISING", "interference"),
    (390, "REROUTING TRAFFIC", "reroute"),
    (510, "SIGNAL RECOVERED", "recovery"),
    (660, "SIGNAL LOCKED", "nominal"),
)

RelayRow = tuple[str, str, str]


def _relay_column(title: str, index: int, width: int) -> ColumnSpec[RelayRow]:
    return ColumnSpec(
        title,
        width=width,
        accessor=lambda row: row[index],
        sort_key=lambda row: row[index],
    )


def _relay_rows(channel: int, strength: float, latency: int) -> tuple[RelayRow, ...]:
    return tuple(
        (
            _RELAY_IDS[index],
            str(latency if index == channel else 55 + index * 21 + round(strength * 30)),
            "on" if index == channel else "idle",
        )
        for index in range(len(_CHANNELS))
    )


class DashboardScene:
    """The deep-space story, with all animation derived from the host phase."""

    def __init__(self, theme: Theme, host: SceneHost) -> None:
        self.theme = theme
        self.host = host
        self.node = Node(id="dashboard-scene")
        self._time = State(0)
        self._channel = State(0)
        self._paused = State(False)
        self._stage = State("")
        self._samples: State[Sequence[float]] = State[Sequence[float]](())
        self._signal = State(1.0)
        self._rows: State[Sequence[RelayRow]] = State[Sequence[RelayRow]](_relay_rows(0, 0.0, 42))
        self._summary_text = State("")
        self._events_text = State("awaiting telemetry…")
        self._log: State[tuple[str, ...]] = State(())
        self._incident_at: int | None = None
        self._recovery_at: int | None = None
        self._host_phase = 0
        self._offset = 0
        self._pause_host = 0

        self.spark = Sparkline(
            self._samples,
            height=8,
            marker="braille",
            domain=(0.0, 1.0),
            style=theme.status.success,
            theme=theme,
        )
        self.signal_bar = ProgressBar(self._signal, width=20, label="signal", theme=theme)
        self.relay_list = List(
            _CHANNELS,
            self._channel,
            max_rows=3,
            theme=theme,
            on_change=self._list_channel_changed,
        )
        self.relay_table = TableView(
            TableModel(self._rows),
            (
                _relay_column("id", 0, 4),
                _relay_column("ms", 1, 5),
                _relay_column("state", 2, 7),
            ),
            max_rows=3,
            on_activate=self._relay_activated,
            theme=theme,
        )
        self._summary = Text(
            self._summary_text,
            style=theme.text.muted,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        self._events = Text(
            self._events_text,
            style=theme.text.muted,
            wrap=WrapMode.CLIP,
            theme=theme,
        )
        self._side_panel = Panel(
            Column(
                [
                    self.relay_list,
                    self.signal_bar,
                    Sized(self.relay_table, height=6),
                    self._summary,
                ]
            ),
            title=_CHANNELS[0],
            padding=0,
            theme=theme,
        )
        self._graph_panel = Panel(
            self.spark,
            title="SIGNAL STRENGTH / 4 HZ VISUAL STREAM",
            theme=theme,
        )
        self._top = Row(
            [self._graph_panel, self._side_panel],
            tracks=(TrackSpec("flex", 3), TrackSpec("flex", 2)),
            gap=1,
        )
        self._events_panel = Panel(
            self._events,
            title="MISSION EVENTS / CAUSE AND EFFECT",
            theme=theme,
        )
        self._content = Column(
            [self._top, Spacer(height=1), self._events_panel],
            tracks=(TrackSpec("flex", 1), TrackSpec("fixed", 1), TrackSpec("fixed", 5)),
        )
        self._graph_rect = Rect()
        self._events_rect = Rect()
        self._sync(0, force=True)

    @property
    def children(self) -> tuple[Component, ...]:
        return (self._content,)

    @property
    def paused(self) -> bool:
        return self._paused.get()

    @property
    def channel(self) -> int:
        return self._channel.get()

    @property
    def time(self) -> int:
        return self._time.get()

    @property
    def stage(self) -> str:
        return self._stage.get()

    @property
    def samples(self) -> Sequence[float]:
        return self._samples.get()

    @property
    def log(self) -> Sequence[str]:
        return self._log.get()

    def enter(self) -> None:
        """Reset the story clock, relay, pause state, incident and event log."""

        self._time.set(0)
        self._channel.set(0)
        self._paused.set(False)
        self._incident_at = None
        self._recovery_at = None
        self._host_phase = 0
        self._offset = 0
        self._pause_host = 0
        self._stage.set("")
        self._log.set(())
        self._sync(0, force=True)
        self.node.mark_dirty()
        self.host.set_status("deep space · uplink reset")

    def _story(self, step: int) -> tuple[str, str]:
        cycle = step % 720
        stage = _STAGES[0][1:]
        for start, title, name in _STAGES:
            if cycle >= start:
                stage = (title, name)
        if self._incident_at is not None and step >= self._incident_at:
            if self._recovery_at is None or step < self._recovery_at:
                stage = ("MANUAL INTERFERENCE", "interference")
            elif step - self._recovery_at < 150:
                stage = ("RECOVERING UPLINK", "recovery")
        return stage

    def _strength(self, step: int) -> float:
        cycle = step % 720
        automatic = 0.0
        if 240 <= cycle < 390:
            automatic = min(1.0, (cycle - 240) / 90)
        elif 390 <= cycle < 510:
            automatic = 0.9
        elif 510 <= cycle < 660:
            automatic = max(0.0, 0.9 * (1 - (cycle - 510) / 150))
        manual = 0.0
        if self._incident_at is not None and step >= self._incident_at:
            manual = min(1.0, (step - self._incident_at) / 75)
            if self._recovery_at is not None and step >= self._recovery_at:
                manual *= max(0.0, 1 - (step - self._recovery_at) / 150)
        return max(automatic, manual)

    def _sample(self, step: int) -> float:
        strength = self._strength(step)
        wave = 0.035 * math.sin(step / 38 + self._channel.get()) + 0.018 * math.cos(step / 17)
        return max(0.08, min(1.0, 0.91 - strength * 0.55 + wave))

    def _append(self, text: str) -> None:
        seconds = self._time.get() // 60
        entry = f"{seconds // 60:02d}:{seconds % 60:02d}  {text}"
        self._log.set((*self._log.get(), entry)[-6:])

    def _sync(self, step: int, *, force: bool = False) -> None:
        previous_stage = self._stage.get()
        self._time.set(max(0, step))
        stage, _name = self._story(self._time.get())
        self._stage.set(stage)
        if stage != previous_stage:
            messages = {
                "SIGNAL LOCKED": "signal    lock confirmed · all probes nominal",
                "SOLAR WIND RISING": "solarwind interference rising · watch latency",
                "REROUTING TRAFFIC": "route     traffic moved to relay-04",
                "SIGNAL RECOVERED": "signal    lock recovered · error budget stable",
                "MANUAL INTERFERENCE": "operator  interference injected from console",
                "RECOVERING UPLINK": "operator  recovery sequence engaged",
            }
            self._append(messages.get(stage, "signal    state changed"))
        if not force and self._time.get() % 15 != 0 and stage == previous_stage:
            self.node.mark_dirty(measure=False, arrange=False, paint=True)
            return

        strength = self._strength(self._time.get())
        samples = tuple(self._sample(self._time.get() - index * 15) for index in range(47, -1, -1))
        signal = 1 - strength * 0.58
        latency = round(42 + strength * 104 + self._channel.get() * 13)
        throughput = round(880 - strength * 310 + 28 * math.sin(self._time.get() / 80))
        drops = round(strength * 17)
        self._samples.set(samples)
        self.spark.style = (
            self.theme.status.danger if strength > 0.65 else self.theme.status.success
        )
        self._signal.set(signal)
        self._rows.set(_relay_rows(self._channel.get(), strength, latency))
        self._summary_text.set(f"{throughput}/s · {drops} drop · {latency}ms")
        self._events_text.set("\n".join(self._log.get()[-3:]) or "awaiting telemetry…")
        self._side_panel.title = _CHANNELS[self._channel.get()]
        self.node.mark_dirty(measure=False, arrange=False, paint=True)

    def tick(self, phase: int, dt: float) -> None:
        del dt
        self._host_phase = phase
        if not self._paused.get():
            self._sync(phase - self._offset)

    def _list_channel_changed(self, index: int) -> None:
        self._select_channel(index)

    def _select_channel(self, index: int) -> None:
        channel = index % len(_CHANNELS)
        if self._channel.get() == channel:
            return
        self._channel.set(channel)
        self._sync(self._time.get(), force=True)
        self.host.set_status(f"deep space / {_CHANNELS[channel]}")

    def _relay_activated(self, row: RelayRow) -> None:
        try:
            index = _RELAY_IDS.index(row[0])
        except ValueError:
            return
        self._select_channel(index)
        self.host.toast(f"relay {row[0]} selected", level="info")

    def on_key(self, event: KeyEvent) -> bool:
        if event.kind == "release":
            return False
        key = event.key
        if key == "space":
            paused = not self._paused.get()
            if paused:
                self._pause_host = self._host_phase
            else:
                self._offset += self._host_phase - self._pause_host
            self._paused.set(paused)
            self._sync(self._time.get(), force=True)
            self.host.toast("uplink paused" if paused else "uplink resumed", level="info")
            return True
        if key == "n":
            self._incident_at = self._time.get()
            self._recovery_at = None
            self._sync(self._time.get(), force=True)
            self.host.toast("interference injected", level="warning")
            self.host.set_status("deep space / manual interference")
            return True
        if key == "r":
            if self._incident_at is None:
                self._incident_at = self._time.get()
            self._recovery_at = self._time.get()
            self._sync(self._time.get(), force=True)
            self.host.toast("recovery sequence engaged", level="success")
            self.host.set_status("deep space / recovering uplink")
            return True
        if key in {"left", "up"}:
            self._select_channel(self._channel.get() - 1)
            return True
        if key in {"right", "down"}:
            self._select_channel(self._channel.get() + 1)
            return True
        if key in {"1", "2", "3"}:
            self._select_channel(int(key) - 1)
            return True
        return False

    def measure(self, constraints: Constraints) -> Measurement:
        return self._content.measure(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        content_rect = Rect(
            x=rect.x,
            y=rect.y + min(3, rect.height),
            width=rect.width,
            height=max(0, rect.height - 4),
        )
        child = self._content.arrange(
            content_rect,
            Constraints(max_width=content_rect.width, max_height=content_rect.height),
        )
        if child.children:
            top = child.children[0]
            self._graph_rect = top.children[0].rect if top.children else Rect()
            self._events_rect = child.children[2].rect if len(child.children) > 2 else Rect()
        else:
            self._graph_rect = Rect()
            self._events_rect = Rect()
        return LayoutBox(self, rect, rect, rect, (child,), self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        if box.rect.width <= 0 or box.rect.height <= 0:
            return
        seconds = self._time.get() // 60
        left = " DSN-07 / DEEP SPACE UPLINK"
        right = f"T+{seconds // 60:02d}:{seconds % 60:02d} · CH-{self._channel.get() + 1:02d} "
        gap = box.rect.width - visible_width(left) - visible_width(right)
        if gap >= 1:
            canvas.write(Pos(x=box.rect.x, y=box.rect.y), left, self.theme.content.accent)
            canvas.write(
                Pos(x=box.rect.x + visible_width(left), y=box.rect.y),
                " " * gap,
                self.theme.text.faint,
            )
            canvas.write(
                Pos(x=box.rect.right - visible_width(right), y=box.rect.y),
                right,
                self.theme.text.faint,
            )
        else:
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y),
                fit_text(left + " " + right, box.rect.width),
                self.theme.content.accent,
            )

        stage = self._stage.get()
        style = self.theme.status.success
        if stage in {"SOLAR WIND RISING", "REROUTING TRAFFIC", "RECOVERING UPLINK"}:
            style = self.theme.status.warning
        elif stage == "MANUAL INTERFERENCE":
            style = self.theme.status.danger
        paused = " · PAUSED" if self._paused.get() else ""
        if box.rect.height > 1:
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.y + 1),
                fit_text(f" ● {stage}{paused}", box.rect.width),
                style,
            )
        if box.rect.height > 1:
            canvas.write(
                Pos(x=box.rect.x, y=box.rect.bottom - 1),
                fit_text(
                    "space pause · n/r interfere/recover · ←↑/↓→ relay · esc lab",
                    box.rect.width,
                ),
                self.theme.text.faint,
            )

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.rect.contains(pos):
            return None
        if box.children:
            hit = self._content.hit_test(box.children[0], pos)
            if hit is not None:
                return hit
        if self._graph_rect.contains(pos) or self._events_rect.contains(pos):
            return Hit(self, box, pos)
        return None

    def on_click(self, pos: Pos) -> bool:
        if self._graph_rect.contains(pos):
            self.on_key(KeyEvent("n"))
            return True
        if self._events_rect.contains(pos):
            self.on_key(KeyEvent("r"))
            return True
        return False


def build_dashboard(theme: Theme, host: SceneHost) -> Component:
    """Build the static deep-space uplink scene."""

    return DashboardScene(theme, host)
