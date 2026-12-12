"""Panel defaults, Divider decoration, and Collapsible constraint contracts."""

from __future__ import annotations

from dataclasses import replace

from motui.components.basic import Text
from motui.components.containers import Collapsible, Panel
from motui.components.decor import Divider
from motui.core import DEFAULT_THEME, Border, Constraints, Glyphs, Rect, Style
from motui.render import Renderer
from motui.scene import Scene


def test_panel_restores_frame_and_padding_defaults() -> None:
    panel = Panel(Text("ok"))
    assert panel.frame is True
    assert panel.padding == 1
    assert panel.insets.left == 2
    measurement = panel.measure(Constraints(max_width=20, max_height=10))
    assert (measurement.width, measurement.height) == (6, 5)
    tree = Scene(panel).layout(Rect(width=10, height=5))
    inner = tree.root.children[0].rect
    assert (inner.x, inner.y, inner.width, inner.height) == (2, 2, 6, 1)


def test_panel_embeds_title_in_border_and_supports_frame_false() -> None:
    theme = replace(DEFAULT_THEME, text=replace(DEFAULT_THEME.text, base=Style(fg="red")))
    framed = Panel(Text("ok"), title="Info", theme=theme)
    tree = Scene(framed).layout(Rect(width=12, height=4))
    surface = Renderer().render(tree, 12, 4)
    assert surface.rows[0].text == "┌─ Info ───┐"
    assert all(segment.style == theme.borders.base for segment in surface.rows[0].segments)

    open_panel = Panel(Text("ok"), frame=False)
    tree = Scene(open_panel).layout(Rect(width=8, height=4))
    surface = Renderer().render(tree, 8, 4)
    assert "┌" not in "".join(row.text for row in surface.rows)
    assert surface.rows[1].text.startswith(" ok")


def test_panel_title_uses_display_width_and_degrades_in_narrow_frames() -> None:
    wide = Panel(Text("x"), title="面板")
    surface = Renderer().render(Scene(wide).layout(Rect(width=12, height=4)), 12, 4)
    assert surface.rows[0].text == "┌─ 面板 ───┐"

    narrow = Panel(Text("x"), title="long title")
    surface = Renderer().render(Scene(narrow).layout(Rect(width=6, height=1)), 6, 1)
    assert surface.rows[0].text == "┌─ … ┐"
    for width, expected in (
        (1, "┌"),
        (2, "┌┐"),
        (3, "┌─┐"),
        (4, "┌──┐"),
        (5, "┌───┐"),
    ):
        tree = Scene(narrow).layout(Rect(width=width, height=1))
        surface = Renderer().render(tree, width, 1)
        assert surface.rows[0].text == expected


def test_panel_uses_the_glyph_pack_box_border() -> None:
    panel = Panel(Text("ok"), title="Info", glyphs=Glyphs(box=Border.ascii()))
    surface = Renderer().render(Scene(panel).layout(Rect(width=12, height=5)), 12, 5)
    assert surface.rows[0].text == "+- Info ---+"


def test_panel_small_sizes_degrade_without_negative_geometry() -> None:
    panel = Panel(Text("x"), title="long title")
    assert panel.measure(Constraints(max_width=1, max_height=1)).width == 1
    tree = Scene(panel).layout(Rect(width=1, height=1))
    assert tree.root.children[0].rect.width == 0
    assert tree.root.children[0].rect.height == 0
    surface = Renderer().render(tree, 1, 1)
    assert surface.rows[0].text == "┌"
    assert panel.measure(Constraints(max_width=10, max_height=0)).height == 0


def test_divider_uses_chrome_role_glyphs_label_and_max_width() -> None:
    theme = replace(
        DEFAULT_THEME,
        chrome=replace(DEFAULT_THEME.chrome, divider=Style(fg="red")),
    )
    divider = Divider(
        "mid", max_width=9, theme=theme, glyphs=Glyphs(horizontal_rule="-")
    )
    measurement = divider.measure(Constraints(max_width=20, max_height=1))
    assert (measurement.width, measurement.height) == (9, 1)
    tree = Scene(divider).layout(Rect(width=9, height=1))
    surface = Renderer().render(tree, 9, 1)
    assert surface.rows[0].text == "-- mid --"
    assert surface.rows[0].segments[0].style == theme.chrome.divider

    custom = Divider(char="=", max_width=5)
    surface = Renderer().render(Scene(custom).layout(Rect(width=5, height=1)), 5, 1)
    assert surface.rows[0].text == "====="
    assert custom.measure(Constraints(max_width=5, max_height=0)).height == 0


def test_collapsible_uses_shared_glyphs_and_respects_zero_constraints() -> None:
    glyphs = Glyphs(fold_open="+", fold_closed="-")
    section = Collapsible(Text("body"), title="Head", glyphs=glyphs)
    assert section.measure(Constraints(max_width=20)).height == 2
    tree = Scene(section).layout(Rect(width=10, height=2))
    surface = Renderer().render(tree, 10, 2)
    assert surface.rows[0].text.startswith("+ Head")
    assert surface.rows[1].text.strip() == "body"

    section.toggle()
    assert section.measure(Constraints(max_width=20)).height == 1
    tree = Scene(section).layout(Rect(width=10, height=1))
    surface = Renderer().render(tree, 10, 1)
    assert surface.rows[0].text.startswith("- Head")
    assert not tree.root.children
    assert section.measure(Constraints(max_width=10, max_height=0)).height == 0

    section.state.set(True)
    assert section.measure(Constraints(max_width=10, max_height=0)).height == 0
    tree = Scene(section).layout(Rect(width=10, height=1))
    assert not tree.root.children
