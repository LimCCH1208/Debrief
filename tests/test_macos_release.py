from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tomllib
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


def test_pyinstaller_uses_pyproject_version_and_build_number() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    source = (ROOT / "installer" / "debrief.spec").read_text(encoding="utf-8")

    assert metadata["project"]["version"]
    assert 'PROJECT_METADATA["version"]' in source
    assert 'os.environ.get("DEBRIEF_BUILD_NUMBER", "1")' in source
    assert '"CFBundleVersion": BUILD_NUMBER' in source
    assert '"CFBundleShortVersionString": APP_VERSION' in source
    assert '"CFBundleShortVersionString": "0.1.0"' not in source


def test_release_entitlements_are_valid_and_do_not_enable_debugging() -> None:
    path = ROOT / "installer" / "debrief.entitlements"
    tree = ET.parse(path)
    keys = [node.text for node in tree.findall(".//key")]

    assert "com.apple.security.get-task-allow" not in keys


def test_release_script_contains_every_distribution_gate() -> None:
    source = (ROOT / "scripts" / "release-mac.sh").read_text(encoding="utf-8")

    for command in (
        "security find-identity",
        "codesign --verify --deep --strict",
        "hdiutil create",
        "hdiutil verify",
        "notarytool submit",
        "stapler staple",
        "stapler validate",
        "spctl -a -t open",
        "shasum -a 256",
    ):
        assert command in source
    assert "codesign --force --deep" not in source
    assert "status == \"Accepted\"" in source
    assert 'git status --porcelain' in source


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
