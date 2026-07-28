from __future__ import annotations

from pathlib import Path
import importlib.util
import json
import os
import platform
import stat
import tomllib
import zipfile

import pytest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_SPEC = importlib.util.spec_from_file_location(
    "package_cross_platform_qa",
    ROOT / "scripts" / "package_cross_platform_qa.py",
)
assert PACKAGE_SPEC and PACKAGE_SPEC.loader
package_cross_platform_qa = importlib.util.module_from_spec(PACKAGE_SPEC)
PACKAGE_SPEC.loader.exec_module(package_cross_platform_qa)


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
        "uv run python scripts/package_cross_platform_qa.py",
        "sudo apt-get update && sudo apt-get install -y bubblewrap",
        "python scripts/export_public_repository.py",
        "actions/download-artifact@v4",
        "name: debrief-public-ci-source",
        "working-directory: public-repository",
        "path: public-repository/dist/qa-artifacts/",
        "compression-level: 0",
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
    assert matrix_steps.count("working-directory: public-repository") == 5
    assert "include-hidden-files: true" in workflow
    assert "git -C build/public-repository status --porcelain" in workflow


def _fake_bundle(dist: Path, *, windows: bool = False) -> Path:
    bundle = dist / "debrief"
    bundle.mkdir(parents=True)
    extension = ".exe" if windows else ""
    for name in (f"debrief{extension}", f"debrief-exercise-worker{extension}"):
        executable = bundle / name
        executable.write_bytes(b"qa executable")
        executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    (bundle / "debrief-build-provenance.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "product": "debrief",
                "version": "0.1.0",
                "build": "123",
                "source_commit": "a" * 40,
                "repository_commit": "b" * 40,
                "delivery_kind": "test",
                "public_source_snapshot": False,
            }
        ),
        encoding="utf-8",
    )
    return bundle


def test_windows_qa_archive_contains_both_frozen_executables(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    _fake_bundle(dist, windows=True)

    report = package_cross_platform_qa.package_qa_archive(
        dist,
        tmp_path / "out",
        system="Windows",
        machine="AMD64",
        verify_startup=False,
    )

    archive = Path(report["path"])
    with zipfile.ZipFile(archive) as source:
        assert "debrief/debrief.exe" in source.namelist()
        assert "debrief/debrief-exercise-worker.exe" in source.namelist()
    assert report["platform"] == "windows"
    assert report["arch"] == "x64"
    assert report["restorable"] is True
    assert report["build"] == "123"
    assert report["source_commit"] == "a" * 40
    assert archive.with_name(f"{archive.name}.sha256").is_file()
    assert json.loads(Path(report["report"]).read_text())["sha256"] == report["sha256"]


def test_qa_archive_accepts_identical_macos_style_provenance_mirrors(
    tmp_path: Path,
) -> None:
    bundle = _fake_bundle(tmp_path / "dist")
    mirror = bundle / "Contents" / "Resources" / "debrief-build-provenance.json"
    mirror.parent.mkdir(parents=True)
    mirror.write_bytes((bundle / "debrief-build-provenance.json").read_bytes())

    report = package_cross_platform_qa._build_provenance(bundle)

    assert report["build"] == "123"
    assert report["source_commit"] == "a" * 40


def test_qa_archive_rejects_conflicting_provenance_mirrors(tmp_path: Path) -> None:
    bundle = _fake_bundle(tmp_path / "dist")
    mirror = bundle / "Contents" / "Resources" / "debrief-build-provenance.json"
    mirror.parent.mkdir(parents=True)
    conflicting = json.loads(
        (bundle / "debrief-build-provenance.json").read_text(encoding="utf-8")
    )
    conflicting["build"] = "999"
    mirror.write_text(json.dumps(conflicting), encoding="utf-8")

    with pytest.raises(RuntimeError, match="conflicting build provenance"):
        package_cross_platform_qa._build_provenance(bundle)


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink contract")
def test_linux_qa_archive_preserves_executables_and_symlinks(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    bundle = _fake_bundle(dist)
    target = bundle / "runtime.so.1"
    target.write_bytes(b"runtime")
    (bundle / "runtime.so").symlink_to(target.name)

    report = package_cross_platform_qa.package_qa_archive(
        dist,
        tmp_path / "out",
        system="Linux",
        machine="x86_64",
        verify_startup=False,
    )

    assert report["platform"] == "linux"
    assert report["arch"] == "x64"
    assert report["source_symlinks"] == 1
    assert str(report["archive"]).endswith(".tar.gz")


@pytest.mark.skipif(platform.system() != "Darwin", reason="requires macOS ditto")
def test_macos_qa_archive_preserves_app_executables_and_symlinks(tmp_path: Path) -> None:
    app = tmp_path / "dist" / "debrief.app"
    executables = app / "Contents" / "MacOS"
    executables.mkdir(parents=True)
    for name in ("debrief", "debrief-exercise-worker"):
        executable = executables / name
        executable.write_bytes(b"qa executable")
        executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    resources = app / "Contents" / "Resources"
    resources.mkdir()
    (resources / "runtime.bin").write_bytes(b"runtime")
    (resources / "runtime-current").symlink_to("runtime.bin")
    (resources / "debrief-build-provenance.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "product": "debrief",
                "version": "0.1.0",
                "build": "123",
                "source_commit": "a" * 40,
                "repository_commit": "b" * 40,
                "delivery_kind": "test",
                "public_source_snapshot": False,
            }
        ),
        encoding="utf-8",
    )

    report = package_cross_platform_qa.package_qa_archive(
        app.parent,
        tmp_path / "out",
        system="Darwin",
        machine="arm64",
        verify_startup=False,
    )

    assert report["platform"] == "macos"
    assert report["arch"] == "arm64"
    assert report["source_symlinks"] == 1
    assert str(report["archive"]).endswith(".zip")


@pytest.mark.skipif(os.name == "nt", reason="uses a POSIX executable fixture")
def test_restored_qa_archive_runs_with_isolated_state(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    bundle = _fake_bundle(dist)
    main = bundle / "debrief"
    main.write_text(
        "#!/bin/sh\n"
        "test -n \"$DEBRIEF_DATA_DIR\"\n"
        "test \"$DEBRIEF_USE_KEYCHAIN\" = 0\n"
        "test \"$QT_QPA_PLATFORM\" = offscreen\n",
        encoding="utf-8",
    )
    main.chmod(main.stat().st_mode | stat.S_IXUSR)

    report = package_cross_platform_qa.package_qa_archive(
        dist,
        tmp_path / "out",
        system="Linux",
        machine="x86_64",
    )

    assert report["restored_startup_verified"] is True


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
    product_smoke = (ROOT / "src" / "debrief" / "ui" / "product_flow_smoke.py").read_text(
        encoding="utf-8"
    )
    assert "qInstallMessageHandler" in product_smoke
    assert 'missing font family "Monospace"' in product_smoke
    assert "product flow resolved a missing Monospace font alias" in product_smoke
    assert '"--exercise-sandbox-contract-smoke"' in source
    assert '"QT_QPA_PLATFORM": "offscreen"' in source
    assert 'env.pop("DEBRIEF_USE_KEYCHAIN", None)' in source
    assert '"DEBRIEF_KEYCHAIN_SERVICE": QA_CREDENTIAL_SERVICE' in source
    assert '"DEBRIEF_KEYCHAIN_ACCOUNT": QA_CREDENTIAL_ACCOUNT' in source
    assert '"DEBRIEF_SMOKE_EXIT_MS": "1200"' in source
    assert "STARTUP_TIMEOUT_SECONDS = 60" in source
    assert "except subprocess.TimeoutExpired as error" in source
    assert "native credential-store startup did not exit within" in source
    assert '"DEBRIEF_FONT_REPORT"' in source
    assert 'parser.add_argument("--dist-dir"' in source
    assert "native credential-store startup failed" in source
    assert "frozen app did not load the bundled CJK UI font" in source
    assert "frozen app replaced the selected UI font after startup" in source
    assert "frozen app did not resolve a window UI font" in source
    assert '"run_live_model_flow_smoke.py"' in source
    assert "cross-platform live model flow failed" in source
    assert '"debrief-build-provenance.json"' in source
    assert '"PUBLIC_SOURCE_MANIFEST.json"' in source
    assert '"DEBRIEF_BUILD_NUMBER"' in source
    assert '"DEBRIEF_SOURCE_COMMIT"' in source


def test_cross_platform_archive_allows_for_cold_frozen_startup() -> None:
    source = (ROOT / "scripts" / "package_cross_platform_qa.py").read_text(
        encoding="utf-8"
    )

    assert "timeout=60" in source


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
        '"restart_resume_entry_verified"',
        '"same_process_restart_verified"',
        '"model_key_recovery_verified"',
        '"first_course_generation_recovery_verified"',
        '"separate_process_restart_verified"',
        '"next_quest_entered"',
        '"10-process-restarted-next-lesson.png"',
    ):
        assert required in source
    assert "if use_native_credential_store" in source
    assert "str(Path.home())" in source


def test_mac_package_gates_the_mounted_app_with_a_real_project() -> None:
    source = (ROOT / "scripts" / "package-mac-qa.sh").read_text(encoding="utf-8")

    assert "scripts/run_live_model_flow_smoke.py" in source
    assert '--project "$PWD"' in source
    assert '--audit-dir "$LIVE_MODEL_AUDIT_DIR"' in source
    assert "--native-credential-store" in source
    assert '"$LIVE_MODEL_AUDIT_DIR/backend-journey.json"' in source
    assert "mounted DMG real-project live model flow smoke failed" in source


def test_live_model_audit_is_copied_after_real_project_validation() -> None:
    source = (ROOT / "scripts" / "run_live_model_flow_smoke.py").read_text(
        encoding="utf-8"
    )

    validation = source.index("                    validate_real_project_backend(")
    durable_copy = source.index(
        'shutil.copy2(source, audit_dir / name)',
        validation,
    )
    assert validation < durable_copy


def test_pyinstaller_applies_the_project_icon_to_desktop_executables() -> None:
    spec = (ROOT / "installer" / "debrief.spec").read_text(encoding="utf-8")

    assert 'app_icon = PROJECT_ROOT / "assets" / "app_icon.png"' in spec
    assert 'icon=str(app_icon)' in spec


def test_pyinstaller_embeds_versioned_source_provenance() -> None:
    spec = (ROOT / "installer" / "debrief.spec").read_text(encoding="utf-8")

    assert 'PUBLIC_SOURCE_MANIFEST = PROJECT_ROOT / "PUBLIC_SOURCE_MANIFEST.json"' in spec
    assert '"debrief-build-provenance.json"' in spec
    assert '"source_commit": SOURCE_COMMIT' in spec
    assert '"repository_commit": REPOSITORY_COMMIT' in spec
    assert '"build": BUILD_NUMBER' in spec
    assert 'datas = [(str(build_provenance_file), ".")]' in spec


def test_linux_has_explicit_cjk_and_monospace_font_fallbacks() -> None:
    theme = (ROOT / "src" / "debrief" / "ui" / "theme.py").read_text(encoding="utf-8")
    main = (ROOT / "src" / "debrief" / "__main__.py").read_text(encoding="utf-8")
    ui_source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "src" / "debrief" / "ui").glob("*.py")
    )

    assert '_PLATFORM == "windows"' in theme
    assert '"Noto Sans CJK SC"' in theme
    assert '"DejaVu Sans Mono"' in theme
    assert "FONT_MONO_FAMILIES" in theme
    assert '"Noto Sans CJK SC"' in main
    assert "StyleHint.Monospace" not in ui_source
    assert "QFont(theme.FONT_MONO" not in ui_source
    assert "setFamily(theme.FONT_MONO)" not in ui_source


def test_frozen_app_registers_bundled_cjk_font_from_immutable_resources(monkeypatch) -> None:
    from debrief import __main__ as app_main

    monkeypatch.setattr(app_main.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_main.sys, "_MEIPASS", "/tmp/debrief-frozen", raising=False)

    assert app_main._bundled_font_dirs()[0] == Path(
        "/tmp/debrief-frozen/assets/fonts"
    )
    assert (ROOT / "assets/fonts/NotoSansCJKsc-Regular.otf").is_file()
    assert (ROOT / "assets/fonts/OFL-NotoSansSC.txt").is_file()


def test_platform_ui_font_selection_prefers_native_then_bundled_cjk() -> None:
    from debrief.__main__ import _preferred_ui_font_family

    assert _preferred_ui_font_family(
        "darwin", {"PingFang SC", "Noto Sans CJK SC"}, "Fallback"
    ) == "PingFang SC"
    assert _preferred_ui_font_family(
        "windows", {"Microsoft YaHei UI", "Noto Sans CJK SC"}, "Fallback"
    ) == "Microsoft YaHei UI"
    assert _preferred_ui_font_family(
        "windows", {"Noto Sans CJK SC"}, "Fallback"
    ) == "Noto Sans CJK SC"
    assert _preferred_ui_font_family(
        "linux", {"Noto Sans CJK SC"}, "Fallback"
    ) == "Noto Sans CJK SC"
    assert _preferred_ui_font_family("linux", set(), "Fallback") == "Fallback"


def test_bundled_cjk_font_is_loadable_and_contains_chinese(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QFont, QFontDatabase, QRawFont
    from PySide6.QtWidgets import QApplication

    from debrief import __main__ as app_main

    app = QApplication.instance() or QApplication([])
    families = app_main._register_bundled_fonts(QFontDatabase)
    raw_font = QRawFont.fromFont(QFont("Noto Sans CJK SC", 10))

    assert "Noto Sans CJK SC" in families
    assert raw_font.isValid()
    assert raw_font.supportsCharacter(ord("复"))
    app.processEvents()
