#!/usr/bin/env python3
"""Create and verify a restorable unsigned QA archive for the host platform."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import tarfile
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def _platform_id(system: str | None = None) -> str:
    current = (system or platform.system()).lower()
    if current == "darwin":
        return "macos"
    if current == "windows":
        return "windows"
    if current == "linux":
        return "linux"
    raise RuntimeError(f"unsupported QA archive platform: {current}")


def _arch_id(machine: str | None = None) -> str:
    current = (machine or platform.machine()).strip().lower()
    if current in {"arm64", "aarch64"}:
        return "arm64"
    if current in {"amd64", "x86_64", "x64"}:
        return "x64"
    return current.replace(" ", "-") or "unknown"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_members(names: list[str]) -> None:
    for name in names:
        normalized = Path(name.replace("\\", "/"))
        if normalized.is_absolute() or ".." in normalized.parts:
            raise RuntimeError(f"QA archive contains an unsafe path: {name}")


def _symlink_count(root: Path) -> int:
    return sum(1 for path in root.rglob("*") if path.is_symlink())


def _build_provenance(root: Path) -> dict[str, object]:
    matches = list(root.rglob("debrief-build-provenance.json"))
    if not matches:
        raise RuntimeError("QA bundle is missing its build provenance")
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in matches]
    report = reports[0]
    if any(candidate != report for candidate in reports[1:]):
        raise RuntimeError("QA bundle contains conflicting build provenance copies")
    if report.get("schema_version") != 1 or report.get("product") != "debrief":
        raise RuntimeError("QA bundle build provenance is invalid")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", str(report.get("build") or "")):
        raise RuntimeError("QA bundle build number is invalid")
    for field in ("source_commit", "repository_commit"):
        if not re.fullmatch(r"[0-9a-f]{40,64}", str(report.get(field) or "")):
            raise RuntimeError(f"QA bundle {field} is invalid")
    return report


def _assert_executable(path: Path) -> None:
    if not path.is_file() or not path.stat().st_mode & stat.S_IXUSR:
        raise RuntimeError(f"QA archive lost an executable: {path}")


def _verify_restored_startup(executable: Path, state_root: Path) -> None:
    data_dir = state_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({
        "DEBRIEF_DATA_DIR": str(data_dir),
        "DEBRIEF_SMOKE_EXIT_MS": "1200",
        "DEBRIEF_USE_KEYCHAIN": "0",
        "HOME": str(state_root),
        "USERPROFILE": str(state_root),
        "APPDATA": str(state_root / "AppData" / "Roaming"),
        "LOCALAPPDATA": str(state_root / "AppData" / "Local"),
        "XDG_CONFIG_HOME": str(state_root / ".config"),
        "XDG_DATA_HOME": str(state_root / ".local" / "share"),
        "QT_QPA_PLATFORM": "offscreen",
    })
    result = subprocess.run(
        [str(executable)],
        cwd=executable.parent,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=60,
        check=False,
    )
    if result.returncode != 0:
        output = result.stdout[-4000:]
        raise RuntimeError(
            f"restored QA executable failed with exit code {result.returncode}: {output}"
        )


def _write_windows_zip(source: Path, archive: Path) -> None:
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                target.write(path, (Path(source.name) / path.relative_to(source)).as_posix())


def _write_linux_tar(source: Path, archive: Path) -> None:
    with tarfile.open(archive, "w:gz", dereference=False) as target:
        target.add(source, arcname=source.name, recursive=True)


def _write_macos_zip(source: Path, archive: Path) -> None:
    subprocess.run(
        [
            "ditto",
            "-c",
            "-k",
            "--sequesterRsrc",
            "--keepParent",
            str(source),
            str(archive),
        ],
        check=True,
    )


def _extract_archive(archive: Path, destination: Path, platform_id: str) -> None:
    if platform_id == "linux":
        with tarfile.open(archive, "r:gz") as source:
            _safe_members(source.getnames())
            source.extractall(destination)
        return
    with zipfile.ZipFile(archive) as source:
        _safe_members(source.namelist())
    if platform_id == "macos":
        subprocess.run(["ditto", "-x", "-k", str(archive), str(destination)], check=True)
        return
    with zipfile.ZipFile(archive) as source:
        source.extractall(destination)


def package_qa_archive(
    dist_dir: Path,
    output_dir: Path,
    *,
    system: str | None = None,
    machine: str | None = None,
    verify_startup: bool = True,
) -> dict[str, object]:
    platform_id = _platform_id(system)
    arch_id = _arch_id(machine)
    if platform_id == "macos":
        source = dist_dir / "debrief.app"
        suffix = ".zip"
    else:
        source = dist_dir / "debrief"
        suffix = ".zip" if platform_id == "windows" else ".tar.gz"
    if not source.is_dir():
        raise RuntimeError(f"QA bundle is missing: {source}")
    provenance = _build_provenance(source)

    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / f"debrief-{platform_id}-{arch_id}-unsigned-qa{suffix}"
    archive.unlink(missing_ok=True)
    if platform_id == "macos":
        _write_macos_zip(source, archive)
    elif platform_id == "windows":
        _write_windows_zip(source, archive)
    else:
        _write_linux_tar(source, archive)

    source_symlinks = _symlink_count(source)
    with tempfile.TemporaryDirectory(prefix="debrief-qa-archive-") as temporary:
        extracted_root = Path(temporary)
        _extract_archive(archive, extracted_root, platform_id)
        restored = extracted_root / source.name
        if platform_id == "macos":
            main = restored / "Contents" / "MacOS" / "debrief"
            worker = restored / "Contents" / "MacOS" / "debrief-exercise-worker"
        else:
            extension = ".exe" if platform_id == "windows" else ""
            main = restored / f"debrief{extension}"
            worker = restored / f"debrief-exercise-worker{extension}"
        if not main.is_file() or not worker.is_file():
            raise RuntimeError("QA archive is missing a desktop or exercise executable")
        if platform_id != "windows":
            _assert_executable(main)
            _assert_executable(worker)
            restored_symlinks = _symlink_count(restored)
            if source_symlinks and restored_symlinks != source_symlinks:
                raise RuntimeError(
                    "QA archive did not preserve symlinks: "
                    f"source={source_symlinks} restored={restored_symlinks}"
                )
        if verify_startup:
            _verify_restored_startup(main, extracted_root / "state")

    checksum = _sha256(archive)
    checksum_file = archive.with_name(f"{archive.name}.sha256")
    checksum_file.write_text(f"{checksum}  {archive.name}\n", encoding="ascii")
    report = {
        "platform": platform_id,
        "arch": arch_id,
        "archive": archive.name,
        "bytes": archive.stat().st_size,
        "sha256": checksum,
        "source_symlinks": source_symlinks,
        "version": provenance["version"],
        "build": provenance["build"],
        "source_commit": provenance["source_commit"],
        "repository_commit": provenance["repository_commit"],
        "delivery_kind": provenance["delivery_kind"],
        "restorable": True,
        "restored_startup_verified": verify_startup,
    }
    report_path = archive.with_name(f"{archive.name}.json")
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {**report, "path": str(archive), "report": str(report_path)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "qa-artifacts")
    parser.add_argument("--system")
    parser.add_argument("--machine")
    args = parser.parse_args(argv)
    report = package_qa_archive(
        args.dist.resolve(),
        args.output.resolve(),
        system=args.system,
        machine=args.machine,
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
