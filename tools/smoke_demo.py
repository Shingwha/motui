"""Build-wheel smoke test for the external MotUI demo."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _latest(pattern: str) -> Path:
    matches = sorted(ROOT.glob(pattern), key=lambda path: path.stat().st_mtime)
    if not matches:
        raise SystemExit(f"no wheel matches {pattern}")
    return matches[-1]


def main() -> int:
    motui = _latest("dist/motui-*.whl")
    demo = _latest("demo/dist/motui_demo-*.whl")
    with tempfile.TemporaryDirectory(prefix="motui-demo-smoke-") as raw:
        env = Path(raw) / "venv"
        python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        subprocess.run(["uv", "venv", str(env)], check=True)
        subprocess.run(
            ["uv", "pip", "install", "--python", str(python), str(motui), str(demo)],
            check=True,
        )
        subprocess.run([str(python), "-m", "motui_demo", "--list"], check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
