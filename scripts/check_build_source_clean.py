#!/usr/bin/env python3
"""Reject QA builds whose packaged inputs do not match Git HEAD."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Sequence


BUILD_INPUTS = (
    "src/debrief",
    "assets",
    "installer",
    "pyproject.toml",
    "uv.lock",
    "config.example.json",
    ".env.example",
    "scripts/build-mac.sh",
    "scripts/install-mac-qa-app.sh",
    "scripts/package-mac-qa.sh",
    "scripts/resolve-mac-build-number.sh",
    "scripts/run-live-model-flow-smoke.sh",
    "scripts/check-mac-app-idle.py",
    "scripts/check-macos-privacy-descriptions.sh",
    "scripts/check-new-macos-crashes.py",
    "scripts/check_build_source_clean.py",
)


def dirty_build_inputs(
    root: Path,
    *,
    build_inputs: Sequence[str] = BUILD_INPUTS,
) -> tuple[str, ...]:
    env = os.environ.copy()
    env.update(
        {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        }
    )
    result = subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            f"core.hooksPath={os.devnull}",
            "status",
            "--porcelain=v1",
            "--untracked-files=all",
            "--",
            *build_inputs,
        ],
        cwd=root,
        env=env,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "git status failed"
        raise RuntimeError(detail)
    return tuple(line for line in result.stdout.splitlines() if line)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    try:
        dirty = dirty_build_inputs(root)
    except RuntimeError as exc:
        print(f"build source check failed: {exc}", file=sys.stderr)
        return 2
    if not dirty:
        print("build source check passed: packaged inputs match Git HEAD")
        return 0

    print(
        "build source check failed: commit packaged inputs before creating a QA artifact:",
        file=sys.stderr,
    )
    for entry in dirty:
        print(f"  {entry}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
