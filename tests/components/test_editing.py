"""Grapheme editing, input keyboards, painting, and viewport contracts."""

from __future__ import annotations

from motui.components import Input, TextArea
from motui.components.editing import TextEditModel, grapheme_boundaries
from motui.core import GLYPHS, Constraints, KeyEvent, PasteEvent, Pos, Rect, seat
from motui.render import Renderer
from motui.scene import Scene
from motui.state import State


def test_text_edit_model_moves_and_deletes_by_grapheme() -> None:
    text = "A👩\u200d💻B\u0301🇨🇳"
    assert grapheme_boundaries(text) == (0, 1, 4, 6, 8)
    model = TextEditModel(State(text))
    assert model.caret == 8
    assert model.move_left() is True
    assert model.caret == 6
    assert model.delete_backward() is True
    assert model.text == "A👩\u200d💻🇨🇳"
    assert model.caret == 4
    assert model.delete_backward() is True
    assert model.text == "A🇨🇳"
    assert model.caret == 1
    assert model.delete_backward() is True
    assert model.text == "🇨🇳"


def test_text_edit_model_selection_insert_and_history_restore_caret() -> None:
    model = TextEditModel()
    assert model.set_text("abc") is True
    model.move(-2)
    model.move_right(extend=True)
    assert model.selection == (1, 2)
    assert model.selected_text == "b"
    assert model.insert("X") is True
    assert model.text == "aXc"
    assert model.caret == 2
    assert model.selection is None
    assert model.undo() is True
    assert model.text == "abc"
    assert model.selection == (1, 2)
    assert model.redo() is True
    assert model.text == "aXc"


def test_text_edit_model_external_state_clamps_caret_to_grapheme() -> None:
    state = State("abc")
    model = TextEditModel(state)
    state.set("a👩\u200d💻")
    assert model.text == "a👩\u200d💻"
    assert model.caret == 1
    assert model.selection is None


def test_text_edit_model_home_end_and_set_text() -> None:
    model = TextEditModel()
    model.set_text("ab\ncd")
    assert model.caret == 5
    assert model.home() is True
    assert model.caret == 3
    assert model.end() is True
    assert model.caret == 5
    assert model.document_home() is True
    assert model.caret == 0
    assert model.select_all() is True
    assert model.selection == (0, 5)


def test_input_default_prompt_uses_glyph_seat() -> None:
    assert Input().prompt == seat(GLYPHS.prompt)


def test_input_supports_navigation_delete_and_selection_shortcuts() -> None:
    state = State("abc")
    field = Input(state, prompt="")
    assert field.on_key(KeyEvent("left")) is True
    assert field.caret == 2
    assert field.on_key(KeyEvent("home")) is True
    assert field.caret == 0
    assert field.on_key(KeyEvent("end")) is True
    assert field.caret == 3
    assert field.on_key(KeyEvent("delete")) is True
    assert state.get() == "abc"
    assert field.on_key(KeyEvent("left")) is True
    assert field.on_key(KeyEvent("delete")) is True
    assert state.get() == "ab"

    assert field.on_key(KeyEvent("c-a")) is True
    assert field.selection == (0, 2)
    assert field.on_key(KeyEvent("backspace")) is True
    assert state.get() == ""
    assert field.on_key(KeyEvent("c-z")) is True
    assert state.get() == "ab"
    assert field.on_key(KeyEvent("c-y")) is True
    assert state.get() == ""


def test_input_ctrl_u_and_ctrl_k_delete_to_line_edges() -> None:
    state = State("abcdef")
    field = Input(state, prompt="")
    field.model.set_caret(3)
    assert field.on_key(KeyEvent("c-u")) is True
    assert state.get() == "def"
    field.model.set_caret(0)
    assert field.on_key(KeyEvent("c-k")) is True
    assert state.get() == ""


def test_input_ignores_release_and_read_only_blocks_edits() -> None:
    state = State("abc")
    field = Input(state, prompt="", read_only=True)
    assert field.on_key(KeyEvent("x", "x", kind="release")) is False
    assert field.on_key(KeyEvent("x", "x")) is True
    assert field.on_key(KeyEvent("backspace")) is True
    assert field.on_key(KeyEvent("c-a")) is True
    assert field.on_key(KeyEvent("c-z")) is True
    assert field.on_paste(PasteEvent("d")) is False
    assert state.get() == "abc"
    assert field.on_key(KeyEvent("left")) is True
    assert field.caret == 0


def test_input_paste_normalizes_every_newline_form() -> None:
    state = State("")
    field = Input(state, prompt="")
    assert field.on_paste(PasteEvent("a\r\nb\rc\nd")) is True
    assert state.get() == "a b c d"


def test_input_click_docks_caret_using_display_columns() -> None:
    field = Input(State("a界b"), prompt="> ")
    field.arrange(Rect(width=10, height=1), Constraints(max_width=10, max_height=1))
    assert field.on_click(Pos(x=4, y=0)) is True
    assert field.caret == 1
    assert field.on_click(Pos(x=5, y=0)) is True
    assert field.caret == 2


def test_input_horizontal_viewport_follows_caret() -> None:
    field = Input(State("abcdefghij"), prompt="")
    scene = Scene(field)
    surface = Renderer().render(scene.layout(Rect(width=6, height=1)), 6, 1)
    assert surface.rows[0].text.strip() == "fghij"
    assert field.on_key(KeyEvent("home")) is True
    surface = Renderer().render(scene.layout(Rect(width=6, height=1)), 6, 1)
    assert surface.rows[0].text.strip() == "abcdef"


def test_input_paints_placeholder_selection_and_caret() -> None:
    placeholder = Input(prompt="", placeholder="name")
    surface = Renderer().render(Scene(placeholder).layout(Rect(width=8, height=1)), 8, 1)
    assert "name" in surface.rows[0].text

    field = Input(State("abc"), prompt="")
    field.model.select_all()
    surface = Renderer().render(Scene(field).layout(Rect(width=6, height=1)), 6, 1)
    assert any(
        segment.style.reverse and "abc" in segment.text for segment in surface.rows[0].segments
    )

    field.model.set_caret(1)
    field.focused = True
    surface = Renderer().render(Scene(field).layout(Rect(width=6, height=1)), 6, 1)
    assert any(
        segment.style.reverse and "b" in segment.text for segment in surface.rows[0].segments
    )


def test_text_area_supports_multiline_paste_and_navigation() -> None:
    state = State("")
    area = TextArea(state)
    assert area.on_key(KeyEvent("enter")) is True
    assert area.on_paste(PasteEvent("x")) is True
    assert state.get() == "\nx"
    area.set_text("abcd\nx\nxyz")
    area.model.set_caret(1)
    assert area.on_key(KeyEvent("down")) is True
    assert area.caret == 6
    assert area.on_key(KeyEvent("down")) is True
    assert area.caret == 8
    assert area.on_key(KeyEvent("up")) is True
    assert area.caret == 6
    assert area.on_key(KeyEvent("home")) is True
    assert area.caret == 5
    assert area.on_key(KeyEvent("end")) is True
    assert area.caret == 6


def test_text_area_vertical_viewport_follows_caret() -> None:
    area = TextArea(State("a\nb\nc\nd"))
    scene = Scene(area)
    surface = Renderer().render(scene.layout(Rect(width=8, height=2)), 8, 2)
    assert [row.text.strip() for row in surface.rows] == ["c", "d"]
    assert area.on_key(KeyEvent("c-home")) is True
    surface = Renderer().render(scene.layout(Rect(width=8, height=2)), 8, 2)
    assert [row.text.strip() for row in surface.rows] == ["a", "b"]


def test_text_area_selection_can_cross_lines() -> None:
    state = State("ab\ncd")
    area = TextArea(state)
    area.model.set_caret(1)
    area.model.set_caret(4, 1)
    assert area.selection == (1, 4)
    assert area.on_key(KeyEvent("backspace")) is True
    assert state.get() == "ad"


def test_editor_close_releases_external_state_subscription() -> None:
    state = State("abc")
    model = TextEditModel(state)
    model.close()
    state.set("changed")
    assert model.text == "abc"


def test_editor_accepts_glyphs_and_style_overrides() -> None:
    from motui.core import Glyphs, Style, Styles, TextStyles

    glyphs = Glyphs(prompt=">")
    styles = Styles(text=TextStyles(caret=Style(bold=True)))
    field = Input(glyphs=glyphs, styles=styles)
    area = TextArea(glyphs=glyphs, styles=styles)
    assert field.prompt == "> "
    assert field.theme.text.caret.bold is True
    assert area.glyphs is glyphs
    assert area.theme.text.caret.bold is True


def test_input_ctrl_home_end_accepts_structured_modifiers() -> None:
    field = Input(State("abc"), prompt="")
    assert field.on_key(KeyEvent("home", modifiers=frozenset({"ctrl"}))) is True
    assert field.caret == 0
    assert field.on_key(KeyEvent("end", modifiers=frozenset({"ctrl"}))) is True
    assert field.caret == 3


def test_focused_placeholder_keeps_its_text_under_the_caret() -> None:
    field = Input(prompt="", placeholder="name")
    field.focused = True
    surface = Renderer().render(Scene(field).layout(Rect(width=8, height=1)), 8, 1)
    assert "name" in surface.rows[0].text


def test_text_area_shift_vertical_movement_preserves_selection_anchor() -> None:
    area = TextArea(State("abcd\nx\nxyz"))
    area.model.set_caret(1)
    assert area.on_key(KeyEvent("down", modifiers=frozenset({"shift"}))) is True
    assert area.selection == (1, 6)
    assert area.on_key(KeyEvent("down", modifiers=frozenset({"shift"}))) is True
    assert area.selection == (1, 8)
