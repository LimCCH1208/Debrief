#!/usr/bin/env python3
"""Verify the unsigned PyInstaller bundle on Windows, macOS, and Linux."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def _executable() -> Path:
    name = "debrief.exe" if os.name == "nt" else "debrief"
    return ROOT / "dist" / "debrief" / name


def main() -> int:
    executable = _executable()
    if not executable.is_file():
        raise SystemExit(f"cross-platform bundle executable is missing: {executable}")

    with tempfile.TemporaryDirectory(prefix="debrief-bundle-smoke-") as data_dir:
        env = dict(os.environ)
        env.update({
            "DEBRIEF_DATA_DIR": data_dir,
            "DEBRIEF_USE_KEYCHAIN": "0",
            "QT_QPA_PLATFORM": "offscreen",
        })
        for mode in ("--quest-flow-smoke", "--product-flow-smoke"):
            result = subprocess.run(
                [str(executable), mode],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=180,
                check=False,
            )
            if result.returncode != 0:
                sys.stderr.write(result.stdout)
                raise SystemExit(f"{mode} failed with exit code {result.returncode}")
    print(f"cross-platform bundle smoke passed: {executable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
