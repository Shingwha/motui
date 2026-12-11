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
    ButtonKind,
    Collapsible,
    Column,
    CommandPalette,
    Dialog,
    Divider,
    Field,
    Flow,
    Form,
    Input,
    List,
    ListModel,
    Notice,
    Option,
    Panel,
    RichText,
    Row,
    ScrollModel,
    ScrollView,
    Select,
    Sized,
    Split,
    StatusLine,
    Table,
    Tabs,
    Text,
    TextArea,
    TextEditModel,
    TrackSpec,
    Tree,
)
from .core import ComponentEvent, Constraints, Glyphs, Style, Theme
from .interaction import Command
from .runtime import Application
from .scene import Component

__all__ = [
    "Application",
    "Button",
    "ButtonKind",
    "Collapsible",
    "Column",
    "Command",
    "CommandPalette",
    "Component",
    "ComponentEvent",
    "Constraints",
    "Dialog",
    "Divider",
    "Field",
    "Flow",
    "Form",
    "Glyphs",
    "Input",
    "List",
    "ListModel",
    "Notice",
    "Option",
    "Panel",
    "RichText",
    "Row",
    "ScrollModel",
    "ScrollView",
    "Select",
    "Sized",
    "Split",
    "StatusLine",
    "Style",
    "Table",
    "Tabs",
    "Text",
    "TextArea",
    "TextEditModel",
    "Theme",
    "TrackSpec",
    "Tree",
]
