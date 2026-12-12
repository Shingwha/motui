"""P1/P2 interaction, virtualization, glyph, and focus regressions."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from motui.components.actions import Slider
from motui.components.basic import Input, Text
from motui.components.data import List, ListModel
from motui.components.feedback import Notice, ShortcutBar, StatusLine, ValidationMessage
from motui.components.form import Field, Form
from motui.components.input import TextArea
from motui.components.overlays import (
    ButtonSpec,
    CommandPalette,
    Dialog,
    FindBar,
    confirm_dialog,
    prompt_dialog,
)
from motui.components.presets import (
    Autocomplete,
    CheckboxGroup,
    ComboBox,
    ContextMenu,
    MenuBar,
    MenuItem,
    MultiSelect,
    NavList,
    RadioGroup,
    Select,
    Tabs,
)
from motui.components.table import ColumnSpec, TableModel, TableView
from motui.components.tree import Tree, TreeModel, TreeNode
from motui.core import (
    Border,
    Constraints,
    Glyphs,
    KeyEvent,
    MouseEvent,
    PasteEvent,
    Pos,
    Rect,
    Styles,
    TextStyles,
    Theme,
    visible_width,
)
from motui.interaction import Command, CommandRegistry, FocusManager, FocusScope
from motui.render import Canvas, Renderer
from motui.runtime import Application
from motui.scene import Scene
from motui.state import State


def test_slider_click_maps_to_value_and_disabled_blocks_input() -> None:
    value = State(0.0)
    slider = Slider(value, minimum=0, maximum=10, step=1, width=11, show_value=False)
    Scene(slider).layout(Rect(width=11, height=1))
    assert slider.on_click(Pos(x=5, y=0)) is True
    assert value.get() == 5
    assert slider.on_click(Pos(x=100, y=0)) is True
    assert value.get() == 10
    slider.disabled = True
    assert slider.on_key(KeyEvent("left")) is False
    assert slider.on_click(Pos(x=0, y=0)) is False
    assert value.get() == 10


def test_slider_uses_value_text_and_glyphs() -> None:
    slider = Slider(
        State(2),
        minimum=0,
        maximum=4,
        step=1,
        width=10,
        value_text=lambda value: f"{value}/4",
        glyphs=Glyphs(slider_track="=", slider_thumb="O"),
    )
    surface = Renderer().render(Scene(slider).layout(Rect(width=10, height=1)), 10, 1)
    assert "O" in surface.rows[0].text
    assert surface.rows[0].text.endswith("2/4")


def test_list_virtualized_click_uses_retained_range_and_empty_is_safe() -> None:
    activated: list[int] = []
    items = List(list(range(10)), max_rows=3, on_activate=activated.append)
    scene = Scene(items)
    scene.layout(Rect(width=8, height=3))
    items.select(6)
    Renderer().render(scene.tree, 8, 3)
    assert items._start == 5
    assert items.on_click(Pos(x=0, y=0)) is True
    assert items.state.get() == 5
    assert activated == [5]
    items.on_hover(Pos(x=0, y=1))
    assert items.hovered == 6
    empty = List([], on_activate=activated.append)
    empty.arrange(Rect(width=8, height=3), Constraints(max_width=8, max_height=3))
    assert empty.on_click(Pos(x=0, y=0)) is False


def test_list_model_keeps_selection_id_when_rows_reorder() -> None:
    @dataclass(frozen=True)
    class Row:
        id: str
        label: str

    rows = State((Row("a", "A"), Row("b", "B")))
    selected: list[str] = []
    model = ListModel(rows, selected=State("b"))
    items = List(model=model, on_select=lambda row: selected.append(row.id))
    items.select(0)
    items.select(1)
    rows.set((Row("b", "B"), Row("a", "A")))
    assert model.selected.get() == "b"
    assert items.state.get() == 0
    assert selected == ["a", "b"]


def test_table_widths_retained_click_wrap_and_sort_cycle() -> None:
    rows = [("a", "one two three"), ("b", "four"), ("c", "five")]
    columns = [
        ColumnSpec("name", width=4, sort_key=lambda row: row[0]),
        ColumnSpec(
            "value",
            intrinsic=True,
            min_width=3,
            max_width=7,
            wrap=True,
            accessor=lambda row: row[1],
        ),
    ]
    model = TableModel(rows)
    table = TableView(model, columns, max_rows=2)
    tree = Scene(table).layout(Rect(width=14, height=7))
    assert table.content_width == 12
    assert table.natural_width >= visible_width("one two three")
    table.select(2)
    Renderer().render(tree, 14, 7)
    start, _stop = table._visible_range(tree.root.rect)
    assert table.on_click(Pos(x=1, y=3)) is True
    assert model.selected.get() == model.id_at(start)
    # Header cycles ascending -> descending -> clear.
    assert table.on_click(Pos(x=1, y=1)) is True
    assert (model.sort_column, model.sort_reverse) == (0, False)
    assert table.on_click(Pos(x=1, y=1)) is True
    assert (model.sort_column, model.sort_reverse) == (0, True)
    assert table.on_click(Pos(x=1, y=1)) is True
    assert model.sort_column is None


def test_table_disabled_and_glyph_border() -> None:
    table = TableView(
        TableModel([("a",)]),
        [ColumnSpec("name"), ColumnSpec("value")],
        disabled=True,
        glyphs=Glyphs(grid=Border.ascii()),
    )
    assert table.on_key(KeyEvent("down")) is False
    surface = Renderer().render(Scene(table).layout(Rect(width=12, height=4)), 12, 4)
    assert surface.rows[0].text.startswith("+")


def test_tree_filter_typeahead_click_and_duplicate_validation() -> None:
    with pytest.raises(ValueError, match="duplicate"):
        TreeModel([TreeNode("a", "A"), TreeNode("a", "Again")])
    nodes = [
        TreeNode("root", "Root", (TreeNode("a", "Alpha"), TreeNode("b", "Beta", disabled=True))),
        TreeNode("other", "Other"),
    ]
    tree = Tree(nodes, expanded=State(frozenset({"root"})), max_rows=2)
    tree.arrange(Rect(width=20, height=2), Constraints(max_width=20, max_height=2))
    assert tree.typeahead("be") is False
    assert tree.typeahead("al") is True
    assert tree.model.selected.get() == "a"
    tree.set_filter("Bet")
    assert [node.id for node, _depth in tree.model.visible()] == ["root", "b"]
    assert tree.select_id("b") is False
    assert tree.model.selected.get() == "root"
    tree.set_filter("")
    tree.select_id("other")
    assert tree.on_click(Pos(x=1, y=1)) is True
    assert tree.model.selected.get() == "other"
    tree.disabled = True
    assert tree.on_key(KeyEvent("down")) is False


@pytest.mark.parametrize(
    "factory",
    [
        lambda: Tabs(["a", "b"]),
        lambda: Select(["a", "b"]),
        lambda: MultiSelect(["a", "b"]),
        lambda: RadioGroup(["a", "b"]),
        lambda: CheckboxGroup(["a", "b"]),
        lambda: NavList(["a", "b"]),
        lambda: ComboBox(["a", "b"]),
    ],
)
def test_presets_accept_clicks_and_hover(factory) -> None:
    control = factory()
    rect = Rect(width=12, height=control.measure(Constraints(max_width=12, max_height=8)).height)
    control.arrange(rect, Constraints(max_width=12, max_height=8))
    assert control.on_click(Pos(x=1, y=0)) is True
    assert control.on_hover(Pos(x=1, y=0)) is (not isinstance(control, ComboBox))


def test_menu_bar_and_context_menu_invoke_commands() -> None:
    calls: list[str] = []
    bar = MenuBar([MenuItem("File", lambda: calls.append("open"))])
    bar.arrange(Rect(width=12, height=2), Constraints(max_width=12, max_height=2))
    from motui.core import Pos

    assert bar.on_click(Pos(x=1, y=0)) is True
    assert bar.menu_open.get() is True
    assert bar.on_click(Pos(x=1, y=1)) is True
    assert calls == ["open"]
    menu = ContextMenu(["Run"], actions=[MenuItem("Run", lambda: calls.append("run"))])
    menu.arrange(Rect(width=8, height=1), Constraints(max_width=8, max_height=1))
    assert menu.on_click(Pos(x=1, y=0)) is True
    assert calls == ["open", "run"]


def test_autocomplete_provider_and_paste() -> None:
    queries: list[str] = []
    control = Autocomplete(
        [],
        suggestion_provider=lambda query: queries.append(query) or [f"{query}-one", f"{query}-two"],
    )
    control.on_paste(PasteEvent("ab"))
    assert queries == ["ab"]
    assert [option.label for option in control._filtered()] == ["ab-one", "ab-two"]


def test_dialog_mouse_buttons_body_paste_focus_trap_and_invalidation() -> None:
    value = State("")
    invalidations: list[bool] = []
    opened: list[bool] = []
    dialog = Dialog(
        Input(value),
        buttons=[ButtonSpec("Cancel"), ButtonSpec("OK", True)],
        on_close=lambda result: None,
        on_open=lambda: opened.append(True),
        on_invalidate=lambda: invalidations.append(True),
    )
    scene = Scene(Text("background"))
    scene.layout(Rect(width=40, height=12))
    dialog.open()
    # Render through the normal overlay path to retain button boxes.
    canvas = Canvas(40, 12)
    dialog.paint(canvas, scene)
    ok = dialog._button_box(1)
    assert ok is not None
    # Hover focuses a button; clicking the body must restore body focus.
    assert (
        dialog.handle_event(MouseEvent(button="none", x=ok.rect.x, y=ok.rect.y, kind="motion"))
        is True
    )
    assert dialog._scope.focused in dialog.buttons
    stack = [dialog._panel_box] if dialog._panel_box is not None else []
    body_box = None
    while stack:
        candidate = stack.pop()
        if candidate.node is dialog.body:
            body_box = candidate
            break
        stack.extend(candidate.children)
    assert body_box is not None
    assert (
        dialog.handle_event(MouseEvent(button="left", x=body_box.rect.x + 1, y=body_box.rect.y))
        is True
    )
    assert dialog._scope.focused is dialog.body
    assert dialog.handle_event(PasteEvent("pasted")) is True
    assert value.get() == "pasted"
    assert dialog.handle_event(KeyEvent("tab")) is True
    first = dialog._scope.focused
    for _ in range(3):
        assert dialog.handle_event(KeyEvent("tab")) is True
    assert dialog._scope.focused is first
    ok = dialog._button_box(1)
    assert ok is not None
    assert dialog.handle_event(MouseEvent(button="left", x=ok.rect.x, y=ok.rect.y)) is True
    assert dialog.is_open is True
    assert dialog.handle_event(
        MouseEvent(button="left", x=ok.rect.x, y=ok.rect.y, kind="release")
    ) is True
    assert dialog.is_open is False
    assert opened == [True]
    assert invalidations


def test_dialog_external_focus_manager_restores_previous_scope() -> None:
    focus = FocusManager()
    background = Input(State(""))
    scope = FocusScope([background])
    focus.push(scope)
    dialog = Dialog(Text("body"), buttons=[ButtonSpec("OK", True)], focus_manager=focus)
    dialog.open()
    assert focus.focused in dialog.buttons
    dialog.close()
    assert focus.focused is background


def test_dialog_consumes_release_and_never_leaks_modal_input() -> None:
    background = Input(State("background"))
    dialog = Dialog(Text("body"), buttons=[ButtonSpec("OK", True)])
    app = Application(background)
    app.overlays.add(dialog)
    dialog.open()
    app.render_now(40, 12)
    focused = app.focus.focused

    assert app.dispatch(KeyEvent("tab")) is True
    first = app.focus.focused
    assert app.dispatch(KeyEvent("tab", kind="release")) is False
    assert app.focus.focused is first
    assert app.dispatch(PasteEvent("LEAK")) is True
    assert background.text.get() == "background"
    assert app.dispatch(MouseEvent(button="wheel_down", x=1, y=1, kind="wheel")) is True
    assert focused is not None


def test_dialog_routes_arrows_to_editable_body_and_shift_tab_backwards() -> None:
    field = Input(State("abc"))
    dialog = Dialog(field, buttons=[ButtonSpec("Cancel"), ButtonSpec("OK", True)])
    dialog.open()
    assert dialog.handle_event(KeyEvent("left")) is True
    assert field.caret == 2
    assert dialog.handle_event(KeyEvent("tab", modifiers=frozenset({"shift"}))) is True
    assert dialog._scope.focused is dialog.buttons[-1]


def test_dialog_text_area_mouse_drag_creates_selection() -> None:
    field = TextArea(State("hello"))
    dialog = Dialog(field)
    scene = Scene(Text("background"))
    scene.layout(Rect(width=40, height=12))
    dialog.open()
    dialog.paint(Canvas(40, 12), scene)
    stack = [dialog._panel_box] if dialog._panel_box is not None else []
    body_box = None
    while stack:
        candidate = stack.pop()
        if candidate.node is field:
            body_box = candidate
            break
        stack.extend(candidate.children)
    assert body_box is not None
    assert dialog.handle_event(
        MouseEvent(button="left", x=body_box.rect.x, y=body_box.rect.y, kind="press")
    ) is True
    assert dialog.handle_event(
        MouseEvent(button="left", x=body_box.rect.x + 3, y=body_box.rect.y, kind="motion")
    ) is True
    assert dialog.handle_event(
        MouseEvent(button="left", x=body_box.rect.x + 3, y=body_box.rect.y, kind="release")
    ) is True
    assert field.selection == (1, 3)


def test_dialog_helpers_and_overlay_paste() -> None:
    results: list[object] = []
    confirm = confirm_dialog("Sure?", on_result=results.append)
    assert len(confirm.buttons) == 3
    prompt = prompt_dialog("Name?", on_result=results.append)
    prompt.open()
    prompt.handle_event(PasteEvent("Ada"))
    prompt.handle_event(KeyEvent("enter"))
    assert results == ["Ada"]
    registry = CommandRegistry()
    registry.add(Command("save", "Save", lambda: None))
    palette = CommandPalette(registry)
    registry.add(Command("insert", "Insert", lambda: None))
    palette.open()
    assert palette.handle_event(PasteEvent("ins")) is True
    assert [command.id for command in palette._filtered()] == ["insert"]
    assert palette.handle_event(PasteEvent("\nert")) is True
    assert palette.query.get() == "insert"
    searches: list[str] = []
    find = FindBar(searches.append)
    find.open()
    find.handle_event(PasteEvent("a\nb"))
    find.handle_event(KeyEvent("enter"))
    assert searches == ["ab"]


def test_multi_select_enter_reports_the_marked_value_list() -> None:
    seen: list[list[object]] = []
    control = MultiSelect(["a", "b"], on_change=seen.append)
    assert control.on_key(KeyEvent("enter")) is True
    assert seen == [[]]


def test_tree_filter_reveals_collapsed_descendants_and_marker_click_only_folds() -> None:
    activated: list[TreeNode] = []
    tree = Tree(
        [TreeNode("root", "Root", (TreeNode("leaf", "Leaf"),))],
        expanded=State(frozenset()),
        on_activate=activated.append,
    )
    tree.arrange(Rect(width=20, height=3), Constraints(max_width=20, max_height=3))
    tree.set_filter("Leaf")
    assert [node.id for node, _depth in tree.model.visible()] == ["root", "leaf"]
    tree.set_filter("")
    tree.select_id("root")
    assert tree.on_click(Pos(x=0, y=0)) is True
    assert activated == []


def test_dialog_forwards_its_glyph_pack_to_the_panel() -> None:
    dialog = Dialog(Text("body"), glyphs=Glyphs(box=Border.ascii()))
    assert dialog.panel.border.top_left == "+"


def test_feedback_uses_visible_width_and_glyphs() -> None:
    notice = Notice(
        "界",
        glyphs=Glyphs(notice_info="!"),
        styles=Styles(text=TextStyles(muted=Theme().text.muted)),
    )
    assert notice.measure(Constraints(max_width=20)).width == visible_width("! 界")
    assert (
        Renderer().render(Scene(notice).layout(Rect(width=4, height=1)), 4, 1).rows[0].text
        == "! 界"
    )
    status = StatusLine(left=["界"], right=["x"])
    Renderer().render(Scene(status).layout(Rect(width=8, height=1)), 8, 1)
    shortcut = ShortcutBar([("Enter", "界")])
    assert shortcut.measure(Constraints(max_width=20)).width == visible_width(" Enter 界 ")
    assert ValidationMessage("界").measure(Constraints(max_width=20)).width == visible_width(
        "\N{MULTIPLICATION SIGN} 界"
    )


def test_form_leaves_tab_to_focus_manager() -> None:
    first, second = Input(State("")), Input(State(""))
    form = Form([Field("a", first), Field("b", second)])
    assert form.on_key(KeyEvent("tab")) is False
    assert form.on_key(KeyEvent("s-tab")) is False
    scope = form.focus_scope()
    assert scope.targets == (first, second)
