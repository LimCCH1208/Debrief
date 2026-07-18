from __future__ import annotations

from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def test_project_installs_a_cross_platform_gui_entrypoint() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["project"]["gui-scripts"]["debrief"] == "debrief.__main__:main"
    dependencies = metadata["project"]["dependencies"]
    assert "keyring>=25.7" in dependencies
    assert "uv" not in metadata.get("tool", {})


def test_frozen_lock_is_not_restricted_to_macos_arm64() -> None:
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")

    assert "resolution-markers =" not in lock
    assert "supported-markers =" not in lock
    assert "required-markers =" not in lock
    assert 'name = "pefile"' in lock
    assert 'name = "pywin32-ctypes"' in lock
    assert 'name = "keyring"' in lock
    assert 'name = "secretstorage"' in lock


def test_cross_platform_ci_builds_and_smokes_all_three_desktop_targets() -> None:
    workflow = (ROOT / ".github" / "workflows" / "cross-platform-ci.yml").read_text(
        encoding="utf-8"
    )

    for required in (
        "windows-2025",
        "macos-15",
        "ubuntu-24.04",
        "uv sync --frozen --group dev",
        "uv run pytest tests -q",
        "uv run pyinstaller installer/debrief.spec --noconfirm --clean",
        "uv run python scripts/verify-cross-platform-bundle.py",
        "sudo apt-get update && sudo apt-get install -y bubblewrap",
        "actions/upload-artifact@v4",
        "if-no-files-found: error",
    ):
        assert required in workflow


def test_bundle_verifier_runs_real_course_and_product_smokes() -> None:
    source = (ROOT / "scripts" / "verify-cross-platform-bundle.py").read_text(
        encoding="utf-8"
    )

    assert '"debrief.exe" if os.name == "nt" else "debrief"' in source
    assert '"--quest-flow-smoke"' in source
    assert '"--product-flow-smoke"' in source
    assert '"--exercise-sandbox-contract-smoke"' in source
    assert '"QT_QPA_PLATFORM": "offscreen"' in source
    assert 'env.pop("DEBRIEF_USE_KEYCHAIN", None)' in source
    assert '"DEBRIEF_SMOKE_EXIT_MS": "350"' in source
    assert "native credential-store startup failed" in source


def test_pyinstaller_applies_the_project_icon_to_desktop_executables() -> None:
    spec = (ROOT / "installer" / "debrief.spec").read_text(encoding="utf-8")

    assert 'app_icon = PROJECT_ROOT / "assets" / "app_icon.png"' in spec
    assert 'icon=str(app_icon)' in spec


def test_linux_has_explicit_cjk_and_monospace_font_fallbacks() -> None:
    theme = (ROOT / "src" / "debrief" / "ui" / "theme.py").read_text(encoding="utf-8")
    main = (ROOT / "src" / "debrief" / "__main__.py").read_text(encoding="utf-8")

    assert '_PLATFORM == "windows"' in theme
    assert '"Noto Sans CJK SC"' in theme
    assert '"DejaVu Sans Mono"' in theme
    assert 'family = "Noto Sans CJK SC"' in main
