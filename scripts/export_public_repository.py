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


def _git_output(*args: str, cwd: Path) -> str:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    })
    result = subprocess.run(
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
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


def _materialize_public_build_floor(source_root: Path, output: Path) -> dict[str, object]:
    relative = Path("installer/macos-build-number.txt")
    source_floor_text = (source_root / relative).read_text(encoding="utf-8").strip()
    commit_count_text = _git_output("rev-list", "--count", "HEAD", cwd=source_root)
    if not source_floor_text.isdigit() or not commit_count_text.isdigit():
        raise RuntimeError("public export cannot resolve a numeric macOS build floor")

    source_floor = int(source_floor_text)
    commit_count = int(commit_count_text)
    resolved_build = max(source_floor, commit_count)
    target = output / relative
    if not target.is_file():
        raise RuntimeError("public export is missing the macOS build floor")
    target.write_text(f"{resolved_build}\n", encoding="ascii")
    return {
        "source_build_floor": source_floor,
        "source_commit_count": commit_count,
        "public_build_floor": resolved_build,
    }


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
    manifest.update(_materialize_public_build_floor(ROOT, output))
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
