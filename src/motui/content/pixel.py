"""Layered sub-cell pixel drawing and braille/half-cell quantization."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from types import MappingProxyType

from ..core import DEFAULT_THEME, Constraints, Measurement, Pos, Rect, Style, Theme
from ..core.style import NONE, Color
from ..render import Line, Renderer, Segment, Surface
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = [
    "Ink",
    "LayerName",
    "Marker",
    "PixelCanvas",
    "PixelLayer",
    "PixelPalette",
    "Raster",
    "quantize",
]

type RGB = tuple[int, int, int]
type SlotColors = tuple[RGB, RGB]
type StyleQuad = tuple[Style, Style, Style, Style]
type Point = tuple[float, float]

_HEAT_LIT = 128
_COOL_AT = 192
_WHITE: RGB = (255, 255, 255)
_BRAILLE_CHARS = tuple(chr(0x2800 + bits) for bits in range(256))
_TOP_MASK = 0x1B
_BOTTOM_MASK = 0xE4


class Marker(StrEnum):
    """The glyph family used to quantize a raster layer."""

    HALF = "half"
    BRAILLE = "braille"


class LayerName(StrEnum):
    """The two named layers, in default quantize priority order."""

    ART = "art"
    FILL = "fill"


@dataclass(frozen=True, slots=True)
class Ink:
    """A semantic palette role and its intensity.

    ``intensity`` is expressed in ``0..1``; values above one are accepted as
    ``0..255`` heat for hosts that already use byte-valued trails.
    """

    role: str | int = "accent"
    intensity: float = 1.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.intensity) or self.intensity < 0:
            raise ValueError("ink intensity must be finite and non-negative")

    @property
    def heat(self) -> int:
        """The byte-valued heat used by the raster."""
        if self.intensity <= 1:
            return round(self.intensity * 255)
        return min(255, round(self.intensity))


def _token_rgb(style: Style, fallback: RGB) -> RGB:
    fg = style.fg
    value = fg.value if isinstance(fg, Color) else fg
    if isinstance(value, tuple):
        return value
    if isinstance(value, str) and len(value) == 7 and value.startswith("#"):
        return (
            int(value[1:3], 16),
            int(value[3:5], 16),
            int(value[5:7], 16),
        )
    return fallback


_FALLBACKS: tuple[RGB, ...] = (
    (83, 200, 240),
    (196, 181, 253),
    (91, 209, 139),
    (242, 193, 78),
    (242, 112, 138),
    (235, 250, 255),
    (139, 149, 167),
    (93, 102, 119),
)


@dataclass(frozen=True, slots=True)
class PixelPalette:
    """Slot colors plus optional semantic role names.

    Each slot owns a ``(main, cool)`` RGB pair.  Fresh ink uses ``main`` and
    cooled ink uses ``cool``; unknown numeric slots render white.  The
    default theme-derived palette retains the eight legacy stage slots and
    adds names for the theme's semantic roles.
    """

    slots: Mapping[int, SlotColors] = field(default_factory=dict[int, SlotColors])
    bg: RGB | None = None
    roles: Mapping[str, int | SlotColors] = field(
        default_factory=dict[str, int | SlotColors]
    )
    _styles: dict[int, StyleQuad] = field(init=False, repr=False, compare=False)
    _fallback: StyleQuad = field(init=False, repr=False, compare=False)
    _role_slots: dict[str, int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        slots: dict[int, SlotColors] = dict(self.slots)
        for slot_id in slots:
            if not 1 <= slot_id <= 255:
                raise ValueError(f"palette slot id must be 1..255, got {slot_id}")
        role_slots: dict[str, int] = {}
        next_slot = max(slots, default=0) + 1
        for raw_name, target in self.roles.items():
            name = raw_name.strip().lower()
            if isinstance(target, int):
                if not 1 <= target <= 255:
                    raise ValueError(f"palette slot id must be 1..255, got {target}")
                role_slots[name] = target
            else:
                if next_slot > 255:
                    raise ValueError("pixel palette has no free slot for role")
                slots[next_slot] = target
                role_slots[name] = next_slot
                next_slot += 1
        styles: dict[int, StyleQuad] = {}
        for slot_id, (main, cool) in slots.items():
            styles[slot_id] = (
                Style(fg=main),
                Style(fg=cool),
                Style(fg=main, bg=self.bg),
                Style(fg=cool, bg=self.bg),
            )
        fallback = (
            Style(fg=_WHITE),
            Style(fg=_WHITE),
            Style(fg=_WHITE, bg=self.bg),
            Style(fg=_WHITE, bg=self.bg),
        )
        public_roles: dict[str, int | SlotColors] = dict(self.roles)
        object.__setattr__(self, "slots", MappingProxyType(slots))
        object.__setattr__(self, "roles", MappingProxyType(public_roles))
        object.__setattr__(self, "_styles", styles)
        object.__setattr__(self, "_fallback", fallback)
        object.__setattr__(self, "_role_slots", role_slots)

    @classmethod
    def from_theme(cls, theme: Theme) -> PixelPalette:
        """Derive the legacy eight-slot palette and semantic role aliases."""
        tokens = (
            theme.content.accent,
            theme.content.inline_code,
            theme.status.success,
            theme.status.warning,
            theme.status.danger,
            theme.content.headings[0],
            theme.text.muted,
            theme.text.faint,
        )
        slots: dict[int, SlotColors] = {}
        for index, (style, fallback) in enumerate(
            zip(tokens, _FALLBACKS, strict=True), start=1
        ):
            main = _token_rgb(style, fallback)
            cool: RGB = (
                round(main[0] * 0.38),
                round(main[1] * 0.38),
                round(main[2] * 0.38),
            )
            slots[index] = (main, cool)
        names = (
            "accent",
            "inline_code",
            "success",
            "warning",
            "danger",
            "heading",
            "muted",
            "faint",
        )
        roles: dict[str, int] = {
            name: index for index, name in enumerate(names, start=1)
        }
        roles.update(
            {
                "info": 1,
                "keyword": 1,
                "link": 1,
                "code": 2,
                "builtin": 2,
                "string": 3,
                "number": 4,
                "comment": 7,
                "marker": 7,
                "quote": 7,
                "base": 6,
                "text": 6,
            }
        )
        return cls(slots=slots, roles=roles)

    def resolve(self, role: str | int) -> int:
        """Resolve a semantic role or numeric slot to a palette slot id."""
        if isinstance(role, int):
            if not 1 <= role <= 255:
                raise ValueError(f"slot must be 1..255, got {role}")
            return role
        name = role.strip().lower()
        try:
            return self._role_slots[name]
        except KeyError:
            if name.isdigit():
                return self.resolve(int(name))
            raise ValueError(f"unknown pixel role {role!r}") from None

    def quad(self, slot: int) -> StyleQuad:
        """The four styles for a slot, with a white fallback."""
        return self._styles.get(slot, self._fallback)

    def tables(self) -> tuple[Mapping[int, StyleQuad], StyleQuad]:
        """The prebuilt style table and fallback used by :func:`quantize`."""
        return MappingProxyType(self._styles), self._fallback


@dataclass(frozen=True, slots=True)
class PixelLayer:
    """One raster and the marker family it quantizes to."""

    raster: Raster
    marker: Marker | str


@lru_cache(maxsize=256)
def _heat_step(amount: int) -> bytes:
    return bytes(value - amount if value > amount else 0 for value in range(256))


class Raster:
    """A mutable ``cols*2`` by ``rows*4`` grid of slot and heat bytes."""

    __slots__ = ("_heat", "_slot", "cols", "height", "rows", "width")

    def __init__(self, cols: int, rows: int) -> None:
        if cols < 0 or rows < 0:
            raise ValueError(f"raster size must be non-negative, got {cols}x{rows}")
        self.cols = cols
        self.rows = rows
        self.width = cols * 2
        self.height = rows * 4
        size = self.width * self.height
        self._slot = bytearray(size)
        self._heat = bytearray(size)

    def at(self, x: float, y: float) -> tuple[int, int]:
        """Return ``(slot, heat)`` at a sub-cell, or ``(0, 0)`` out of range."""
        ix, iy = int(x), int(y)
        if not 0 <= ix < self.width or not 0 <= iy < self.height:
            return (0, 0)
        index = iy * self.width + ix
        return (self._slot[index], self._heat[index])

    def grids(self) -> tuple[memoryview, memoryview]:
        """Read-only ``(slot, heat)`` views for the quantizer."""
        return (
            memoryview(self._slot).toreadonly(),
            memoryview(self._heat).toreadonly(),
        )

    def clear(self) -> None:
        self._slot[:] = bytes(len(self._slot))
        self._heat[:] = bytes(len(self._heat))

    def decay(self, amount: int) -> None:
        if amount <= 0:
            return
        amount = min(255, int(amount))
        self._heat[:] = self._heat.translate(_heat_step(amount))

    def plot(self, x: float, y: float, slot: int = 1, heat: int = 255) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        self._ink(int(x), int(y), slot, heat)

    def erase(self, x: float, y: float) -> None:
        self._erase(int(x), int(y))

    def stamp(
        self, points: Iterable[Point], slot: int = 1, heat: int = 255
    ) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        for x, y in points:
            self._ink(int(x), int(y), slot, heat)

    def line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        slot: int = 1,
        heat: int = 255,
    ) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        ix0, iy0, ix1, iy1 = int(x0), int(y0), int(x1), int(y1)
        dx, dy = abs(ix1 - ix0), -abs(iy1 - iy0)
        sx = 1 if ix0 < ix1 else -1
        sy = 1 if iy0 < iy1 else -1
        err = dx + dy
        while True:
            self._ink(ix0, iy0, slot, heat)
            if ix0 == ix1 and iy0 == iy1:
                return
            step = 2 * err
            if step >= dy:
                err += dy
                ix0 += sx
            if step <= dx:
                err += dx
                iy0 += sy

    def rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        *,
        fill: bool = False,
        slot: int = 1,
        heat: int = 255,
    ) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        x0, x1 = sorted((int(x0), int(x1)))
        y0, y1 = sorted((int(y0), int(y1)))
        left, right = max(0, x0), min(self.width - 1, x1)
        top, bottom = max(0, y0), min(self.height - 1, y1)
        if left > right or top > bottom:
            return
        if fill:
            for y in range(top, bottom + 1):
                self._fill_span(y, left, right, slot, heat)
            return
        for x in range(left, right + 1):
            self._ink(x, top, slot, heat)
            self._ink(x, bottom, slot, heat)
        for y in range(top + 1, bottom):
            self._ink(left, y, slot, heat)
            self._ink(right, y, slot, heat)

    def disc(
        self,
        cx: float,
        cy: float,
        r: float,
        slot: int = 1,
        heat: int = 255,
    ) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        if r <= 0:
            self._ink(int(cx), int(cy), slot, heat)
            return
        top, bottom = max(0, int(cy - r)), min(self.height - 1, int(cy + r))
        for y in range(top, bottom + 1):
            span = r * r - (y - cy) ** 2
            if span < 0:
                continue
            half = math.sqrt(span)
            left, right = max(0, int(cx - half)), min(self.width - 1, int(cx + half))
            if left <= right:
                self._fill_span(y, left, right, slot, heat)

    def ring(
        self,
        cx: float,
        cy: float,
        r: float,
        thickness: int = 1,
        slot: int = 1,
        heat: int = 255,
    ) -> None:
        slot = self._check_slot(slot)
        heat = _clamp_heat(heat)
        if r <= 0:
            return
        thickness = max(1, int(thickness))
        steps = max(32, int(2 * math.pi * r * 2))
        for index in range(steps):
            angle = 2 * math.pi * index / steps
            cos, sin = math.cos(angle), math.sin(angle)
            for offset in range(thickness):
                radius = r + offset - (thickness - 1) / 2
                self._ink(int(cx + radius * cos), int(cy + radius * sin), slot, heat)

    def _check_slot(self, slot: int) -> int:
        if not 1 <= slot <= 255:
            raise ValueError(f"slot must be 1..255, got {slot}")
        return slot

    def _ink(self, x: int, y: int, slot: int, heat: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            index = y * self.width + x
            self._slot[index] = slot
            self._heat[index] = heat

    def _erase(self, x: int, y: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            index = y * self.width + x
            self._slot[index] = 0
            self._heat[index] = 0

    def _fill_span(self, y: int, left: int, right: int, slot: int, heat: int) -> None:
        base = y * self.width
        count = right - left + 1
        self._slot[base + left : base + right + 1] = bytes([slot]) * count
        self._heat[base + left : base + right + 1] = bytes([heat]) * count

    def __repr__(self) -> str:
        return f"Raster({self.cols}x{self.rows})"


def _clamp_heat(heat: int) -> int:
    return max(0, min(255, int(heat)))


def _majority(stats: dict[int, list[int]]) -> tuple[int, int]:
    slot_id, entry = max(
        stats.items(), key=lambda item: (item[1][0], item[1][1], -item[0])
    )
    return slot_id, entry[1]


def quantize(layers: Sequence[PixelLayer], palette: PixelPalette) -> list[Line]:
    """Quantize ordered layers; the first layer with ink owns a cell."""
    if not layers:
        return []
    first = layers[0].raster
    cols, rows = first.cols, first.rows
    grids: list[tuple[memoryview, memoryview, Marker]] = []
    for layer in layers:
        raster = layer.raster
        if raster.cols != cols or raster.rows != rows:
            raise ValueError("quantize layers must share one geometry")
        try:
            marker = Marker(layer.marker)
        except ValueError:
            raise ValueError(f"unknown pixel marker {layer.marker!r}") from None
        slots, heat = raster.grids()
        grids.append((slots, heat, marker))
    styles, fallback = palette.tables()
    width = cols * 2
    offsets = (
        (0x01, 0),
        (0x08, 1),
        (0x02, width),
        (0x10, width + 1),
        (0x04, width * 2),
        (0x20, width * 2 + 1),
        (0x40, width * 3),
        (0x80, width * 3 + 1),
    )
    out: list[Line] = []
    for cy in range(rows):
        row_base = cy * 4 * width
        segments: list[Segment] = []
        run_chars: list[str] = []
        run_style = NONE
        for cx in range(cols):
            char = " "
            style = NONE
            col_base = row_base + cx * 2
            for slot_grid, heat_grid, marker in grids:
                bits = 0
                solo = 0
                solo_count = 0
                peak = 0
                stats: dict[int, list[int]] | None = None
                for bit, offset in offsets:
                    cell = col_base + offset
                    heat = heat_grid[cell]
                    if heat < _HEAT_LIT:
                        continue
                    bits |= bit
                    inked = slot_grid[cell]
                    if solo == 0:
                        solo, solo_count, peak = inked, 1, heat
                    elif inked == solo:
                        solo_count += 1
                        if heat > peak:
                            peak = heat
                    else:
                        if stats is None:
                            stats = {solo: [solo_count, peak]}
                        entry = stats.get(inked)
                        if entry is None:
                            stats[inked] = [1, heat]
                        else:
                            entry[0] += 1
                            if heat > entry[1]:
                                entry[1] = heat
                if not bits:
                    continue
                if marker is Marker.BRAILLE:
                    char = _BRAILLE_CHARS[bits]
                    variant = 0
                else:
                    top_lit = bool(bits & _TOP_MASK)
                    bottom_lit = bool(bits & _BOTTOM_MASK)
                    char = (
                        "\u2588"
                        if top_lit and bottom_lit
                        else "\u2580"
                        if top_lit
                        else "\u2584"
                    )
                    variant = 2
                if stats is None:
                    slot_id = solo
                else:
                    slot_id, peak = _majority(stats)
                quad = styles.get(slot_id, fallback)
                style = quad[variant] if peak >= _COOL_AT else quad[variant + 1]
                break
            if run_chars and style == run_style:
                run_chars.append(char)
                continue
            if run_chars:
                segments.append(
                    Segment._from_sanitized(  # pyright: ignore[reportPrivateUsage]
                        "".join(run_chars), run_style
                    )
                )
            run_chars = [char]
            run_style = style
        if run_chars:
            segments.append(
                Segment._from_sanitized(  # pyright: ignore[reportPrivateUsage]
                    "".join(run_chars), run_style
                )
            )
        out.append(Line._from_known_width(segments, cols))  # pyright: ignore[reportPrivateUsage]
    return out


class PixelCanvas:
    """A two-layer sub-cell canvas: ``art`` over a half-cell ``fill`` layer."""

    def __init__(
        self,
        *,
        width: int = 0,
        height: int = 0,
        marker: Marker | str = Marker.BRAILLE,
        palette: PixelPalette | None = None,
        style: Style | None = None,
        theme: Theme | None = None,
    ) -> None:
        self._width = max(0, int(width))
        self._height = max(0, int(height))
        self._marker = self._check_marker(marker)
        self._theme = theme
        self._auto_palette = palette is None
        self._palette = palette or PixelPalette.from_theme(theme or DEFAULT_THEME)
        self._style = style
        self.node = Node()
        self._art = Raster(self._width, self._height)
        self._fill = Raster(self._width, self._height)
        self._surface_cache: Surface | None = None

    @property
    def width(self) -> int:
        return self._width

    @width.setter
    def width(self, value: int) -> None:
        self.resize(value, self._height)

    @property
    def height(self) -> int:
        return self._height

    @height.setter
    def height(self, value: int) -> None:
        self.resize(self._width, value)

    @property
    def pixel_width(self) -> int:
        return self._width * 2

    @property
    def pixel_height(self) -> int:
        return self._height * 4

    @property
    def marker(self) -> Marker:
        return self._marker

    @marker.setter
    def marker(self, value: Marker | str) -> None:
        marker = self._check_marker(value)
        if marker != self._marker:
            self._marker = marker
            self._invalidate()

    @property
    def palette(self) -> PixelPalette:
        return self._palette

    @palette.setter
    def palette(self, value: PixelPalette) -> None:
        self._palette = value
        self._auto_palette = False
        self._invalidate()

    @property
    def theme(self) -> Theme | None:
        return self._theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        if value == self._theme:
            return
        self._theme = value
        if self._auto_palette:
            self._palette = PixelPalette.from_theme(value or DEFAULT_THEME)
            self._invalidate()

    @property
    def style(self) -> Style | None:
        return self._style

    @style.setter
    def style(self, value: Style | None) -> None:
        if value != self._style:
            self._style = value
            self._invalidate()

    @property
    def layers(self) -> tuple[PixelLayer, ...]:
        """The quantize layers in priority order."""
        return self._layers()

    @staticmethod
    def _check_marker(value: Marker | str) -> Marker:
        try:
            return Marker(value)
        except ValueError:
            raise ValueError(f"marker must be half or braille, got {value!r}") from None

    def _layer(self, layer: LayerName | str) -> Raster:
        try:
            name = LayerName(layer)
        except ValueError:
            raise ValueError(f"unknown pixel layer {layer!r}") from None
        return self._art if name is LayerName.ART else self._fill

    def _layers(self) -> tuple[PixelLayer, ...]:
        return (
            PixelLayer(self._art, self._marker),
            PixelLayer(self._fill, Marker.HALF),
        )

    def _invalidate(self, *, geometry: bool = False) -> None:
        self._surface_cache = None
        self.node.mark_dirty(measure=geometry, arrange=geometry, paint=True)

    def _resolve_ink(
        self,
        slot: int | str | Ink,
        heat: int | None,
        role: str | int | None,
        intensity: float | None,
        ink: Ink | None = None,
    ) -> tuple[int, int]:
        if ink is not None:
            if role is not None or intensity is not None:
                raise TypeError("pass either ink or role/intensity, not both")
            slot = ink
        if isinstance(slot, Ink):
            if role is not None:
                raise TypeError("pass either Ink or role, not both")
            return self._palette.resolve(slot.role), (
                slot.heat if heat is None else _clamp_heat(heat)
            )
        if role is not None:
            if isinstance(slot, str) or (intensity is None and heat is not None):
                raise TypeError("pass either slot/heat or role/intensity, not both")
            amount = 1.0 if intensity is None else float(intensity)
            if not math.isfinite(amount) or amount < 0:
                raise ValueError("ink intensity must be finite and non-negative")
            byte_heat = round(amount * 255) if amount <= 1 else round(amount)
            return self._palette.resolve(role), _clamp_heat(byte_heat)
        if isinstance(slot, str):
            if heat is not None:
                raise TypeError("pass either a role or slot/heat, not both")
            return self._palette.resolve(slot), 255
        return self._palette.resolve(slot), 255 if heat is None else _clamp_heat(heat)

    def resize(self, width: int, height: int) -> None:
        """Resize in cells; a real change rebuilds both layers empty."""
        width, height = max(0, int(width)), max(0, int(height))
        if (width, height) == (self._width, self._height):
            return
        self._width, self._height = width, height
        self._art = Raster(width, height)
        self._fill = Raster(width, height)
        self._invalidate(geometry=True)

    def plot(
        self,
        x: float,
        y: float,
        slot: int | str | Ink = 1,
        *,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).plot(x, y, slot_id, byte_heat)
        self._invalidate()

    def erase(
        self, x: float, y: float, *, layer: LayerName | str = LayerName.ART
    ) -> None:
        self._layer(layer).erase(x, y)
        self._invalidate()

    def stamp(
        self,
        points: Iterable[Point],
        slot: int | str | Ink = 1,
        *,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).stamp(points, slot_id, byte_heat)
        self._invalidate()

    def line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        slot: int | str | Ink = 1,
        *,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).line(x0, y0, x1, y1, slot_id, byte_heat)
        self._invalidate()

    def rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        *,
        fill: bool = False,
        slot: int | str | Ink = 1,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).rect(
            x0, y0, x1, y1, fill=fill, slot=slot_id, heat=byte_heat
        )
        self._invalidate()

    def disc(
        self,
        cx: float,
        cy: float,
        r: float,
        slot: int | str | Ink = 1,
        *,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).disc(cx, cy, r, slot_id, byte_heat)
        self._invalidate()

    def ring(
        self,
        cx: float,
        cy: float,
        r: float,
        thickness: int = 1,
        slot: int | str | Ink = 1,
        *,
        heat: int | None = None,
        role: str | int | None = None,
        intensity: float | None = None,
        ink: Ink | None = None,
        layer: LayerName | str = LayerName.ART,
    ) -> None:
        slot_id, byte_heat = self._resolve_ink(slot, heat, role, intensity, ink)
        self._layer(layer).ring(cx, cy, r, thickness, slot_id, byte_heat)
        self._invalidate()

    def decay(self, amount: int, *, layer: LayerName | str = LayerName.ART) -> None:
        self._layer(layer).decay(amount)
        self._invalidate()

    def clear(self, *, layer: LayerName | str | None = None) -> None:
        """Clear one layer, or every layer when ``layer`` is ``None``."""
        if layer is None:
            self._art.clear()
            self._fill.clear()
        else:
            self._layer(layer).clear()
        self._invalidate(geometry=True)

    def surface(self) -> Surface:
        if self._surface_cache is None:
            rows = quantize(self._layers(), self._palette)
            if self.style is not None:
                rows = [
                    Line(
                        Segment(
                            segment.text,
                            segment.style.merge(self.style),
                            link=segment.link,
                            action=segment.action,
                        )
                        for segment in row.segments
                    )
                    for row in rows
                ]
            self._surface_cache = Surface(width=self._width, rows=tuple(rows))
        return self._surface_cache

    def measure(self, constraints: Constraints) -> Measurement:
        height = self._height
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        return Measurement(
            width=min(self._width, constraints.max_width),
            height=height,
        ).constrain(constraints)

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        Renderer.blit(self.surface(), box.rect, canvas)

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        return None

    def __repr__(self) -> str:
        return (
            f"PixelCanvas({self._width}x{self._height}, "
            f"marker={self._marker.value!r})"
        )
