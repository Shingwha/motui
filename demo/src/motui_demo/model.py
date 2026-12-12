"""Deterministic, immutable 48 by 24 Conway-style life simulation."""

from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import TypeGuard

WIDTH = 48
HEIGHT = 24

Grid = tuple[bytes, ...]


def _rule(name: str, code: str) -> Rule:
    birth_text, survive_text = code.removeprefix("B").split("/S")
    birth = frozenset(int(char) for char in birth_text)
    survive = frozenset(int(char) for char in survive_text)
    return Rule(name, birth, survive, code)


@dataclass(frozen=True, slots=True)
class Rule:
    """Birth and survival neighbour counts for a life rule."""

    name: str
    birth: frozenset[int]
    survive: frozenset[int]
    code: str


CONWAY = _rule("conway", "B3/S23")
HIGHLIFE = _rule("highlife", "B36/S23")
SEEDS = _rule("seeds", "B2/S")
DAY_NIGHT = _rule("day_night", "B3678/S34678")
RULES = (CONWAY, HIGHLIFE, SEEDS, DAY_NIGHT)


def rule_by_name(name: str) -> Rule:
    """Return a rule by case-insensitive name or canonical B/S code."""
    normalized = name.strip().casefold()
    for rule in RULES:
        if normalized in (rule.name.casefold(), rule.name.replace("_", "-"), rule.code.casefold()):
            return rule
    choices = ", ".join(rule.name for rule in RULES)
    raise ValueError(f"Unknown rule {name!r}; choose from {choices}")


def _is_grid_tuple(value: object) -> TypeGuard[tuple[object, ...]]:
    return isinstance(value, tuple)


def _validate_grid(grid: object) -> None:
    if not _is_grid_tuple(grid) or len(grid) != HEIGHT:
        raise ValueError(f"Grid must be a tuple of exactly {HEIGHT} rows")
    for row in grid:
        if not isinstance(row, bytes) or len(row) != WIDTH:
            raise ValueError(f"Each grid row must be bytes of length {WIDTH}")


@dataclass(frozen=True, slots=True)
class LifeState:
    """An age grid and the statistics of its most recent transition."""

    grid: Grid
    generation: int = 0
    population: int = 0
    births: int = 0
    deaths: int = 0

    def __post_init__(self) -> None:
        _validate_grid(self.grid)
        for field in ("generation", "population", "births", "deaths"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field} must be a non-negative integer")


def _grid_from_rows(rows: tuple[str, ...], *, label: str) -> Grid:
    if len(rows) != HEIGHT or any(len(row) != WIDTH for row in rows):
        raise ValueError(f"{label} must be exactly {WIDTH}x{HEIGHT} characters")
    if any(set(row) - {"0", "1"} for row in rows):
        raise ValueError(f"{label} rows may contain only 0 and 1")
    return tuple(bytes(int(char) for char in row) for row in rows)


def empty_state() -> LifeState:
    """Return an empty generation-zero grid."""
    return LifeState(tuple(bytes(WIDTH) for _ in range(HEIGHT)))


def state_from_rows(rows: tuple[str, ...] | list[str]) -> LifeState:
    """Build a state from 24 strings of 48 zero/one characters."""
    return _with_grid(empty_state(), _grid_from_rows(tuple(rows), label="Rows"))


def _replace_cell(grid: Grid, x: int, y: int, age: int) -> Grid:
    row = bytes((age,)) + grid[y][1:] if x == 0 else grid[y][:x] + bytes((age,)) + grid[y][x + 1 :]
    return (*grid[:y], row, *grid[y + 1 :])


def set_cell(state: LifeState, x: int, y: int, alive: bool = True) -> LifeState:
    """Set one cell to alive age one, or erase it, ignoring out-of-bounds."""
    if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
        return state
    grid = _replace_cell(state.grid, x, y, 1 if alive else 0)
    was_alive = state.grid[y][x] != 0
    population = state.population + int(alive) - int(was_alive)
    return LifeState(grid, state.generation, population, state.births, state.deaths)


def clear_state(state: LifeState) -> LifeState:
    """Clear all cells and statistics, resetting generation to zero."""
    del state
    return empty_state()


def random_state(seed: int, density: float = 0.18) -> LifeState:
    """Return a reproducible random grid with independent local RNG."""
    if not 0.0 <= density <= 1.0:
        raise ValueError("Density must be between 0 and 1")
    rng = Random(seed)
    grid = tuple(
        bytes(1 if rng.random() < density else 0 for _ in range(WIDTH)) for _ in range(HEIGHT)
    )
    return LifeState(grid, population=sum(cell != 0 for row in grid for cell in row))


def _with_grid(state: LifeState, grid: Grid) -> LifeState:
    population = sum(cell != 0 for row in grid for cell in row)
    return LifeState(grid, state.generation, population, state.births, state.deaths)


def step(state: LifeState, rule: Rule, wrap: bool = False) -> LifeState:
    """Advance one generation, calculating the complete result before returning."""
    old = state.grid
    new_rows: list[bytes] = []
    births = 0
    deaths = 0
    population = 0
    for y in range(HEIGHT):
        row = bytearray(WIDTH)
        for x in range(WIDTH):
            neighbours = 0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx = x + dx
                    ny = y + dy
                    if wrap:
                        neighbour = old[ny % HEIGHT][nx % WIDTH]
                    elif 0 <= nx < WIDTH and 0 <= ny < HEIGHT:
                        neighbour = old[ny][nx]
                    else:
                        continue
                    neighbours += neighbour != 0
            alive = old[y][x] != 0
            if alive:
                if neighbours in rule.survive:
                    row[x] = min(old[y][x] + 1, 255)
                else:
                    deaths += 1
            elif neighbours in rule.birth:
                row[x] = 1
                births += 1
            population += row[x] != 0
        new_rows.append(bytes(row))
    grid = tuple(new_rows)
    return LifeState(grid, state.generation + 1, population, births, deaths)


def draw_line(
    state: LifeState, x0: int, y0: int, x1: int, y1: int, alive: bool = True
) -> LifeState:
    """Draw a Bresenham line including both endpoints; out-of-bounds is ignored."""
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    error = dx + dy
    result = state
    while True:
        result = set_cell(result, x0, y0, alive)
        if x0 == x1 and y0 == y1:
            return result
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x0 += sx
        if doubled <= dx:
            error += dx
            y0 += sy


def update_trail(state: LifeState, trail: Grid | None = None) -> Grid:
    """Fade dead cells by 32 and mark live cells at maximum intensity."""
    if trail is None:
        previous = tuple(bytes(WIDTH) for _ in range(HEIGHT))
    else:
        if len(trail) != HEIGHT or any(len(row) != WIDTH for row in trail):
            raise ValueError(f"Trail must be exactly {WIDTH}x{HEIGHT} cells")
        previous = trail
    return tuple(
        bytes(255 if live else max(age - 32, 0) for live, age in zip(row, old, strict=True))
        for row, old in zip(state.grid, previous, strict=True)
    )


def _pattern(
    name: str,
    key: str,
    category: str,
    rows: tuple[str, ...],
) -> Pattern:
    cells = tuple((x, y) for y, row in enumerate(rows) for x, char in enumerate(row) if char == "O")
    return Pattern(name, key, category, max(len(row) for row in rows), len(rows), cells, rows)


@dataclass(frozen=True, slots=True)
class Pattern:
    """A small O/. pattern in its canonical orientation."""

    name: str
    key: str
    category: str
    width: int
    height: int
    cells: tuple[tuple[int, int], ...]
    rows: tuple[str, ...]


PATTERNS: tuple[Pattern, ...] = (
    _pattern("Glider", "glider", "Spaceship", (".O.", "..O", "OOO")),
    _pattern(
        "Pulsar",
        "pulsar",
        "Oscillator",
        (
            "..OOO...OOO..",
            ".............",
            "O....O.O....O",
            "O....O.O....O",
            "O....O.O....O",
            "..OOO...OOO..",
            ".............",
            "..OOO...OOO..",
            "O....O.O....O",
            "O....O.O....O",
            "O....O.O....O",
            ".............",
            "..OOO...OOO..",
        ),
    ),
    _pattern(
        "Gosper glider gun",
        "gosper_gun",
        "Gun",
        (
            "........................O...........",
            "......................O.O...........",
            "............OO......OO............OO",
            "...........O...O....OO............OO",
            "OO........O.....O...OO..............",
            "OO........O...O.OO....O.O...........",
            "..........O.....O.......O...........",
            "...........O...O....................",
            "............OO......................",
        ),
    ),
    _pattern("Acorn", "acorn", "Methuselah", (".O.....", "...O...", "OO..OOO")),
    _pattern("Diehard", "diehard", "Methuselah", ("......O.", "OO......", ".O...OOO")),
    _pattern("R-pentomino", "r_pentomino", "Methuselah", (".OO", "OO.", ".O.")),
)


def pattern_by_name(name: str) -> Pattern:
    """Look up a pattern by display name or key, ignoring case/underscores."""
    normalized = name.strip().casefold().replace("-", "_").replace(" ", "_")
    for pattern in PATTERNS:
        if normalized in (pattern.name.casefold().replace("-", "_").replace(" ", "_"), pattern.key):
            return pattern
    choices = ", ".join(pattern.key for pattern in PATTERNS)
    raise ValueError(f"Unknown pattern {name!r}; choose from {choices}")


def stamp(state: LifeState, pattern: Pattern, x: int, y: int) -> LifeState:
    """Stamp live pattern cells with the pattern's top-left aligned to x/y."""
    result = state
    for dx, dy in pattern.cells:
        result = set_cell(result, x + dx, y + dy)
    return result


def starter_state() -> LifeState:
    """Return the deterministic, lively opening scene for the 48x24 engine."""
    state = empty_state()
    state = stamp(state, pattern_by_name("pulsar"), (WIDTH - 13) // 2, (HEIGHT - 13) // 2)
    state = stamp(state, pattern_by_name("glider"), 7, 4)
    state = stamp(state, pattern_by_name("glider"), 37, 17)
    state = stamp(state, pattern_by_name("r_pentomino"), 35, 4)
    # A pair of small blocks adds familiar, stable counterpoints to the chaos.
    for x, y in ((5, 18), (9, 18), (5, 19), (9, 19), (15, 12), (18, 12), (15, 13), (18, 13)):
        state = set_cell(state, x, y)
    sparse = random_state(0x1F1E, density=0.035)
    grid = tuple(
        bytes(
            current or random_live
            for current, random_live in zip(state_row, sparse_row, strict=True)
        )
        for state_row, sparse_row in zip(state.grid, sparse.grid, strict=True)
    )
    return _with_grid(state, grid)


__all__ = [
    "CONWAY",
    "DAY_NIGHT",
    "HEIGHT",
    "HIGHLIFE",
    "PATTERNS",
    "RULES",
    "SEEDS",
    "WIDTH",
    "Grid",
    "LifeState",
    "Pattern",
    "Rule",
    "clear_state",
    "draw_line",
    "empty_state",
    "pattern_by_name",
    "random_state",
    "rule_by_name",
    "set_cell",
    "stamp",
    "starter_state",
    "state_from_rows",
    "step",
    "update_trail",
]
