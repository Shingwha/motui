"""Semantic golden frame for the LIFE ENGINE demo."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "demo" / "src"))

from motui_demo.app import LifeEngineApp  # noqa: E402

from motui.render import Cell  # noqa: E402
from motui.runtime import Application, HeadlessScreen, TerminalOptions  # noqa: E402
from motui.runtime.render import sgr_prefix  # noqa: E402
from motui.testing import Emulator  # noqa: E402

WIDTH = 100
HEIGHT = 30
GOLDEN = ROOT / "tests" / "golden" / "semantic"
SCENES = ("life-engine",)


def scene_name(name: str) -> str:
    return f"{name}.txt"


def frame(
    name: str,
    width: int = WIDTH,
    height: int = HEIGHT,
    phase: int | None = None,
) -> Emulator:
    if name != "life-engine":
        raise ValueError(f"unknown LIFE ENGINE scene {name!r}")
    screen = HeadlessScreen(width, height)
    editor = LifeEngineApp(autoplay=False)
    if phase:
        editor.advance(phase)
    app = Application(
        editor,
        terminal=TerminalOptions(screen=screen, sync=False),
    )
    app.render_now(width, height)
    emulator = Emulator(width, height)
    emulator.feed(screen.output)
    return emulator


def _run(start: int, end: int, sgrhex: str, link: str | None) -> str:
    piece = f"{start}-{end}:{sgrhex}"
    return piece if link is None else f"{piece}:L{link!r}"


def _runs(row: Sequence[Cell]) -> str:
    pieces: list[str] = []
    start = -1
    current: tuple[str, str | None] | None = None
    for column, cell in enumerate(row):
        key = (sgr_prefix(cell.style).encode("utf-8").hex(), cell.link)
        if key != current:
            if current is not None:
                pieces.append(_run(start, column - 1, *current))
            start = column
            current = key
    if current is not None:
        pieces.append(_run(start, len(row) - 1, *current))
    return "|".join(pieces) if pieces else "-"


def snapshot(
    name: str,
    width: int = WIDTH,
    height: int = HEIGHT,
    phase: int | None = None,
) -> str:
    emulator = frame(name, width, height, phase)
    cursor = emulator.cursor
    lines = [f"# {name} {width}x{height} cursor={cursor.x},{cursor.y}"]
    for row in emulator.grid:
        text = "".join(cell.char for cell in row).rstrip()
        lines.append(f"{text}\t{_runs(row)}")
    return "\n".join(lines) + "\n"


def matches(recorded: bytes, expected: bytes) -> bool:
    return recorded == expected or recorded == expected.replace(b"\n", b"\r\n")


def check(directory: Path | None = None) -> list[str]:
    where = GOLDEN if directory is None else directory
    problems: list[str] = []
    expected: dict[str, bytes] = {}
    for name in SCENES:
        file_name = scene_name(name)
        expected[file_name] = snapshot(name).encode("utf-8")
        path = where / file_name
        if not path.is_file():
            problems.append(f"{file_name}: missing")
        elif not matches(path.read_bytes(), expected[file_name]):
            problems.append(f"{file_name}: differs")
    if where.is_dir():
        for path in where.glob("*.txt"):
            if path.name not in expected:
                problems.append(f"{path.name}: extra")
    return sorted(problems)


def update(directory: Path | None = None) -> None:
    where = GOLDEN if directory is None else directory
    where.mkdir(parents=True, exist_ok=True)
    expected = {scene_name(name) for name in SCENES}
    for path in where.glob("*.txt"):
        if path.name not in expected:
            path.unlink()
    for name in SCENES:
        path = where / scene_name(name)
        with path.open("w", encoding="utf-8", newline="\n") as sink:
            sink.write(snapshot(name))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", default=True)
    mode.add_argument("--update", action="store_true")
    parser.add_argument("--snapshot", type=Path, default=GOLDEN)
    args = parser.parse_args(argv)
    if args.update:
        update(args.snapshot)
        print(f"semantic: recorded {len(SCENES)} scene into {args.snapshot}")
        return 0
    problems = check(args.snapshot)
    for problem in problems:
        print(f"semantic: {problem}")
    if problems:
        print(f"semantic: {len(problems)} problem(s) -- re-record with --update if intended")
        return 1
    print(f"semantic: {len(SCENES)} scene matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
