"""Complex MotUI 3 component and overlay contracts."""

from __future__ import annotations

from motui.components import (
    ButtonSpec,
    ColumnSpec,
    ComboBox,
    CommandPalette,
    Dialog,
    Field,
    FindBar,
    Form,
    Input,
    Option,
    Select,
    TableModel,
    TableView,
    Tabs,
    Text,
    TreeModel,
    TreeNode,
    TreeView,
)
from motui.core import KeyEvent, Rect
from motui.interaction import Command, CommandRegistry
from motui.render import Renderer
from motui.runtime import Application
from motui.scene import Scene
from motui.state import State


def test_table_has_default_four_sided_border_and_sorts() -> None:
    model = TableModel([("b", 2), ("a", 1)])
    columns = [ColumnSpec("name", sort_key=lambda row: row[0]), ColumnSpec("value")]
    table = TableView(model, columns)
    tree = Scene(table).layout(Rect(width=20, height=4))
    surface = Renderer().render(tree, 20, 4)
    assert surface.rows[0].text.startswith("┌") and surface.rows[0].text.rstrip().endswith("┐")
    assert surface.rows[-1].text.startswith("└") and surface.rows[-1].text.rstrip().endswith("┘")
    assert model.sort_by(0, columns) is True
    assert model.rows.get()[0][0] == "a"


def test_tree_expands_and_selects_nodes() -> None:
    nodes = [TreeNode("root", "Root", (TreeNode("child", "Child"),))]
    model = TreeModel(nodes, expanded=State(frozenset({"root"})))
    tree = TreeView(model)
    assert [node.id for node, _depth in model.visible()] == ["root", "child"]
    assert tree.on_key(KeyEvent("down")) is True
    assert model.selected.get() == "child"


def test_form_validates_and_submits_explicit_values() -> None:
    name = State("")
    submitted: list[dict[str, object]] = []
    form = Form(
        [
            Field(
                "name",
                Input(name),
                label="Name",
                value=name.get,
                validate=lambda value: "required" if not value else None,
            )
        ],
        on_submit=submitted.append,
    )
    assert form.submit() is False
    assert form.model.errors.get() == {"name": "required"}
    name.set("Ada")
    assert form.submit() is True
    assert submitted == [{"name": "Ada"}]


def test_dialog_renders_as_overlay_and_closes_with_value() -> None:
    closed: list[object | None] = []
    dialog = Dialog(Text("Continue?"), buttons=[ButtonSpec("Yes", True)], on_close=closed.append)
    app = Application(Text("background"))
    app.overlays.add(dialog)
    dialog.open()
    app.render_now(40, 12)
    assert dialog.is_open is True
    assert dialog.handle_event(KeyEvent("enter")) is True
    assert closed == [True]


def test_command_palette_filters_and_executes_commands() -> None:
    calls: list[str] = []
    registry = CommandRegistry()
    registry.add(Command("save", "Save", lambda: calls.append("save")))
    registry.add(Command("quit", "Quit", lambda: calls.append("quit")))
    palette = CommandPalette(registry)
    palette.open()
    assert palette.handle_event(KeyEvent("s", "s")) is True
    assert palette.handle_event(KeyEvent("enter")) is True
    assert calls == ["save"]
    assert palette.is_open is False


def test_find_bar_and_presets_use_typed_state() -> None:
    queries: list[str] = []
    find = FindBar(queries.append)
    find.open()
    find.handle_event(KeyEvent("x", "x"))
    find.handle_event(KeyEvent("enter"))
    assert queries == ["x"]

    none_option = Option("None", None)
    assert none_option.resolved_value is None
    selected = Select([none_option, "Two"])
    assert selected.selected is not None and selected.selected.resolved_value is None
    combo = ComboBox(["alpha", "beta"])
    assert combo.on_key(KeyEvent("a", "a")) is True
    assert combo.on_key(KeyEvent("enter")) is True
    tabs = Tabs(["One", "Two"])
    assert tabs.on_key(KeyEvent("right")) is True
    assert tabs.state.get() == 1
