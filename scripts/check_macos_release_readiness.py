#!/usr/bin/env python3
"""Report every macOS release prerequisite without exposing credentials."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import tomllib
from typing import Any
from urllib.parse import urlsplit


_BUILD_NUMBER = re.compile(r"^[0-9]+(?:[.][0-9]+)*$")
_GITHUB_SCP_REMOTE = re.compile(
    r"^(?:git|ssh)@github[.]com:[^/\s:]+/[^/\s:]+(?:[.]git)?$",
    re.IGNORECASE,
)
_REQUIRED_COMMANDS = (
    "awk",
    "bash",
    "codesign",
    "diskutil",
    "ditto",
    "git",
    "grep",
    "head",
    "hdiutil",
    "lipo",
    "plutil",
    "security",
    "sed",
    "shasum",
    "spctl",
    "xcrun",
)


def _run(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout: float = 20.0,
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(command),
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(list(command), 127, "")


def _check(
    check_id: str,
    group: str,
    passed: bool,
    summary: str,
    remediation: str = "",
) -> dict[str, Any]:
    return {
        "id": check_id,
        "group": group,
        "status": "pass" if passed else "fail",
        "summary": summary,
        "remediation": "" if passed else remediation,
    }


def _is_github_repository_origin(value: str) -> bool:
    """Accept only credential-free GitHub HTTPS or SSH repository remotes."""
    remote = str(value or "").strip()
    if _GITHUB_SCP_REMOTE.fullmatch(remote):
        return True
    parsed = urlsplit(remote)
    if parsed.scheme not in {"https", "ssh"}:
        return False
    if (parsed.hostname or "").casefold() != "github.com":
        return False
    if parsed.password is not None:
        return False
    if parsed.scheme == "https" and parsed.username is not None:
        return False
    if parsed.scheme == "ssh" and parsed.username not in {None, "git"}:
        return False
    parts = [part for part in parsed.path.split("/") if part]
    return len(parts) == 2 and parts[0] not in {".", ".."} and parts[1] not in {
        ".git",
        ".",
        "..",
    }


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        dir=path.parent,
        encoding="utf-8",
        prefix=f".{path.name}.",
        delete=False,
    ) as target:
        json.dump(data, target, ensure_ascii=True, indent=2, sort_keys=True)
        target.write("\n")
        temporary = Path(target.name)
    os.replace(temporary, path)


def collect_readiness(
    root: Path,
    *,
    environ: Mapping[str, str] | None = None,
    system: str | None = None,
    machine: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
    runner: Callable[..., subprocess.CompletedProcess[str]] = _run,
) -> dict[str, Any]:
    root = root.resolve()
    env = dict(os.environ if environ is None else environ)
    current_system = system or platform.system()
    current_machine = machine or platform.machine()
    target_arch = env.get("DEBRIEF_TARGET_ARCH", "arm64").strip()
    identity = env.get("DEBRIEF_CODESIGN_IDENTITY", "").strip()
    notary_profile = env.get("DEBRIEF_NOTARY_PROFILE", "debrief-notary").strip()

    checks: list[dict[str, Any]] = []
    checks.append(_check(
        "macos_host",
        "local",
        current_system == "Darwin",
        "host is macOS" if current_system == "Darwin" else "macOS is required",
        "Run the release from an Apple Silicon Mac or the macOS release workflow.",
    ))

    translated = False
    if current_system == "Darwin" and which("sysctl"):
        translated_result = runner(
            ["sysctl", "-in", "sysctl.proc_translated"], cwd=root, timeout=5.0
        )
        translated = (
            translated_result.returncode == 0
            and translated_result.stdout.strip() == "1"
        )
    native_arm64 = current_machine == "arm64" and not translated
    checks.append(_check(
        "native_arm64_host",
        "local",
        native_arm64,
        "host is native arm64" if native_arm64 else "native Apple Silicon is required",
        "Run outside Rosetta on an arm64 Mac or use the macos-15 GitHub runner.",
    ))
    checks.append(_check(
        "target_arch",
        "local",
        target_arch == "arm64",
        f"target architecture is {target_arch or 'unset'}",
        "Set DEBRIEF_TARGET_ARCH=arm64.",
    ))

    version = ""
    try:
        metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        version = str(metadata["project"]["version"]).strip()
    except (KeyError, OSError, tomllib.TOMLDecodeError, TypeError):
        pass
    checks.append(_check(
        "project_version",
        "local",
        bool(version),
        f"project version is {version}" if version else "project version is missing",
        "Set project.version in pyproject.toml.",
    ))

    missing_commands = [name for name in _REQUIRED_COMMANDS if not which(name)]
    checks.append(_check(
        "required_commands",
        "local",
        not missing_commands,
        (
            "all macOS release commands are available"
            if not missing_commands
            else "missing required commands: " + ", ".join(missing_commands)
        ),
        "Install Xcode Command Line Tools and make the missing commands available on PATH.",
    ))

    build_number = ""
    if which("bash"):
        build_result = runner(
            ["bash", "scripts/resolve-mac-build-number.sh"], cwd=root, timeout=10.0
        )
        if build_result.returncode == 0:
            build_number = build_result.stdout.strip()
    valid_build = bool(_BUILD_NUMBER.fullmatch(build_number))
    checks.append(_check(
        "build_number",
        "local",
        valid_build,
        f"build number is {build_number}" if valid_build else "build number is invalid",
        "Use a digits-and-dots DEBRIEF_BUILD_NUMBER not below the committed floor.",
    ))

    git_commit = runner(["git", "rev-parse", "--verify", "HEAD"], cwd=root)
    has_commit = git_commit.returncode == 0 and bool(git_commit.stdout.strip())
    checks.append(_check(
        "git_commit",
        "local",
        has_commit,
        "Git commit is available" if has_commit else "Git commit is unavailable",
        "Create a commit before preparing a release.",
    ))

    git_status = runner(["git", "status", "--porcelain"], cwd=root)
    clean_tree = git_status.returncode == 0 and not git_status.stdout.strip()
    checks.append(_check(
        "clean_worktree",
        "signed_release",
        clean_tree,
        "working tree is clean" if clean_tree else "working tree has uncommitted files",
        "Commit the intended release changes and keep unrelated files out of the release checkout.",
    ))

    identity_configured = bool(identity)
    checks.append(_check(
        "codesign_identity_configured",
        "signed_release",
        identity_configured,
        (
            "Developer ID identity is configured"
            if identity_configured
            else "set DEBRIEF_CODESIGN_IDENTITY to a Developer ID Application identity"
        ),
        "Set DEBRIEF_CODESIGN_IDENTITY to the exact installed Developer ID Application identity.",
    ))
    identity_format = identity.startswith("Developer ID Application:")
    checks.append(_check(
        "codesign_identity_format",
        "signed_release",
        identity_format,
        (
            "release identity has the Developer ID Application type"
            if identity_format
            else "release identity must be Developer ID Application"
        ),
        "Use a Developer ID Application certificate, not Apple Development or ad-hoc signing.",
    ))

    identity_installed = False
    any_developer_identity = False
    if which("security"):
        identities = runner(
            ["security", "find-identity", "-v", "-p", "codesigning"],
            cwd=root,
        )
        if identities.returncode == 0:
            any_developer_identity = "Developer ID Application:" in identities.stdout
            identity_installed = (
                identity in identities.stdout if identity_format else any_developer_identity
            )
    if identity_installed and not identity_format:
        identity_summary = "Developer ID identity is installed but not selected"
    elif identity_installed:
        identity_summary = "Developer ID identity is installed in the current keychain"
    else:
        identity_summary = "Developer ID identity is not installed in the current keychain"
    checks.append(_check(
        "codesign_identity_installed",
        "signed_release",
        identity_installed,
        identity_summary,
        "Import the matching certificate and private key into an accessible keychain.",
    ))

    notary_authenticated = False
    if notary_profile and which("xcrun"):
        notary_result = runner(
            [
                "xcrun",
                "notarytool",
                "history",
                "--keychain-profile",
                notary_profile,
                "--output-format",
                "json",
            ],
            cwd=root,
        )
        notary_authenticated = notary_result.returncode == 0
    checks.append(_check(
        "notary_profile_authenticated",
        "signed_release",
        notary_authenticated,
        (
            "notary profile authenticated"
            if notary_authenticated
            else "notary profile is missing or cannot authenticate"
        ),
        "Store valid credentials with xcrun notarytool store-credentials and retry.",
    ))

    remote_result = runner(["git", "remote", "get-url", "origin"], cwd=root)
    remote_url = remote_result.stdout.strip() if remote_result.returncode == 0 else ""
    has_remote = _is_github_repository_origin(remote_url)
    if has_remote:
        remote_summary = "GitHub origin is configured"
    elif remote_url:
        remote_summary = "Git origin is not a GitHub HTTPS/SSH repository"
    else:
        remote_summary = "Git origin is not configured"
    checks.append(_check(
        "git_origin",
        "hosted_release",
        has_remote,
        remote_summary,
        "Add the intended GitHub repository as origin before running hosted release workflows.",
    ))

    local_ready = all(
        row["status"] == "pass" for row in checks if row["group"] == "local"
    )
    signed_ready = local_ready and all(
        row["status"] == "pass"
        for row in checks
        if row["group"] == "signed_release"
    )
    hosted_ready = signed_ready and all(
        row["status"] == "pass"
        for row in checks
        if row["group"] == "hosted_release"
    )
    return {
        "schema_version": 1,
        "product": "debrief",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "version": version,
        "build": build_number,
        "target_arch": target_arch,
        "ready": signed_ready,
        "readiness": {
            "local_build_ready": local_ready,
            "signed_release_ready": signed_ready,
            "hosted_release_ready": hosted_ready,
        },
        "checks": checks,
    }


def _print_text(data: Mapping[str, Any]) -> None:
    print("debrief macOS release readiness")
    for row in data["checks"]:
        marker = "PASS" if row["status"] == "pass" else "FAIL"
        print(f"[{marker}] {row['id']}: {row['summary']}")
        if row["remediation"]:
            print(f"       fix: {row['remediation']}")
    readiness = data["readiness"]
    print(
        "readiness: local={local} signed={signed} hosted={hosted}".format(
            local="ready" if readiness["local_build_ready"] else "blocked",
            signed="ready" if readiness["signed_release_ready"] else "blocked",
            hosted="ready" if readiness["hosted_release_ready"] else "blocked",
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = collect_readiness(args.root)
    if args.output is not None:
        _write_json(args.output, data)
    if args.json:
        print(json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True))
    else:
        _print_text(data)
    return 0 if data["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
