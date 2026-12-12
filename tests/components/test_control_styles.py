"""Semantic style roles and content-sized control painting contracts."""

from __future__ import annotations

from dataclasses import replace

import pytest

from motui.components import (
    Button,
    Checkbox,
    CheckboxGroup,
    Column,
    Divider,
    Input,
    ProgressBar,
    Radio,
    RadioGroup,
    Tabs,
    Toggle,
)
from motui.core import DEFAULT_THEME, GLYPHS, Glyphs, Rect, Style
from motui.render import Line, Renderer, Segment, Surface
from motui.scene import Component, Scene
from motui.state import State


def _render(component: Component, width: int, height: int = 1) -> Surface:
    tree = Scene(component).layout(Rect(width=width, height=height))
    return Renderer().render(tree, width, height)


def _segment(line: Line, text: str) -> Segment:
    return next(segment for segment in line.segments if segment.text == text)


def test_tabs_use_muted_inactive_and_accent_reverse_selected_styles() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, muted=Style(fg="yellow", dim=True)),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="cyan")),
    )
    surface = _render(Tabs(["One", "Two"], theme=theme), 12)

    selected = next(segment for segment in surface.rows[0].segments if segment.text == "[One]")
    inactive = next(segment for segment in surface.rows[0].segments if segment.text == " Two ")
    assert selected.style == Style(fg="cyan", bold=True, underline=True, reverse=True)
    assert inactive.style == theme.text.muted


def test_button_and_input_only_paint_control_background_over_content() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="green")),
        surfaces=replace(DEFAULT_THEME.surfaces, control=Style(bg="blue")),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="magenta")),
        borders=replace(DEFAULT_THEME.borders, focus=Style(fg="red", reverse=True)),
    )
    button = Button("Go", on_activate=lambda: None, theme=theme)
    field = Input(State("abc"), prompt="> ", theme=theme)
    field.focused = True
    scene = Scene(Column([button, field]))
    tree = scene.layout(Rect(width=12, height=2))
    assert [child.rect.width for child in tree.root.children] == [12, 12]
    surface = Renderer().render(tree, 12, 2)

    button_line, input_line = surface.rows
    assert _segment(button_line, " Go ").style == Style(fg="green", bg="blue")
    assert _segment(button_line, " " * 8).style == Style()

    assert _segment(input_line, "> ").style == Style(fg="magenta", bg="blue")
    assert _segment(input_line, "abc").style == Style(fg="green", bg="blue")
    assert _segment(input_line, " ").style == Style(fg="green", bg="blue", reverse=True)
    assert _segment(input_line, " " * 6).style == Style()

    field.model.select_all()
    surface = Renderer().render(scene.layout(Rect(width=12, height=2)), 12, 2)
    selected = next(segment for segment in surface.rows[1].segments if "abc" in segment.text)
    assert selected.style == Style(fg="green", bg="blue", reverse=True)


def test_input_placeholder_keeps_prompt_accent_and_caret_reverse() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="green"), muted=Style(dim=True)),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="magenta")),
    )
    field = Input(prompt="> ", placeholder="name", theme=theme)
    field.focused = True
    surface = _render(field, 10)

    assert _segment(surface.rows[0], "> ").style == theme.content.accent
    assert _segment(surface.rows[0], "n").style == theme.text.base.merge(theme.text.caret)
    assert _segment(surface.rows[0], "ame").style == theme.text.muted
    assert _segment(surface.rows[0], " " * 4).style == Style()


@pytest.mark.parametrize(
    ("control", "mark"),
    [
        (Checkbox("Label", State(True)), GLYPHS.check_on),
        (Radio("Label", State(True)), GLYPHS.radio_on),
    ],
)
def test_checkbox_and_radio_marks_are_accent_while_labels_stay_base(
    control: Toggle, mark: str
) -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="green")),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="cyan")),
    )
    control.theme = theme
    surface = _render(control, 12)

    assert _segment(surface.rows[0], mark).style == theme.content.accent
    assert _segment(surface.rows[0], " Label").style == theme.text.base


def test_checkbox_group_marks_use_the_accent_role() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="green")),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="cyan")),
    )
    group = CheckboxGroup(["One"], marked=State(frozenset({0})), theme=theme)
    surface = _render(group, 12)

    marker = _segment(surface.rows[0], f"{GLYPHS.prompt} {GLYPHS.check_on}")
    assert marker.style.fg == theme.content.accent.fg
    assert _segment(surface.rows[0], " One").style.fg == theme.text.base.fg


def test_unfocused_radio_group_selection_has_no_row_band() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="green")),
        rows=replace(
            DEFAULT_THEME.rows,
            selected=Style(bg="red", reverse=True),
            active=Style(bg="yellow"),
        ),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="cyan")),
    )
    group = RadioGroup(["One", "Two"], theme=theme)
    surface = _render(group, 12, 2)

    assert _segment(surface.rows[0], GLYPHS.radio_on).style == Style(fg="cyan")
    assert _segment(surface.rows[0], " One").style == theme.text.base
    assert _segment(surface.rows[1], " Two").style == theme.text.base

    group.focused = True
    surface = _render(group, 12, 2)
    assert _segment(surface.rows[0], " One").style == theme.text.base.merge(theme.rows.active)


def test_progress_bar_splits_neutral_label_success_fill_and_faint_empty() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, base=Style(fg="white"), faint=Style(dim=True)),
        status=replace(DEFAULT_THEME.status, success=Style(fg="green")),
        content=replace(DEFAULT_THEME.content, accent=Style(fg="magenta")),
    )
    surface = _render(ProgressBar(State(0.5), width=9, label="Load", theme=theme), 9)

    assert surface.rows[0].text == "Load ██░░"
    assert _segment(surface.rows[0], "Load ").style == theme.text.base
    assert _segment(surface.rows[0], "██").style == theme.status.success
    assert _segment(surface.rows[0], "░░").style == theme.text.faint


def test_divider_keeps_centered_label_but_uses_muted_text_role() -> None:
    theme = replace(
        DEFAULT_THEME,
        text=replace(DEFAULT_THEME.text, muted=Style(fg="yellow", dim=True)),
        chrome=replace(DEFAULT_THEME.chrome, divider=Style(fg="blue")),
    )
    divider = Divider("mid", max_width=9, theme=theme, glyphs=Glyphs(horizontal_rule="-"))
    surface = _render(divider, 9)

    assert surface.rows[0].text == "-- mid --"
    assert _segment(surface.rows[0], "--").style == theme.chrome.divider
    assert _segment(surface.rows[0], " mid ").style == theme.text.muted
