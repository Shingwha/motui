"""Build-wheel smoke test for the LIFE ENGINE demo."""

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
    with tempfile.TemporaryDirectory(prefix="life-engine-smoke-") as raw:
        env = Path(raw) / "venv"
        python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        subprocess.run(["uv", "venv", str(env)], check=True)
        subprocess.run(
            ["uv", "pip", "install", "--python", str(python), str(motui), str(demo)],
            check=True,
        )
        for width, height in ((100, 30), (120, 40), (160, 50)):
            rendered = subprocess.run(
                [
                    str(python),
                    "-m",
                    "motui_demo",
                    "--headless",
                    "--width",
                    str(width),
                    "--height",
                    str(height),
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            ).stdout
            if "LIFE ENGINE" not in rendered or "LIFE FIELD" not in rendered:
                raise SystemExit(f"invalid installed demo frame: {width}x{height}")
            if len(rendered.splitlines()) != height:
                raise SystemExit(f"unexpected installed demo height: {width}x{height}")
    print("smoke: LIFE ENGINE rendered at 100x30, 120x40 and 160x50")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
