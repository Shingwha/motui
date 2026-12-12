"""LIFE ENGINE command-line contracts."""

from __future__ import annotations

from pathlib import Path

import motui_demo.cli as demo_cli
from motui_demo.cli import main, scene_text
from motui_demo.model import RULES, empty_state
from motui_demo.storage import load_project, save_project


def test_headless_cli_prints_the_laboratory(capsys) -> None:
    assert main(["--headless", "--width", "100", "--height", "30"]) == 0
    output = capsys.readouterr().out
    assert "LIFE ENGINE" in output
    assert "LIFE FIELD" in output
    assert len(output.splitlines()) == 30


def test_headless_cli_advances_and_saves(tmp_path: Path, capsys) -> None:
    path = tmp_path / "life.json"
    assert main(["--headless", "--save", str(path), "--generations", "5"]) == 0
    capsys.readouterr()
    state, _rule, _wrap = load_project(path)
    assert state.generation == 5


def test_headless_cli_loads_a_project(tmp_path: Path, capsys) -> None:
    path = tmp_path / "empty.json"
    save_project(path, empty_state(), RULES[0], False)
    assert main(["--headless", "--project", str(path)]) == 0
    output = capsys.readouterr().out
    assert "GEN 000000" in output


def test_scene_text_can_advance_generations() -> None:
    assert "GEN 000003" in scene_text(generations=3)


def test_interactive_cli_applies_generations_and_save_path(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(demo_cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(demo_cli.sys.stdout, "isatty", lambda: True)
    seen: dict[str, object] = {}

    def fake_interactive(editor, save_path: Path | None = None) -> None:
        seen["generation"] = editor.state.get().generation
        seen["save_path"] = save_path

    monkeypatch.setattr(demo_cli, "_interactive", fake_interactive)
    path = tmp_path / "interactive.json"
    assert main(["--generations", "3", "--save", str(path)]) == 0
    assert seen == {"generation": 3, "save_path": path}
