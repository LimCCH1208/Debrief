#!/usr/bin/env python3
"""Create a clean, reviewable Git repository from the public source snapshot."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

from check_public_source import ROOT, audit_public_source, public_paths


def _run_git(*args: str, cwd: Path) -> None:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    })
    subprocess.run(
        [
            "git",
            "-c",
            "core.fsmonitor=false",
            "-c",
            f"core.hooksPath={os.devnull}",
            *args,
        ],
        cwd=cwd,
        env=env,
        check=True,
    )


def export_repository(
    output: Path,
    *,
    allow_missing_license: bool = False,
    allow_dirty: bool = False,
) -> Path:
    report = audit_public_source(ROOT)
    if report.violations:
        raise RuntimeError("public source audit failed: " + "; ".join(report.violations))
    if report.source_dirty and not allow_dirty:
        raise RuntimeError("public source files have uncommitted changes")
    if not report.license_present and not allow_missing_license:
        raise RuntimeError("LICENSE is missing; choose a source license before public export")
    if output.exists() and any(output.iterdir()):
        raise RuntimeError(f"output directory is not empty: {output}")
    output.mkdir(parents=True, exist_ok=True)

    for relative in public_paths(ROOT):
        source = ROOT / relative
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    manifest = report.to_dict()
    manifest["source_dirty"] = report.source_dirty
    (output / "PUBLIC_SOURCE_MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _run_git("init", "-b", "main", cwd=output)
    _run_git("add", ".", cwd=output)
    _run_git(
        "-c",
        "user.name=debrief public export",
        "-c",
        "user.email=debrief-public@localhost",
        "commit",
        "-m",
        "Initial public source snapshot",
        cwd=output,
    )
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--allow-missing-license", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true")
    args = parser.parse_args(argv)
    export_repository(
        args.output.resolve(),
        allow_missing_license=args.allow_missing_license,
        allow_dirty=args.allow_dirty,
    )
    print(f"public Git repository prepared: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
