"""Tests for the immutable LIFE ENGINE model and project storage."""

from __future__ import annotations

import json

import pytest

from motui_demo.model import (
    CONWAY,
    DAY_NIGHT,
    HEIGHT,
    HIGHLIFE,
    RULES,
    SEEDS,
    WIDTH,
    LifeState,
    clear_state,
    draw_line,
    empty_state,
    pattern_by_name,
    random_state,
    rule_by_name,
    set_cell,
    stamp,
    starter_state,
    state_from_rows,
    step,
    update_trail,
)
from motui_demo.storage import from_json, load_project, save_project, to_json


def test_empty_and_rows_validate_dimensions() -> None:
    state = empty_state()
    assert state.grid == (bytes(WIDTH),) * HEIGHT
    assert state.population == 0
    assert state.generation == 0
    rows = ["0" * WIDTH for _ in range(HEIGHT)]
    rows[3] = "1" + "0" * (WIDTH - 1)
    loaded = state_from_rows(rows)
    assert loaded.grid[3][0] == 1
    assert loaded.population == 1
    with pytest.raises(ValueError, match="24 rows"):
        LifeState((bytes(WIDTH),))
    with pytest.raises(ValueError, match="length 48"):
        LifeState((b"",) * HEIGHT)
    with pytest.raises(ValueError, match="non-negative"):
        LifeState(state.grid, generation=-1)
    with pytest.raises(ValueError, match="only 0 and 1"):
        state_from_rows(["2" + "0" * (WIDTH - 1), *rows[1:]])


def test_blinker_oscillates_and_tracks_stats() -> None:
    state = draw_line(empty_state(), 30, 15, 32, 15)
    after = step(state, CONWAY)
    assert {(x, y) for y, row in enumerate(after.grid) for x, cell in enumerate(row) if cell} == {
        (31, 14),
        (31, 15),
        (31, 16),
    }
    assert (after.population, after.births, after.deaths, after.generation) == (3, 2, 2, 1)
    restored = step(after, CONWAY)
    assert {
        (x, y) for y, row in enumerate(restored.grid) for x, cell in enumerate(row) if cell
    } == {
        (30, 15),
        (31, 15),
        (32, 15),
    }
    assert restored.grid[15][31] == 3
    assert restored.generation == 2
    assert state.population == 3  # Original is unchanged.


def test_glider_moves_one_cell_diagonally_every_four_generations() -> None:
    initial = stamp(empty_state(), pattern_by_name("glider"), 8, 4)
    current = initial
    for _ in range(4):
        current = step(current, CONWAY)
    expected = {(x + 1, y + 1) for x, y in {(9, 4), (10, 5), (8, 6), (9, 6), (10, 6)}}
    assert {
        (x, y) for y, row in enumerate(current.grid) for x, cell in enumerate(row) if cell
    } == expected
    assert current.population == 5


def test_survival_ages_cap_at_255() -> None:
    state = empty_state()
    for x, y in ((10, 10), (11, 10), (10, 11), (11, 11)):
        state = set_cell(state, x, y)
    rows = [bytearray(row) for row in state.grid]
    rows[10][10] = 255
    aged = LifeState(tuple(bytes(row) for row in rows), population=4)
    assert step(aged, CONWAY).grid[10][10] == 255


def test_rule_presets_and_lookup() -> None:
    assert {rule.code for rule in RULES} == {"B3/S23", "B36/S23", "B2/S", "B3678/S34678"}
    assert rule_by_name("HighLife") is HIGHLIFE
    assert rule_by_name("day-night") is DAY_NIGHT
    assert rule_by_name("B2/S") is SEEDS
    with pytest.raises(ValueError, match="Unknown rule"):
        rule_by_name("mystery")


def test_rules_differ_on_same_neighbourhood() -> None:
    state = draw_line(empty_state(), 30, 15, 32, 15)
    conway = step(state, CONWAY)
    highlife = step(state, HIGHLIFE)
    assert conway.population == 3
    assert highlife.population == 3
    six = empty_state()
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, 1)):
        six = set_cell(six, 32 + dx, 16 + dy)
    assert step(six, CONWAY).grid[16][32] == 0
    assert step(six, HIGHLIFE).grid[16][32] == 1
    assert step(state, SEEDS).population == 4
    assert step(state, DAY_NIGHT).population == 2


def test_wrap_changes_edges() -> None:
    left = set_cell(empty_state(), 0, 10)
    right = set_cell(empty_state(), WIDTH - 1, 10)
    assert step(left, CONWAY).population == 0
    assert step(right, CONWAY).population == 0
    pair = set_cell(set_cell(left, WIDTH - 1, 10), WIDTH - 2, 10)
    # A horizontal blinker crosses the seam, including its births above/below.
    wrapped = step(pair, CONWAY, wrap=True)
    assert {(x, y) for y, row in enumerate(wrapped.grid) for x, cell in enumerate(row) if cell} == {
        (WIDTH - 1, 9),
        (WIDTH - 1, 10),
        (WIDTH - 1, 11),
    }
    top = set_cell(set_cell(set_cell(empty_state(), 29, 0), 30, 0), 31, 0)
    wrapped_top = step(top, CONWAY, wrap=True)
    assert wrapped_top.grid[HEIGHT - 1][30] == 1
    assert wrapped_top.grid[0][30] == 2
    assert wrapped_top.grid[1][30] == 1


def test_draw_line_and_edit_clipping() -> None:
    state = draw_line(empty_state(), 0, 0, 3, 2)
    assert {(x, y) for y, row in enumerate(state.grid) for x, cell in enumerate(row) if cell} == {
        (0, 0),
        (1, 1),
        (2, 1),
        (3, 2),
    }
    assert draw_line(state, -10, 4, -2, 4) is state
    assert set_cell(state, WIDTH, HEIGHT) is state
    assert set_cell(state, 1, 0, alive=False).grid[0][1] == 0
    assert clear_state(state) == empty_state()


def test_patterns_canonical_population_and_stamp_clipping() -> None:
    expected = {
        "glider": 5,
        "pulsar": 48,
        "gosper_gun": 36,
        "acorn": 7,
        "diehard": 7,
        "r_pentomino": 5,
    }
    for key, population in expected.items():
        pattern = pattern_by_name(key)
        assert pattern.key == key
        assert pattern.width == len(pattern.rows[0])
        assert len(pattern.cells) == population
        assert pattern_by_name(pattern.name) is pattern
    assert pattern_by_name("R Pentomino") is pattern_by_name("r_pentomino")
    with pytest.raises(ValueError, match="Unknown pattern"):
        pattern_by_name("missing")
    pattern = pattern_by_name("glider")
    clipped = stamp(empty_state(), pattern, WIDTH - 1, HEIGHT - 1)
    assert clipped.population == 0
    assert stamp(empty_state(), pattern, -20, -20).population == 0


def test_random_is_deterministic_and_validates_density() -> None:
    first = random_state(42)
    second = random_state(42)
    assert first == second
    assert first.grid != random_state(43).grid
    assert first == random_state(42)
    assert 0 < first.population < WIDTH * HEIGHT
    assert random_state(1, density=0) == empty_state()
    assert random_state(1, density=1).population == WIDTH * HEIGHT
    with pytest.raises(ValueError, match="Density"):
        random_state(1, density=-0.1)
    with pytest.raises(ValueError, match="Density"):
        random_state(1, density=1.1)


def test_trail_fades_by_32_and_resets_live_cells() -> None:
    state = set_cell(empty_state(), 4, 4)
    trail = update_trail(state)
    assert trail[4][4] == 255
    rows = [bytearray(row) for row in trail]
    rows[2][2] = 250
    rows[3][3] = 31
    rows[4][4] = 3
    custom = update_trail(state, tuple(bytes(row) for row in rows))
    assert custom[2][2] == 218
    assert custom[3][3] == 0
    assert custom[4][4] == 255
    assert update_trail(state, custom)[2][2] == 186
    assert update_trail(empty_state())[2][2] == 0
    with pytest.raises(ValueError, match="Trail"):
        update_trail(state, (bytes(WIDTH),))


def test_starter_state_is_bounded_deterministic_and_lively() -> None:
    first = starter_state()
    assert first == starter_state()
    assert len(first.grid) == HEIGHT
    assert all(len(row) == WIDTH for row in first.grid)
    assert 60 < first.population < 300
    pulsar = pattern_by_name("pulsar")
    px, py = (WIDTH - pulsar.width) // 2, (HEIGHT - pulsar.height) // 2
    for dx, dy in pulsar.cells:
        assert first.grid[py + dy][px + dx] > 0
    assert first.population == step(first, CONWAY).population or first.population > 100


def test_json_roundtrip_is_compact_and_deterministic(tmp_path: pytest.TempPathFactory) -> None:
    state = random_state(9)
    state = step(state, HIGHLIFE)
    text = to_json(state, HIGHLIFE, wrap=True)
    assert text == to_json(state, HIGHLIFE, wrap=True)
    assert "\n" not in text
    assert ": " not in text
    loaded, rule, wrap = from_json(text)
    assert loaded == state
    assert rule is HIGHLIFE
    assert wrap is True
    data = json.loads(text)
    assert data["format"] == "life-engine"
    assert data["version"] == 1
    assert set(data) == {
        "format",
        "version",
        "grid",
        "rule",
        "wrap",
        "generation",
        "population",
        "births",
        "deaths",
    }
    target = tmp_path / "scene.life.json"
    save_project(target, state, CONWAY)
    assert load_project(target) == (state, CONWAY, False)
    # Preserve nonzero ages rather than reducing them to booleans.
    aged = set_cell(set_cell(empty_state(), 1, 1), 2, 1)
    rows = [bytearray(row) for row in aged.grid]
    rows[1][1] = 200
    aged = LifeState(tuple(bytes(row) for row in rows), population=2)
    assert from_json(to_json(aged, CONWAY))[0].grid[1][1] == 200


def test_json_rejects_corruption() -> None:
    valid = json.loads(to_json(random_state(3), CONWAY))
    invalid: list[object] = [
        "not json",
        "[]",
        {**valid, "format": "other"},
        {**valid, "version": 2},
        {**valid, "version": True},
        {**valid, "wrap": 1},
        {**valid, "grid": valid["grid"][:-1]},
        {**valid, "generation": -1},
        {**valid, "population": "many"},
        {**valid, "population": valid["population"] + 1},
        {**valid, "rule": "unknown"},
        {**valid, "rule": {"name": "conway", "birth": [4]}},
    ]
    wrong_cell = json.loads(json.dumps(valid))
    wrong_cell["grid"][0][0] = 256
    invalid.append(wrong_cell)
    for payload in invalid:
        text = payload if isinstance(payload, str) else json.dumps(payload)
        with pytest.raises(ValueError):
            from_json(text)
    with pytest.raises(ValueError, match="read project"):
        load_project("definitely-missing-life-project.json")


def test_json_string_rule_and_missing_optional_statistics() -> None:
    payload = json.loads(to_json(empty_state(), CONWAY))
    payload["rule"] = "B3/S23"
    del payload["generation"]
    del payload["births"]
    del payload["deaths"]
    assert from_json(json.dumps(payload)) == (empty_state(), CONWAY, False)
