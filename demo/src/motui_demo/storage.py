"""Versioned JSON persistence for LIFE ENGINE projects."""

from __future__ import annotations

import json
from os import PathLike
from pathlib import Path
from typing import Any, TypeGuard, cast

from .model import HEIGHT, WIDTH, LifeState, Rule, rule_by_name


def _rule_to_data(rule: Rule) -> dict[str, Any]:
    return {
        "name": rule.name,
        "birth": sorted(rule.birth),
        "survive": sorted(rule.survive),
        "code": rule.code,
    }


def to_json(state: LifeState, rule: Rule, wrap: bool = False) -> str:
    """Serialize a complete project to compact, deterministic JSON."""
    data: dict[str, Any] = {
        "format": "life-engine",
        "version": 1,
        "grid": [list(row) for row in state.grid],
        "rule": _rule_to_data(rule),
        "wrap": wrap,
        "generation": state.generation,
        "population": state.population,
        "births": state.births,
        "deaths": state.deaths,
    }
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _integer(data: dict[str, Any], key: str, default: int | None = None) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return value


def _rule_from_data(data: object) -> Rule:
    if isinstance(data, str):
        return rule_by_name(data)
    if not isinstance(data, dict):
        raise ValueError("rule must be a name or an object")
    fields = cast(dict[str, Any], data)
    code = fields.get("code")
    if isinstance(code, str):
        rule = rule_by_name(code)
    else:
        name = fields.get("name")
        if not isinstance(name, str):
            raise ValueError("rule must include a name or B/S code")
        rule = rule_by_name(name)
    for key, expected in (("birth", rule.birth), ("survive", rule.survive)):
        if key in data:
            values = fields[key]
            if not _is_list(values) or any(
                isinstance(value, bool) or not isinstance(value, int) for value in values
            ):
                raise ValueError(f"rule.{key} must be a list of integers")
            if frozenset(values) != expected:
                raise ValueError(f"rule.{key} does not match {rule.code}")
    return rule


def from_json(text: str) -> tuple[LifeState, Rule, bool]:
    """Parse and validate a saved project, raising friendly ValueErrors."""
    try:
        raw: object = json.loads(text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Project is not valid JSON") from exc
    if not isinstance(raw, dict):
        raise ValueError("Project must be a JSON object")
    data = cast(dict[str, Any], raw)
    if data.get("format") != "life-engine":
        raise ValueError("Project format must be 'life-engine'")
    if type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Unsupported project version; expected 1")
    raw_grid = data.get("grid")
    if not _is_list(raw_grid) or len(raw_grid) != HEIGHT:
        raise ValueError(f"Grid must contain exactly {HEIGHT} rows")
    rows: list[bytes] = []
    for y, raw_row in enumerate(raw_grid):
        if not _is_list(raw_row) or len(raw_row) != WIDTH:
            raise ValueError(f"Grid row {y} must contain exactly {WIDTH} cells")
        row = raw_row
        if any(
            isinstance(cell, bool) or not isinstance(cell, int) or not 0 <= cell <= 255
            for cell in row
        ):
            raise ValueError(f"Grid row {y} cells must be integers from 0 to 255")
        rows.append(bytes(cast(list[int], row)))
    wrap = data.get("wrap", False)
    if not isinstance(wrap, bool):
        raise ValueError("wrap must be a boolean")
    try:
        state = LifeState(
            grid=tuple(rows),
            generation=_integer(data, "generation", 0),
            population=_integer(data, "population"),
            births=_integer(data, "births", 0),
            deaths=_integer(data, "deaths", 0),
        )
    except ValueError as exc:
        raise ValueError(f"Invalid project state: {exc}") from exc
    actual_population = sum(cell != 0 for row in state.grid for cell in row)
    if state.population != actual_population:
        raise ValueError("population does not match the grid")
    try:
        rule = _rule_from_data(data.get("rule"))
    except ValueError as exc:
        raise ValueError(f"Invalid project rule: {exc}") from exc
    return state, rule, wrap


def save_project(
    path: str | PathLike[str],
    state: LifeState,
    rule: Rule,
    wrap: bool = False,
) -> None:
    """Write a UTF-8 project without a trailing newline."""
    Path(path).write_text(to_json(state, rule, wrap), encoding="utf-8")


def load_project(path: str | PathLike[str]) -> tuple[LifeState, Rule, bool]:
    """Read a UTF-8 project with friendly errors for invalid files."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"Unable to read project: {exc}") from exc
    return from_json(text)


__all__ = ["from_json", "load_project", "save_project", "to_json"]
