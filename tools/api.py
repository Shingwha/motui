"""Snapshot the curated MotUI 3 public API and selected method signatures."""

from __future__ import annotations

import argparse
import importlib
import inspect
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from types import ModuleType
from typing import cast

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

FACES = (
    "motui",
    "motui.core",
    "motui.state",
    "motui.scene",
    "motui.render",
    "motui.components",
    "motui.content",
    "motui.interaction",
    "motui.runtime",
    "motui.testing",
)

MEMBER_TARGETS = (
    ("motui.runtime", "Application"),
    ("motui.runtime", "Session"),
    ("motui.components", "Text"),
    ("motui.components", "Input"),
    ("motui.components", "TextArea"),
    ("motui.components", "TextEditModel"),
    ("motui.components", "Button"),
    ("motui.components", "Slider"),
    ("motui.components", "ScrollView"),
    ("motui.components", "ScrollModel"),
    ("motui.components", "TrackSpec"),
    ("motui.components", "Sized"),
    ("motui.components", "Divider"),
    ("motui.components", "ListModel"),
    ("motui.components", "TableView"),
    ("motui.components", "TreeView"),
    ("motui.components", "Form"),
    ("motui.components", "Table"),
    ("motui.components", "Tree"),
    ("motui.components", "Dialog"),
    ("motui.components", "CommandPalette"),
    ("motui.components", "FindBar"),
    ("motui.components", "ToastStack"),
    ("motui.components", "Tooltip"),
    ("motui.content", "Code"),
    ("motui.content", "Markdown"),
    ("motui.content", "DrawingCanvas"),
    ("motui.content", "PixelCanvas"),
    ("motui.content", "PixelPalette"),
    ("motui.content", "Ink"),
    ("motui.content", "RegexHighlighter"),
    ("motui.content", "Sparkline"),
    ("motui.testing", "HeadlessApp"),
    ("motui.testing", "Emulator"),
)

SNAPSHOT = ROOT / "tools" / "api-3.0.txt"
_ADDRESS = re.compile(r"0x[0-9a-fA-F]+")


def _stable(text: str) -> str:
    return _ADDRESS.sub("0x...", text)


def _kind(obj: object) -> str:
    if inspect.ismodule(obj):
        return "module"
    if inspect.isclass(obj):
        return "class"
    if callable(obj):
        return "function"
    return "value"


def _signature(obj: object) -> str:
    if callable(obj):
        try:
            return _stable(str(inspect.signature(obj)))
        except (TypeError, ValueError):
            pass
    if isinstance(obj, (set, frozenset)):
        items = cast("Iterable[object]", obj)
        return _stable(repr(sorted(items, key=repr)))
    return _stable(repr(obj))


def _exported(module: ModuleType) -> list[str]:
    recorded: object = getattr(module, "__all__", None)
    if isinstance(recorded, (list, tuple)):
        entries = cast("Sequence[object]", recorded)
        return [name for name in entries if isinstance(name, str)]
    return sorted(name for name in dir(module) if not name.startswith("_"))


def surface() -> list[str]:
    rows: list[tuple[str, str, str, str]] = []
    for face in FACES:
        module = importlib.import_module(face)
        for name in _exported(module):
            obj: object = getattr(module, name)
            rows.append((face, name, _kind(obj), _signature(obj)))
    for face, class_name in MEMBER_TARGETS:
        module = importlib.import_module(face)
        cls = getattr(module, class_name)
        for name in sorted(dir(cls)):
            if name.startswith("_"):
                continue
            member = getattr(cls, name)
            if inspect.isfunction(member):
                rows.append((face, f"{class_name}.{name}", "method", _signature(member)))
    rows.sort(key=lambda row: (row[0], row[1]))
    return ["\t".join(row) for row in rows]


def parse(lines: list[str]) -> dict[tuple[str, str], tuple[str, str]]:
    recorded: dict[tuple[str, str], tuple[str, str]] = {}
    for line in lines:
        parts = line.split("\t", 3)
        if len(parts) != 4:
            continue
        module, name, kind, signature = parts
        recorded[(module, name)] = (kind, signature)
    return recorded


def _differences(
    recorded: dict[tuple[str, str], tuple[str, str]],
    actual: dict[tuple[str, str], tuple[str, str]],
) -> list[str]:
    problems: list[str] = []
    for key in sorted(set(recorded) | set(actual)):
        if key not in actual:
            problems.append(f"- {key[0]}:{key[1]} (missing)")
        elif key not in recorded:
            problems.append(f"+ {key[0]}:{key[1]} (added)")
        elif recorded[key] != actual[key]:
            problems.append(f"~ {key[0]}:{key[1]} (shape changed)")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="compare the snapshot")
    mode.add_argument("--update", action="store_true", help="rewrite the snapshot")
    parser.add_argument(
        "--allow-additions",
        action="store_true",
        help="with --check: permit new names and changed signatures",
    )
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    args = parser.parse_args(argv)

    lines = surface()
    target: Path = args.snapshot
    if args.update:
        target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        print(f"api: {len(lines)} names written to {target}")
        return 0
    if not target.is_file():
        print(f"api: snapshot missing: {target}")
        return 1
    recorded_lines = target.read_text(encoding="utf-8").splitlines()
    recorded = parse(recorded_lines)
    actual = parse(lines)
    if not args.allow_additions:
        if recorded_lines == lines:
            print(f"api: {len(lines)} names match")
            return 0
        problems = _differences(recorded, actual)
        for problem in problems:
            print(problem)
        print(f"api: {len(problems)} differences against {target}")
        return 1
    missing = sorted(key for key in recorded if key not in actual)
    if missing:
        for module, name in missing:
            print(f"- {module}:{name} (missing)")
        print(f"api: {len(missing)} snapshot names disappeared")
        return 1
    added = sorted(key for key in actual if key not in recorded)
    print(f"api: {len(recorded)} names present, {len(added)} additions, signatures unchecked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
