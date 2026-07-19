from __future__ import annotations

from pathlib import Path
import tomllib


ROOT = Path(__file__).resolve().parents[1]


def test_project_installs_a_cross_platform_gui_entrypoint() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["project"]["gui-scripts"]["debrief"] == "debrief.__main__:main"
    assert metadata["project"]["readme"] == "README.md"
    dependencies = metadata["project"]["dependencies"]
    assert "keyring>=25.7" in dependencies
    assert "uv" not in metadata.get("tool", {})


def test_public_runtime_and_tooling_do_not_embed_developer_machine_paths() -> None:
    private_markers = ("/Users/a1-6", r"C:\Users\17583", r"G:\.hermes")
    candidates = [
        path
        for root_name in ("src", "installer", "scripts", "tools")
        for path in (ROOT / root_name).rglob("*")
        if path.is_file() and path.suffix in {".py", ".mjs", ".sh", ".spec"}
    ]

    for path in candidates:
        source = path.read_text(encoding="utf-8")
        for marker in private_markers:
            assert marker not in source, f"{path.relative_to(ROOT)} embeds {marker}"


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
        "python scripts/export_public_repository.py",
        "actions/download-artifact@v4",
        "name: debrief-public-ci-source",
        "working-directory: public-repository",
        "path: public-repository/dist/debrief/",
        "actions/upload-artifact@v4",
        "if-no-files-found: error",
    ):
        assert required in workflow


def test_cross_platform_ci_builds_the_exported_public_snapshot() -> None:
    workflow = (ROOT / ".github" / "workflows" / "cross-platform-ci.yml").read_text(
        encoding="utf-8"
    )

    matrix_steps = workflow.split("  source-and-bundle:", maxsplit=1)[1]
    assert "actions/checkout@v4" not in matrix_steps
    assert matrix_steps.count("working-directory: public-repository") == 4
    assert "include-hidden-files: true" in workflow
    assert "git -C build/public-repository status --porcelain" in workflow


def test_contributor_guide_describes_current_three_platform_sandboxes() -> None:
    guide = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")

    assert "macOS 使用 Seatbelt" in guide
    assert "Linux 使用 Bubblewrap" in guide
    assert "冻结 Windows 包使用" in guide
    assert "AppContainer" in guide
    assert "只在 macOS Seatbelt 沙箱内开放" not in guide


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
    assert '"run_live_model_flow_smoke.py"' in source
    assert "cross-platform live model flow failed" in source


def test_cross_platform_live_model_gate_covers_runtime_and_restart_evidence() -> None:
    source = (ROOT / "scripts" / "run_live_model_flow_smoke.py").read_text(
        encoding="utf-8"
    )

    for required in (
        '"--live-model-flow-smoke"',
        '"--live-model-flow-resume-smoke"',
        '"/v1/models"',
        '"/v1/chat/completions"',
        '"runtime_evidence"',
        '"same_process_restart_verified"',
        '"separate_process_restart_verified"',
        '"next_quest_entered"',
        '"10-process-restarted-next-lesson.png"',
    ):
        assert required in source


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
