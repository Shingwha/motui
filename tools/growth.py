"""Prove defaulted MotUI 3 value fields remain additive in a throw-away copy."""

from __future__ import annotations

import argparse
import ast
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBES = (
    ("src/motui/core/layout.py", "Constraints"),
    ("src/motui/core/layout.py", "Measurement"),
    ("src/motui/core/geom.py", "Rect"),
    ("src/motui/scene/scene.py", "LayoutBox"),
    ("src/motui/render/surface.py", "Surface"),
)
PROBE_FIELD = "_growth_probe: int = 0"
COPIED = ("src", "tests", "tools", "demo")
COPIED_FILES = (
    "pyproject.toml",
    "LICENSE",
    "README.md",
    "demo/pyproject.toml",
    "demo/README.md",
)


def add_probe(source: str, class_name: str) -> str:
    tree = ast.parse(source)
    classes = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef) and node.name == class_name
    ]
    if not classes:
        raise LookupError(f"class {class_name!r} not found")
    fields = [
        statement
        for statement in classes[0].body
        if isinstance(statement, ast.AnnAssign)
        and isinstance(statement.target, ast.Name)
    ]
    if not fields:
        raise LookupError(f"class {class_name!r} has no annotated fields")
    last = fields[-1]
    if last.end_lineno is None:
        raise LookupError(f"class {class_name!r}: no source position for its fields")
    lines = source.splitlines(keepends=True)
    indent = " " * last.col_offset
    lines.insert(last.end_lineno, f"{indent}{PROBE_FIELD}\n")
    return "".join(lines)


def _copy_tree(target: Path) -> None:
    for name in COPIED:
        shutil.copytree(
            ROOT / name,
            target / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "dist", ".venv"),
        )
    for name in COPIED_FILES:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)


def _apply_probes(target: Path) -> None:
    for relative, class_name in PROBES:
        path = target / relative
        source = path.read_text(encoding="utf-8")
        path.write_text(add_probe(source, class_name), encoding="utf-8", newline="\n")


def _environment(target: Path) -> dict[str, str]:
    env = dict(os.environ)
    paths = [str(target / "src"), str(target / "demo" / "src")]
    inherited = env.get("PYTHONPATH")
    if inherited:
        paths.append(inherited)
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _imports_the_copy(target: Path, env: dict[str, str]) -> bool:
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            "import motui, motui_demo; print(motui.__file__); print(motui_demo.__file__)",
        ],
        cwd=target,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    print(f"growth: imports under test: {done.stdout.strip() or done.stderr.strip()}")
    if done.returncode != 0:
        return False
    roots = (target / "src").resolve(), (target / "demo" / "src").resolve()
    return all(
        any(root in Path(line).resolve().parents for root in roots)
        for line in done.stdout.splitlines()
        if line.strip()
    )


def _run(label: str, command: list[str], target: Path, env: dict[str, str]) -> bool:
    print("growth: $ " + " ".join(command))
    done = subprocess.run(command, cwd=target, env=env, check=False)
    print(f"growth: {label} -> {done.returncode}")
    return done.returncode == 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--quick", action="store_true", help="run core/scene tests and semantic only"
    )
    parser.add_argument("--keep", action="store_true", help="keep the probe tree")
    args = parser.parse_args(argv)

    target = Path(tempfile.mkdtemp(prefix="motui-growth-"))
    passed = False
    try:
        _copy_tree(target)
        _apply_probes(target)
        env = _environment(target)
        if not _imports_the_copy(target, env):
            print("growth: the probe tree is not the import source")
            return 1

        snapshot = target / "tools" / "api-3.0.txt"
        baseline = snapshot.read_bytes()
        subprocess.run(
            [sys.executable, "tools/api.py", "--update"],
            cwd=target,
            env=env,
            check=False,
            stdout=subprocess.DEVNULL,
        )

        pytest_args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        if args.quick:
            pytest_args.extend(["tests/core", "tests/scene"])
        results = [
            ("pytest", _run("pytest", pytest_args, target, env)),
            (
                "semantic",
                _run("semantic", [sys.executable, "tools/semantic.py", "--check"], target, env),
            ),
        ]
        if not args.quick:
            snapshot.write_bytes(baseline)
            results.append(
                (
                    "api",
                    _run(
                        "api",
                        [sys.executable, "tools/api.py", "--check", "--allow-additions"],
                        target,
                        env,
                    ),
                )
            )
        passed = all(result for _label, result in results)
        for label, result in results:
            print(f"growth: {label}: {'pass' if result else 'FAIL'}")
        print(f"growth: {'OK' if passed else 'FAILED'} ({'quick' if args.quick else 'full'} probe)")
        return 0 if passed else 1
    finally:
        if args.keep or not passed:
            print(f"growth: probe tree kept at {target}")
        else:
            shutil.rmtree(target, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
