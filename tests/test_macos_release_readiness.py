from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

from scripts.check_macos_release_readiness import (
    _is_github_repository_origin,
    collect_readiness,
)


IDENTITY = "Developer ID Application: Release Team (TEAM123)"


def _project(tmp_path: Path) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "debrief"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    return tmp_path


def _completed(command: list[str], returncode: int, stdout: str = ""):
    return subprocess.CompletedProcess(command, returncode, stdout)


@pytest.mark.parametrize(
    "remote",
    (
        "git@github.com:example/debrief.git",
        "ssh://git@github.com/example/debrief.git",
        "https://github.com/example/debrief.git",
    ),
)
def test_release_readiness_accepts_github_repository_origins(remote: str) -> None:
    assert _is_github_repository_origin(remote)


@pytest.mark.parametrize(
    "remote",
    (
        "/tmp/debrief-source",
        "file:///tmp/debrief-source",
        "https://gitlab.com/example/debrief.git",
        "http://github.com/example/debrief.git",
        "https://token@github.com/example/debrief.git",
        "https://github.com/example",
    ),
)
def test_release_readiness_rejects_non_github_or_credentialed_origins(
    remote: str,
) -> None:
    assert not _is_github_repository_origin(remote)


def test_release_readiness_reports_all_three_ready_levels(tmp_path: Path) -> None:
    root = _project(tmp_path)

    def runner(command, *, cwd, timeout=20.0):
        del cwd, timeout
        key = tuple(command)
        responses = {
            ("sysctl", "-in", "sysctl.proc_translated"): (0, "0\n"),
            ("bash", "scripts/resolve-mac-build-number.sh"): (0, "888\n"),
            ("git", "rev-parse", "--verify", "HEAD"): (0, "abc123\n"),
            ("git", "status", "--porcelain"): (0, ""),
            ("security", "find-identity", "-v", "-p", "codesigning"): (
                0,
                f'1) ABCDEF "{IDENTITY}"\n',
            ),
            (
                "xcrun", "notarytool", "history", "--keychain-profile",
                "debrief-notary", "--output-format", "json",
            ): (0, '{"history": []}\n'),
            ("git", "remote", "get-url", "origin"): (
                0,
                "git@github.com:example/debrief.git\n",
            ),
        }
        return _completed(list(command), *responses.get(key, (127, "")))

    data = collect_readiness(
        root,
        environ={
            "DEBRIEF_CODESIGN_IDENTITY": IDENTITY,
            "DEBRIEF_NOTARY_PROFILE": "debrief-notary",
            "DEBRIEF_TARGET_ARCH": "arm64",
        },
        system="Darwin",
        machine="arm64",
        which=lambda name: f"/usr/bin/{name}",
        runner=runner,
    )

    assert data["ready"] is True
    assert data["readiness"] == {
        "local_build_ready": True,
        "signed_release_ready": True,
        "hosted_release_ready": True,
    }
    assert all(row["status"] == "pass" for row in data["checks"])
    assert IDENTITY not in json.dumps(data)


def test_release_readiness_aggregates_independent_failures(tmp_path: Path) -> None:
    root = _project(tmp_path)

    def runner(command, *, cwd, timeout=20.0):
        del cwd, timeout
        key = tuple(command)
        responses = {
            ("git", "rev-parse", "--verify", "HEAD"): (0, "abc123\n"),
            ("git", "status", "--porcelain"): (0, " M src/debrief/app.py\n"),
            ("git", "remote", "get-url", "origin"): (2, ""),
        }
        return _completed(list(command), *responses.get(key, (127, "")))

    data = collect_readiness(
        root,
        environ={},
        system="Linux",
        machine="x86_64",
        which=lambda name: None if name in {"codesign", "security", "xcrun"} else f"/bin/{name}",
        runner=runner,
    )
    failed = {
        row["id"] for row in data["checks"] if row["status"] == "fail"
    }

    assert {
        "macos_host",
        "native_arm64_host",
        "required_commands",
        "build_number",
        "clean_worktree",
        "codesign_identity_configured",
        "codesign_identity_format",
        "codesign_identity_installed",
        "notary_profile_authenticated",
        "git_origin",
    }.issubset(failed)
    assert data["ready"] is False
    assert data["readiness"] == {
        "local_build_ready": False,
        "signed_release_ready": False,
        "hosted_release_ready": False,
    }


def test_release_readiness_keeps_git_remote_out_of_local_signed_gate(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)

    def runner(command, *, cwd, timeout=20.0):
        del cwd, timeout
        key = tuple(command)
        if key == ("git", "remote", "get-url", "origin"):
            return _completed(list(command), 2)
        responses = {
            ("sysctl", "-in", "sysctl.proc_translated"): "0\n",
            ("bash", "scripts/resolve-mac-build-number.sh"): "888\n",
            ("git", "rev-parse", "--verify", "HEAD"): "abc123\n",
            ("git", "status", "--porcelain"): "",
            ("security", "find-identity", "-v", "-p", "codesigning"): IDENTITY,
            (
                "xcrun", "notarytool", "history", "--keychain-profile",
                "debrief-notary", "--output-format", "json",
            ): "{}",
        }
        return _completed(list(command), 0, responses.get(key, ""))

    data = collect_readiness(
        root,
        environ={"DEBRIEF_CODESIGN_IDENTITY": IDENTITY},
        system="Darwin",
        machine="arm64",
        which=lambda name: f"/usr/bin/{name}",
        runner=runner,
    )

    assert data["readiness"]["signed_release_ready"] is True
    assert data["readiness"]["hosted_release_ready"] is False
