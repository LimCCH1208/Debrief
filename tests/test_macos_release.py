from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tomllib
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


def _write_notary_evidence(
    tmp_path: Path,
    *,
    submission_id: str = "submission-123",
    report_status: str = "Accepted",
    log_submission_id: str | None = None,
    covered_app: str = "debrief.app",
) -> tuple[Path, Path]:
    report = tmp_path / "notary-report.json"
    report.write_text(
        json.dumps({"id": submission_id, "status": report_status}),
        encoding="utf-8",
    )
    log = tmp_path / "notary-log.json"
    log.write_text(
        json.dumps({
            "jobId": log_submission_id or submission_id,
            "status": "Accepted",
            "issues": [],
            "ticketContents": [
                {"path": f"{covered_app}/Contents/MacOS/debrief", "arch": "arm64"}
            ],
        }),
        encoding="utf-8",
    )
    return report, log


def test_pyinstaller_uses_pyproject_version_and_build_number() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    source = (ROOT / "installer" / "debrief.spec").read_text(encoding="utf-8")

    assert metadata["project"]["version"]
    assert 'PROJECT_METADATA["version"]' in source
    assert 'os.environ.get("DEBRIEF_BUILD_NUMBER", "").strip()' in source
    assert 'public_manifest.get("public_build_floor")' in source
    assert '"CFBundleVersion": BUILD_NUMBER' in source
    assert '"CFBundleShortVersionString": APP_VERSION' in source
    assert '"LSBackgroundOnly": False' in source
    for key in (
        "NSDocumentsFolderUsageDescription",
        "NSDesktopFolderUsageDescription",
        "NSDownloadsFolderUsageDescription",
    ):
        assert f'"{key}"' in source
    assert '"CFBundleShortVersionString": "0.1.0"' not in source


def test_mac_distribution_gates_protected_folder_usage_descriptions() -> None:
    checker = (ROOT / "scripts" / "check-macos-privacy-descriptions.sh").read_text(
        encoding="utf-8"
    )
    qa_source = (ROOT / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")
    release_source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")
    ci_source = (ROOT / ".github" / "workflows" / "macos-ci.yml").read_text(
        encoding="utf-8"
    )

    for key in (
        "NSDocumentsFolderUsageDescription",
        "NSDesktopFolderUsageDescription",
        "NSDownloadsFolderUsageDescription",
    ):
        assert key in checker
    assert '[[ -n "$description" ]]' in checker
    assert 'scripts/check-macos-privacy-descriptions.sh "$APP"' in qa_source
    assert release_source.count("scripts/check-macos-privacy-descriptions.sh") == 2
    assert 'scripts/check-macos-privacy-descriptions.sh "$app"' in ci_source


def test_mac_build_uses_the_shared_monotonic_build_number_resolver() -> None:
    source = (ROOT / "scripts" / "build-mac.sh").read_text(encoding="utf-8")

    assert 'DEBRIEF_BUILD_NUMBER="$(scripts/resolve-mac-build-number.sh)"' in source
    assert 'export DEBRIEF_BUILD_NUMBER' in source


def test_mac_build_number_never_defaults_below_the_committed_floor() -> None:
    floor = int(
        (ROOT / "installer" / "macos-build-number.txt").read_text(encoding="utf-8").strip()
    )
    git_count = int(
        subprocess.run(
            ["git", "rev-list", "--count", "HEAD"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.strip()
    )
    env = dict(os.environ)
    env.pop("DEBRIEF_BUILD_NUMBER", None)
    result = subprocess.run(
        ["bash", "scripts/resolve-mac-build-number.sh"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout
    assert int(result.stdout.strip()) == max(floor, git_count)


def test_mac_build_number_rejects_an_explicit_regression() -> None:
    floor = int(
        (ROOT / "installer" / "macos-build-number.txt").read_text(encoding="utf-8").strip()
    )
    env = dict(os.environ, DEBRIEF_BUILD_NUMBER=str(floor - 1))
    result = subprocess.run(
        ["bash", "scripts/resolve-mac-build-number.sh"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert f"below the committed floor {floor}" in result.stdout


def test_mac_build_number_accepts_a_higher_dotted_override() -> None:
    floor = int(
        (ROOT / "installer" / "macos-build-number.txt").read_text(encoding="utf-8").strip()
    )
    override = f"{floor}.1"
    env = dict(os.environ, DEBRIEF_BUILD_NUMBER=override)
    result = subprocess.run(
        ["bash", "scripts/resolve-mac-build-number.sh"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout
    assert result.stdout.strip() == override


def test_mac_build_uses_the_frozen_dependency_lock() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    source = (ROOT / "scripts" / "build-mac.sh").read_text(encoding="utf-8")

    assert (ROOT / "uv.lock").is_file()
    assert "pytest>=8.0" in metadata["dependency-groups"]["dev"]
    assert "pyinstaller>=6.0" in metadata["dependency-groups"]["dev"]
    assert "uv sync --frozen --group dev" in source


def test_mac_engineering_scripts_do_not_require_elevation_or_real_user_state() -> None:
    build_source = (ROOT / "scripts" / "build-mac.sh").read_text(encoding="utf-8")
    qa_source = (ROOT / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")
    sources = (build_source, qa_source)

    assert all("sudo" not in source for source in sources)
    assert 'UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/build/uv-cache}"' in build_source
    assert 'PYINSTALLER_CONFIG_DIR="${PYINSTALLER_CONFIG_DIR:-$PWD/build/pyinstaller-cache}"' in build_source
    assert "export LITELLM_LOCAL_MODEL_COST_MAP=True" in build_source
    assert 'SMOKE_DATA_ROOT="$PWD/build/app-smoke-data"' in build_source
    assert 'DEBRIEF_DATA_DIR="$SMOKE_DATA_ROOT/launch"' in build_source
    assert 'DEBRIEF_DATA_DIR="$SMOKE_DATA_ROOT/product-flow"' in build_source
    assert 'QA_SMOKE_DATA_ROOT="$PWD/build/qa-packaged-smoke-data"' in qa_source
    assert 'DEBRIEF_DATA_DIR="$PWD/build/qa-dmg-smoke"' in qa_source
    assert all("$HOME" not in source and "/Users/" not in source for source in sources)
    assert "security add-trusted-cert" not in build_source
    assert "security list-keychains" not in build_source
    assert "ensure-mac-local-signing-identity.sh" not in build_source


def test_packaged_smoke_failures_cannot_write_real_user_crash_logs() -> None:
    build_source = (ROOT / "scripts" / "build-mac.sh").read_text(encoding="utf-8")
    qa_source = (ROOT / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")
    release_source = (ROOT / "scripts" / "release-mac.sh").read_text(
        encoding="utf-8"
    )
    keychain_source = (
        ROOT / "scripts" / "check-mac-keychain-upgrade.sh"
    ).read_text(encoding="utf-8")

    assert 'DEBRIEF_DATA_DIR="$SMOKE_DATA_ROOT/product-flow"' in build_source
    for isolated_dir in (
        "credential-store",
        "keychain-upgrade",
        "exercise-sandbox",
        "quest-flow",
        "curriculum-cache",
        "product-flow",
    ):
        assert f'DEBRIEF_DATA_DIR="$QA_SMOKE_DATA_ROOT/{isolated_dir}"' in qa_source
    for isolated_dir in (
        "exercise-sandbox",
        "quest-flow",
        "product-flow",
        "distributed-exercise-sandbox",
        "distributed-quest-flow",
        "distributed-product-flow",
    ):
        assert (
            f'DEBRIEF_DATA_DIR="$RELEASE_SMOKE_DATA_ROOT/{isolated_dir}"'
            in release_source
        )
    assert (
        'SMOKE_DATA_DIR="${DEBRIEF_DATA_DIR:-'
        '$PWD/build/keychain-upgrade-smoke-data}"'
    ) in keychain_source
    assert 'export DEBRIEF_DATA_DIR="$SMOKE_DATA_DIR"' in keychain_source


def test_macos_ci_builds_and_verifies_an_arm64_bundle() -> None:
    source = (ROOT / ".github" / "workflows" / "macos-ci.yml").read_text(
        encoding="utf-8"
    )

    for gate in (
        "runs-on: macos-15",
        "Verify Apple Silicon runner",
        '[[ "$(uname -m)" == "arm64" ]]',
        "sysctl.proc_translated",
        "fetch-depth: 0",
        "python -m pip install uv==0.11.24",
        "scripts/build-mac.sh",
        "scripts/resolve-mac-build-number.sh",
        "CFBundleVersion",
        "CFBundleShortVersionString",
        "LSBackgroundOnly",
        '== "arm64"',
        "debrief-exercise-worker",
        "! otool -L",
        "--exercise-sandbox-smoke",
        "--quest-flow-smoke",
        "--product-flow-smoke",
        "run-live-model-flow-smoke.sh",
        "check-new-macos-crashes.py",
        "--process debrief-exercise-worker",
        "native-crash-gate.json",
        "codesign --verify --deep --strict",
        "actions/upload-artifact@v4",
        "retention-days: 14",
    ):
        assert gate in source
    assert "DEBRIEF_CODESIGN_IDENTITY" not in source
    assert "DEBRIEF_NOTARY_PROFILE" not in source
    assert "debrief-0.1.0" not in source
    assert "runs-on: macos-14" not in source


def test_signed_release_workflow_is_manual_and_keeps_credentials_isolated() -> None:
    source = (ROOT / ".github" / "workflows" / "macos-release.yml").read_text(
        encoding="utf-8"
    )

    for gate in (
        "workflow_dispatch:",
        "runs-on: macos-15",
        "Verify Apple Silicon runner",
        '[[ "$(uname -m)" == "arm64" ]]',
        "sysctl.proc_translated",
        "permissions:\n  contents: read",
        "DEBRIEF_DEVELOPER_ID_P12_BASE64",
        "DEBRIEF_NOTARY_KEY_BASE64",
        "security create-keychain",
        "security import",
        "security set-key-partition-list",
        "notarytool store-credentials",
        "scripts/release-mac.sh",
        "actions/upload-artifact@v4",
        "if-no-files-found: error",
        "if: always()",
        "security delete-keychain",
    ):
        assert gate in source
    assert "pull_request:" not in source
    assert "push:" not in source
    assert "contents: write" not in source
    assert "DEBRIEF_DEVELOPER_ID_P12_PASSWORD }}" in source
    assert "echo $DEVELOPER_ID_P12_PASSWORD" not in source
    assert 'build_base="$(scripts/resolve-mac-build-number.sh)"' in source
    assert "build_base + ${{ github.run_number }}" in source
    assert "build_floor + ${{ github.run_number }}" not in source
    assert "runs-on: macos-14" not in source


def test_unsigned_pr_ci_does_not_reference_release_secrets() -> None:
    source = (ROOT / ".github" / "workflows" / "macos-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "secrets." not in source
    assert "security import" not in source
    assert "notarytool" not in source


def test_runtime_version_matches_release_metadata() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    main_source = (ROOT / "src" / "debrief" / "__main__.py").read_text(encoding="utf-8")

    from debrief import __version__

    assert __version__ == metadata["project"]["version"]
    assert "app.setApplicationVersion(__version__)" in main_source


def test_release_entitlements_are_valid_and_do_not_enable_debugging() -> None:
    path = ROOT / "installer" / "debrief.entitlements"
    tree = ET.parse(path)
    keys = [node.text for node in tree.findall(".//key")]

    assert "com.apple.security.get-task-allow" not in keys
    assert "com.apple.security.cs.disable-library-validation" not in keys


def test_local_qa_entitlements_only_relax_library_validation() -> None:
    path = ROOT / "installer" / "debrief-local-qa.entitlements"
    tree = ET.parse(path)
    keys = [node.text for node in tree.findall(".//key")]

    assert keys == ["com.apple.security.cs.disable-library-validation"]


def test_release_script_contains_every_distribution_gate() -> None:
    source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")
    readiness_source = (
        ROOT / "scripts" / "check_macos_release_readiness.py"
    ).read_text(encoding="utf-8")
    verifier_source = (ROOT / "scripts" / "verify-macos-notary-log.py").read_text(
        encoding="utf-8"
    )
    evidence_source = (ROOT / "scripts" / "macos_release_evidence.py").read_text(
        encoding="utf-8"
    )

    for command in (
        "codesign --verify --deep --strict",
        "release app is missing hardened runtime",
        "release app is missing a secure signing timestamp",
        "--exercise-sandbox-smoke",
        "packaged exercise sandbox smoke failed",
        "--quest-flow-smoke",
        "packaged course quest smoke failed",
        "packaged product flow smoke failed",
        "diskutil image create from",
        "hdiutil verify",
        "notarytool submit",
        "notarytool log",
        "verify-macos-notary-log.py",
        "stapler staple",
        "stapler validate",
        "spctl -a -t open",
        "diskutil image attach",
        'ditto "$VERIFY_MOUNT/debrief.app" "$VERIFY_APP"',
        "distributed app version does not match pyproject.toml",
        "distributed app build number does not match the release",
        "distributed app bundle identifier does not match the release channel",
        "distributed app architecture does not match the release channel",
        "distributed app exercise sandbox smoke failed",
        "distributed app course quest smoke failed",
        "distributed app product flow smoke failed",
        "packaged live model flow smoke failed",
        "distributed app live model flow smoke failed",
        "shasum -a 256",
        "write-macos-release-manifest.py",
        "--notary-report",
        "--notary-log",
        "check-new-macos-crashes.py",
        "--process debrief-exercise-worker",
        "native debrief crash report during signed release verification",
    ):
        assert command in source
    assert "codesign --force --deep" not in source
    assert "status == \"Accepted\"" in source
    assert "verify_notary_log" in verifier_source
    assert 'data.get("issues") or []' in evidence_source
    assert 'data.get("ticketContents")' in evidence_source
    assert "notary log submission id does not match" in evidence_source
    assert "accepted notarization response has no submission id" in source
    assert 'git status --porcelain' in source
    assert 'shasum -a 256 "$(basename "$DMG")"' in source
    assert 'shasum -a 256 "$DMG"' not in source
    assert "check_macos_release_readiness.py" in source
    assert '"security", "find-identity"' in readiness_source
    assert '"xcrun",\n                "notarytool"' in readiness_source
    assert '"diskutil"' in readiness_source


def test_notary_log_verifier_requires_a_ticket_for_the_app(tmp_path: Path) -> None:
    log = tmp_path / "notary-log.json"
    log.write_text(
        json.dumps(
            {
                "status": "Accepted",
                "issues": [],
                "ticketContents": [
                    {"path": "debrief.app/Contents/MacOS/debrief", "arch": "arm64"}
                ],
            }
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [".venv/bin/python", "scripts/verify-macos-notary-log.py", str(log), "debrief.app"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout
    assert "notary ticket covers debrief.app" in result.stdout


def test_notary_log_verifier_rejects_an_uncovered_app(tmp_path: Path) -> None:
    log = tmp_path / "notary-log.json"
    log.write_text(
        json.dumps(
            {
                "status": "Accepted",
                "issues": [],
                "ticketContents": [{"path": "unrelated.app/Contents/MacOS/tool"}],
            }
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [".venv/bin/python", "scripts/verify-macos-notary-log.py", str(log), "debrief.app"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "notary ticket does not cover debrief.app" in result.stdout


def test_release_verifies_the_app_extracted_from_the_stapled_dmg() -> None:
    source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")

    attach = source.index("diskutil image attach")
    extract = source.index('ditto "$VERIFY_MOUNT/debrief.app" "$VERIFY_APP"')
    verify = source.index('codesign --verify --deep --strict --verbose=2 "$VERIFY_APP"')
    checksum = source.index('shasum -a 256 "$(basename "$DMG")"')

    assert attach < extract < verify < checksum
    assert "trap cleanup_mount EXIT" in source
    assert "diskutil eject" in source
    assert "hdiutil detach" not in source


def test_signed_release_manifest_binds_artifact_and_provenance(tmp_path: Path) -> None:
    dmg = tmp_path / "debrief-0.1.0-861-arm64.dmg"
    dmg.write_bytes(b"verified release artifact")
    manifest = tmp_path / "release.json"
    crash_gate = tmp_path / "native-crash-gate.json"
    crash_gate.write_text(
        json.dumps({
            "passed": True,
            "expected_build": "861",
            "new_crash_reports": [],
            "processes": ["debrief", "debrief-exercise-worker"],
        }),
        encoding="utf-8",
    )
    notary_report, notary_log = _write_notary_evidence(tmp_path)
    result = subprocess.run(
        [
            ".venv/bin/python",
            "scripts/write-macos-release-manifest.py",
            "--dmg",
            str(dmg),
            "--output",
            str(manifest),
            "--version",
            "0.1.0",
            "--build",
            "861",
            "--arch",
            "arm64",
            "--bundle-id",
            "ai.debrief.app",
            "--git-commit",
            "0123456789abcdef",
            "--team-id",
            "TEAM123",
            "--notary-report",
            str(notary_report),
            "--notary-log",
            str(notary_log),
            "--native-crash-report",
            str(crash_gate),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout
    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["schema_version"] == 3
    assert data["artifact"] == dmg.name
    assert data["build"] == "861"
    assert data["bundle_id"] == "ai.debrief.app"
    assert data["git_commit"] == "0123456789abcdef"
    assert data["signature"] == {
        "type": "Developer ID Application",
        "team_id": "TEAM123",
        "hardened_runtime": True,
        "secure_timestamp": True,
    }
    assert data["notarization"]["submission_id"] == "submission-123"
    assert data["notarization"]["ticket_covers"] == ["debrief.app"]
    assert data["notarization"]["submission_report"]["file"] == notary_report.name
    assert len(data["notarization"]["submission_report"]["sha256"]) == 64
    assert data["notarization"]["ticket_log"]["file"] == notary_log.name
    assert len(data["notarization"]["ticket_log"]["sha256"]) == 64
    assert data["verification"]["live_model_flow"] is True
    assert data["verification"]["product_flow"] is True
    assert data["verification"]["native_crash_reports"] is True
    assert data["native_crash_report"] == crash_gate.name
    assert data["native_crash_processes"] == [
        "debrief",
        "debrief-exercise-worker",
    ]
    assert all(data["verification"].values())
    assert len(data["sha256"]) == 64


def test_signed_release_manifest_rejects_a_failed_native_crash_gate(tmp_path: Path) -> None:
    dmg = tmp_path / "debrief-0.1.0-876-arm64.dmg"
    dmg.write_bytes(b"release candidate")
    crash_gate = tmp_path / "native-crash-gate.json"
    crash_gate.write_text(
        json.dumps({
            "passed": False,
            "expected_build": "876",
            "new_crash_reports": [{"path": "debrief-876.ips"}],
        }),
        encoding="utf-8",
    )
    notary_report, notary_log = _write_notary_evidence(
        tmp_path,
        submission_id="submission-876",
    )

    result = subprocess.run(
        [
            ".venv/bin/python",
            "scripts/write-macos-release-manifest.py",
            "--dmg", str(dmg),
            "--output", str(tmp_path / "release.json"),
            "--version", "0.1.0",
            "--build", "876",
            "--arch", "arm64",
            "--bundle-id", "ai.debrief.app",
            "--git-commit", "0123456789abcdef",
            "--team-id", "TEAM123",
            "--notary-report", str(notary_report),
            "--notary-log", str(notary_log),
            "--native-crash-report", str(crash_gate),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "does not prove a clean release run" in result.stdout


def test_signed_release_manifest_rejects_missing_worker_crash_coverage(
    tmp_path: Path,
) -> None:
    dmg = tmp_path / "debrief-0.1.0-879-arm64.dmg"
    dmg.write_bytes(b"release candidate")
    crash_gate = tmp_path / "native-crash-gate.json"
    crash_gate.write_text(
        json.dumps({
            "passed": True,
            "expected_build": "879",
            "new_crash_reports": [],
            "processes": ["debrief"],
        }),
        encoding="utf-8",
    )
    notary_report, notary_log = _write_notary_evidence(
        tmp_path,
        submission_id="submission-879",
    )

    result = subprocess.run(
        [
            ".venv/bin/python",
            "scripts/write-macos-release-manifest.py",
            "--dmg", str(dmg),
            "--output", str(tmp_path / "release.json"),
            "--version", "0.1.0",
            "--build", "879",
            "--arch", "arm64",
            "--bundle-id", "ai.debrief.app",
            "--git-commit", "0123456789abcdef",
            "--team-id", "TEAM123",
            "--notary-report", str(notary_report),
            "--notary-log", str(notary_log),
            "--native-crash-report", str(crash_gate),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "does not prove a clean release run" in result.stdout


def test_signed_release_manifest_rejects_unaccepted_notary_report(
    tmp_path: Path,
) -> None:
    dmg = tmp_path / "debrief-0.1.0-882-arm64.dmg"
    dmg.write_bytes(b"release candidate")
    crash_gate = tmp_path / "native-crash-gate.json"
    crash_gate.write_text(
        json.dumps({
            "passed": True,
            "expected_build": "882",
            "new_crash_reports": [],
            "processes": ["debrief", "debrief-exercise-worker"],
        }),
        encoding="utf-8",
    )
    notary_report, notary_log = _write_notary_evidence(
        tmp_path,
        submission_id="submission-882",
        report_status="Invalid",
    )

    result = subprocess.run(
        [
            ".venv/bin/python", "scripts/write-macos-release-manifest.py",
            "--dmg", str(dmg),
            "--output", str(tmp_path / "release.json"),
            "--version", "0.1.0",
            "--build", "882",
            "--arch", "arm64",
            "--bundle-id", "ai.debrief.app",
            "--git-commit", "0123456789abcdef",
            "--team-id", "TEAM123",
            "--notary-report", str(notary_report),
            "--notary-log", str(notary_log),
            "--native-crash-report", str(crash_gate),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "notary submission status is 'Invalid'" in result.stdout


def test_signed_release_manifest_rejects_crossed_notary_jobs(tmp_path: Path) -> None:
    dmg = tmp_path / "debrief-0.1.0-882-arm64.dmg"
    dmg.write_bytes(b"release candidate")
    crash_gate = tmp_path / "native-crash-gate.json"
    crash_gate.write_text(
        json.dumps({
            "passed": True,
            "expected_build": "882",
            "new_crash_reports": [],
            "processes": ["debrief", "debrief-exercise-worker"],
        }),
        encoding="utf-8",
    )
    notary_report, notary_log = _write_notary_evidence(
        tmp_path,
        submission_id="submission-882",
        log_submission_id="different-submission",
    )

    result = subprocess.run(
        [
            ".venv/bin/python", "scripts/write-macos-release-manifest.py",
            "--dmg", str(dmg),
            "--output", str(tmp_path / "release.json"),
            "--version", "0.1.0",
            "--build", "882",
            "--arch", "arm64",
            "--bundle-id", "ai.debrief.app",
            "--git-commit", "0123456789abcdef",
            "--team-id", "TEAM123",
            "--notary-report", str(notary_report),
            "--notary-log", str(notary_log),
            "--native-crash-report", str(crash_gate),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "notary log submission id does not match" in result.stdout


def test_signed_release_workflow_uploads_the_manifest() -> None:
    source = (ROOT / ".github" / "workflows" / "macos-release.yml").read_text(
        encoding="utf-8"
    )

    assert '-f "$dmg.manifest.json"' in source
    assert '-f "$dmg.native-crash-gate.json"' in source
    assert 'printf \'manifest=%s\\n\' "$dmg.manifest.json"' in source
    assert "${{ steps.artifact.outputs.manifest }}" in source
    assert "${{ steps.artifact.outputs.native_crash_gate }}" in source


def test_release_preflight_fails_closed_without_developer_identity() -> None:
    env = dict(os.environ)
    env.pop("DEBRIEF_CODESIGN_IDENTITY", None)
    result = subprocess.run(
        ["bash", "scripts/release-mac.sh", "--preflight"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "set DEBRIEF_CODESIGN_IDENTITY" in result.stdout


def test_release_preflight_rejects_an_incompatible_python_without_traceback(
    tmp_path: Path,
) -> None:
    incompatible_python = tmp_path / "python3"
    incompatible_python.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    incompatible_python.chmod(0o755)
    env = dict(os.environ)
    env["DEBRIEF_READINESS_PYTHON"] = str(incompatible_python)

    result = subprocess.run(
        ["bash", "scripts/release-mac.sh", "--preflight"],
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode != 0
    assert "release preflight requires Python 3.11+" in result.stdout
    assert "DEBRIEF_READINESS_PYTHON" in result.stdout
    assert "Traceback" not in result.stdout


def test_local_qa_package_is_explicitly_not_a_release() -> None:
    source = (ROOT / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")

    for check in (
        "codesign --verify --deep --strict",
        "debrief-exercise-worker",
        "exercise worker must not link Qt",
        "--exercise-sandbox-smoke",
        "mounted DMG exercise sandbox smoke failed",
        "DEBRIEF_QA_APP",
        "DEBRIEF_QA_APP requires --skip-build",
        "--skip-build [app-path]",
        "QA app bundle does not exist",
        "scripts/resolve-mac-build-number.sh",
        "CFBundleIdentifier",
        "CFBundleShortVersionString",
        "CFBundleVersion",
        "bundle is marked as a background-only app",
        "check-macos-privacy-descriptions.sh",
        "lipo -archs",
        "diskutil image create from",
        "hdiutil verify",
        "diskutil image attach",
        "diskutil eject",
        "DEBRIEF_USE_KEYCHAIN=0",
        "DEBRIEF_SMOKE_EXIT_MS=1200",
        "packaged app data directory is not private",
        "packaged app database directory is not private",
        "packaged app database file is not private",
        "qa-install-smoke",
        "installed app build number does not match the QA package",
        "installed app did not initialize its database",
        "reinstall did not preserve isolated user data",
        "reinstall changed the existing user database",
        "reinstalled app database file is not private",
        "installed app wrote a crash log during launch validation",
        "check-new-macos-crashes.py",
        "--process debrief-exercise-worker",
        "native debrief crash report during QA packaging",
        "shasum -a 256",
    ):
        assert check in source
    assert '"signature": "%s"' in source
    assert 'SIGNATURE_MODE="local-adhoc"' in source
    assert "KEYCHAIN_IDENTITY_STABLE=false" in source
    assert "KEYCHAIN_IDENTITY_STABLE=true" in source
    assert "local QA ad-hoc signature is missing the stable app requirement" in source
    assert 'designated => identifier "ai.debrief.app"' in source
    assert 'designated requirement is tied to one build hash' in source
    assert '"keychain_identity_stable": %s' in source
    assert '"keychain_roundtrip_gate": true' in source
    assert '"keychain_cross_build_gate": %s' in source
    assert "Credentials from older builds may need one final re-entry" in source
    assert '"notarized": false' in source
    assert '"installed_launches": 3' in source
    assert '"idle_power_gate": true' in source
    assert '"idle_power_report": "%s"' in source
    assert '"installed_data_preserved": true' in source
    assert '"installed_database_preserved": true' in source
    assert '"native_crash_gate": true' in source
    assert '"native_crash_processes": ["debrief", "debrief-exercise-worker"]' in source
    assert "LOCAL QA BUILD ONLY" in source
    assert "notarytool" not in source
    assert "hdiutil detach" not in source
    assert 'shasum -a 256 "$(basename "$DMG")"' in source
    assert 'shasum -a 256 "$DMG"' not in source


def test_release_rejects_a_background_only_app_bundle() -> None:
    source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")

    assert "LSBackgroundOnly" in source
    assert "release bundle is marked as a background-only app" in source


def test_local_qa_package_script_has_valid_shell_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", "scripts/package-mac-qa.sh"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout


def test_local_qa_install_script_has_valid_shell_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", "scripts/install-mac-qa-app.sh"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout


def test_clean_mac_artifact_script_has_valid_shell_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", "scripts/build-clean-mac-artifact.sh"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout


def test_clean_mac_artifact_builds_an_exact_commit_and_exports_all_evidence() -> None:
    source = (ROOT / "scripts" / "build-clean-mac-artifact.sh").read_text(
        encoding="utf-8"
    )

    for required in (
        'rev-parse --verify "$REVISION^{commit}"',
        'TEMP_ROOT="$(cd "$TEMP_ROOT" && pwd -P)"',
        'worktree add --detach "$WORKTREE" "$COMMIT"',
        'worktree remove --force "$WORKTREE"',
        '"$UV_BIN" sync --frozen --group dev',
        "scripts/package-mac-qa.sh",
        "scripts/release-mac.sh",
        '"$PREFIX.manifest.json"',
        '"$PREFIX.native-crash-gate.json"',
        '"$PREFIX.idle-power.json"',
        '"notary-log-${VERSION}-${BUILD_NUMBER}.json"',
        'temporary="$target.incoming.$$"',
        'mv -f "$temporary" "$target"',
        'shasum -a 256 -c "$PREFIX.sha256"',
    ):
        assert required in source


def test_release_script_has_valid_shell_syntax() -> None:
    result = subprocess.run(
        ["bash", "-n", "scripts/release-mac.sh"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )

    assert result.returncode == 0, result.stdout


def test_release_script_supports_a_clean_worktree_python_override() -> None:
    source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")

    assert 'READINESS_PYTHON="${DEBRIEF_READINESS_PYTHON:-}"' in source
    assert "import sys, tomllib" in source
