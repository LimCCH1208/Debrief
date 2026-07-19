#!/usr/bin/env python3
"""Build an independently restorable public-source QA delivery."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MAC_ONLY_TESTS = (
    "tests/test_macos_release.py",
    "tests/test_macos_release_readiness.py",
    "tests/test_macos_packaging.py",
    "tests/test_macos_crash_gate.py",
    "tests/test_soak_mac_runtime.py",
)


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    })
    return env


def _git_args(*args: str) -> list[str]:
    return [
        "git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        f"core.hooksPath={os.devnull}",
        *args,
    ]


def _run(
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str] | None = None,
    capture: bool = False,
    timeout: int = 3600,
) -> str:
    print(f"+ {' '.join(args)}", flush=True)
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        check=False,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        timeout=timeout,
    )
    output = result.stdout or ""
    if capture and output:
        print(output, end="" if output.endswith("\n") else "\n", flush=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"command failed with exit code {result.returncode}: {' '.join(args)}"
        )
    return output


def _git_output(*args: str, cwd: Path) -> str:
    return _run(
        _git_args(*args),
        cwd=cwd,
        env=_git_env(),
        capture=True,
    ).strip()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_checksums(directory: Path) -> None:
    files = sorted(path for path in directory.iterdir() if path.is_file())
    lines = [f"{_sha256(path)}  {path.name}" for path in files]
    (directory / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="ascii")


def _verify_source_archive(path: Path) -> None:
    with tarfile.open(path, "r:gz") as archive:
        names = set(archive.getnames())
    if "debrief/PUBLIC_SOURCE_MANIFEST.json" not in names:
        raise RuntimeError("public source archive is missing its manifest")


def _pytest_args() -> list[str]:
    args = ["uv", "run", "pytest", "tests", "-q"]
    if platform.system() != "Darwin":
        for test in MAC_ONLY_TESTS:
            args.append(f"--ignore={test}")
    return args


def _passed_test_count(output: str) -> int:
    matches = re.findall(r"(\d+) passed", output)
    if not matches:
        raise RuntimeError("pytest completed without a parseable passed-test count")
    return int(matches[-1])


def build_public_source_qa(
    revision: str,
    output_root: Path,
) -> dict[str, Any]:
    if shutil.which("git") is None:
        raise RuntimeError("git is required")
    if shutil.which("uv") is None:
        raise RuntimeError("uv is required")

    commit = _git_output("rev-parse", "--verify", f"{revision}^{{commit}}", cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix="debrief-public-source-qa-") as temp_text:
        temp = Path(temp_text)
        source = temp / "source"
        public = temp / "public"
        staged = temp / "artifacts"
        clone = temp / "restored"
        source_report = temp / "public-source-report.json"
        worktree_added = False
        try:
            _run(
                _git_args("worktree", "add", "--detach", str(source), commit),
                cwd=ROOT,
                env=_git_env(),
            )
            worktree_added = True
            if _git_output("status", "--porcelain", cwd=source):
                raise RuntimeError("temporary source worktree is not clean")

            _run(
                [
                    sys.executable,
                    "scripts/check_public_source.py",
                    "--allow-missing-license",
                    "--output",
                    str(source_report),
                ],
                cwd=source,
            )
            _run(
                [
                    sys.executable,
                    "scripts/export_public_repository.py",
                    str(public),
                    "--allow-missing-license",
                ],
                cwd=source,
            )
            manifest_path = public / "PUBLIC_SOURCE_MANIFEST.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("source_commit") != commit:
                raise RuntimeError("public export source commit does not match the revision")
            if manifest.get("source_dirty"):
                raise RuntimeError("public export came from a dirty source snapshot")
            build = int(manifest["public_build_floor"])
            env = os.environ.copy()
            env.update({
                "DEBRIEF_BUILD_NUMBER": str(build),
                "DEBRIEF_SOURCE_COMMIT": commit,
                "DEBRIEF_DELIVERY_KIND": "public-source-qa",
                "LITELLM_LOCAL_MODEL_COST_MAP": "True",
                "QT_QPA_PLATFORM": "offscreen",
            })
            _run(["uv", "sync", "--frozen", "--group", "dev"], cwd=public, env=env)
            test_output = _run(
                _pytest_args(),
                cwd=public,
                env=env,
                capture=True,
            )
            test_count = _passed_test_count(test_output)
            _run(
                [
                    "uv",
                    "run",
                    "pyinstaller",
                    "installer/debrief.spec",
                    "--noconfirm",
                    "--clean",
                ],
                cwd=public,
                env=env,
            )
            _run(
                ["uv", "run", "python", "scripts/verify-cross-platform-bundle.py"],
                cwd=public,
                env=env,
            )
            qa_dir = temp / "host-qa"
            _run(
                [
                    "uv",
                    "run",
                    "python",
                    "scripts/package_cross_platform_qa.py",
                    "--output",
                    str(qa_dir),
                ],
                cwd=public,
                env=env,
            )
            if _git_output("status", "--porcelain", cwd=public):
                raise RuntimeError("verification changed the exported public repository")

            staged.mkdir(parents=True, exist_ok=True)
            shutil.copy2(manifest_path, staged / manifest_path.name)
            shutil.copy2(source_report, staged / source_report.name)
            for path in qa_dir.iterdir():
                shutil.copy2(path, staged / path.name)

            bundle = staged / "debrief-public-source.bundle"
            source_archive = staged / "debrief-public-source.tar.gz"
            _run(
                _git_args("bundle", "create", str(bundle), "--all"),
                cwd=public,
                env=_git_env(),
            )
            _run(
                _git_args(
                    "archive",
                    "--format=tar.gz",
                    "--prefix=debrief/",
                    f"--output={source_archive}",
                    "HEAD",
                ),
                cwd=public,
                env=_git_env(),
            )
            _run(
                _git_args("bundle", "verify", str(bundle)),
                cwd=public,
                env=_git_env(),
            )
            _verify_source_archive(source_archive)
            _run(
                _git_args("clone", str(bundle), str(clone)),
                cwd=temp,
                env=_git_env(),
            )
            _run(
                _git_args("fsck", "--full"),
                cwd=clone,
                env=_git_env(),
            )

            delivery = {
                "schema_version": 1,
                "source_commit": commit,
                "public_repository_commit": _git_output("rev-parse", "HEAD", cwd=public),
                "build": build,
                "host_platform": platform.system(),
                "host_arch": platform.machine(),
                "tests_passed": test_count,
                "delivery_kind": "internal-qa",
                "publish_ready": False,
                "source_publish_ready": bool(manifest.get("publish_ready")),
                "license_present": bool(manifest.get("license_present")),
                "gates": {
                    "public_source_policy": True,
                    "frozen_dependencies": True,
                    "full_tests": True,
                    "frozen_product_flow": True,
                    "restorable_host_archive": True,
                    "git_bundle_restore": True,
                    "git_fsck": True,
                },
            }
            (staged / "delivery-report.json").write_text(
                json.dumps(delivery, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            _write_checksums(staged)

            target = output_root / f"build-{build}"
            incoming = output_root / f".build-{build}.incoming-{os.getpid()}"
            output_root.mkdir(parents=True, exist_ok=True)
            if target.exists() or incoming.exists():
                raise RuntimeError(f"public-source QA output already exists: {target}")
            shutil.copytree(staged, incoming)
            incoming.replace(target)
            return {**delivery, "path": str(target)}
        finally:
            if worktree_added:
                subprocess.run(
                    _git_args("worktree", "remove", "--force", str(source)),
                    cwd=ROOT,
                    env=_git_env(),
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("revision", nargs="?", default="HEAD")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=ROOT / "dist" / "public-source-qa",
    )
    args = parser.parse_args(argv)
    result = build_public_source_qa(args.revision, args.output_root.resolve())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
