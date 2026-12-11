"""MotUI 3: a small, explicit TUI toolkit.

The root package is a curated facade for everyday applications. Complete APIs
live in their owning namespaces: :mod:`motui.core`, :mod:`motui.state`,
:mod:`motui.scene`, :mod:`motui.render`, :mod:`motui.components`,
:mod:`motui.content`, :mod:`motui.interaction`, :mod:`motui.runtime`, and
:mod:`motui.testing`.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("motui")
except PackageNotFoundError:  # pragma: no cover - a pure source checkout
    __version__ = "3.0.0"

from .components import (
    Button,
    Collapsible,
    Column,
    CommandPalette,
    Dialog,
    Field,
    Flow,
    Form,
    Input,
    List,
    Notice,
    Option,
    Panel,
    RichText,
    Row,
    ScrollView,
    Select,
    Split,
    StatusLine,
    Table,
    Tabs,
    Text,
    TextArea,
    Tree,
)
from .core import ComponentEvent, Constraints, Glyphs, Style, Theme
from .interaction import Command
from .runtime import Application
from .scene import Component

__all__ = [
    "Application",
    "Button",
    "Collapsible",
    "Column",
    "Command",
    "CommandPalette",
    "Component",
    "ComponentEvent",
    "Constraints",
    "Dialog",
    "Field",
    "Flow",
    "Form",
    "Glyphs",
    "Input",
    "List",
    "Notice",
    "Option",
    "Panel",
    "RichText",
    "Row",
    "ScrollView",
    "Select",
    "Split",
    "StatusLine",
    "Style",
    "Table",
    "Tabs",
    "Text",
    "TextArea",
    "Theme",
    "Tree",
]
