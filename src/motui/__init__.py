"""MotUI 3: a small, explicit TUI toolkit.

The root package is a curated facade for everyday applications. Complete APIs
live in their owning namespaces: :mod:`motui.core`, :mod:`motui.state`,
:mod:`motui.scene`, :mod:`motui.render`, :mod:`motui.components`,
:mod:`motui.interaction`, :mod:`motui.runtime`, and :mod:`motui.testing`.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("motui")
except PackageNotFoundError:  # pragma: no cover - a pure source checkout
    __version__ = "2.1.2"

from .components import (
    Button,
    Checkbox,
    Column,
    CommandPalette,
    Dialog,
    Field,
    Form,
    Input,
    List,
    Option,
    Panel,
    Radio,
    Row,
    ScrollView,
    Select,
    Stack,
    TableView,
    Tabs,
    Text,
    Toggle,
    TreeView,
)
from .core import ComponentEvent, Constraints, Glyphs, Style, Theme
from .interaction import Command
from .runtime import Application
from .scene import Component

__all__ = [
    "Application",
    "Button",
    "Checkbox",
    "Column",
    "Command",
    "CommandPalette",
    "Component",
    "ComponentEvent",
    "Constraints",
    "Dialog",
    "Field",
    "Form",
    "Glyphs",
    "Input",
    "List",
    "Option",
    "Panel",
    "Radio",
    "Row",
    "ScrollView",
    "Select",
    "Stack",
    "Style",
    "TableView",
    "Tabs",
    "Text",
    "Theme",
    "Toggle",
    "TreeView",
]
