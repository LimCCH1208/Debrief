from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
MAX_PUBLIC_SOURCE_BYTES = 32 * 1024 * 1024
MAX_PUBLIC_FILE_BYTES = 20 * 1024 * 1024
SPEC = importlib.util.spec_from_file_location(
    "check_public_source",
    ROOT / "scripts" / "check_public_source.py",
)
assert SPEC and SPEC.loader
check_public_source = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = check_public_source
SPEC.loader.exec_module(check_public_source)
EXPORT_SPEC = importlib.util.spec_from_file_location(
    "export_public_repository",
    ROOT / "scripts" / "export_public_repository.py",
)
assert EXPORT_SPEC and EXPORT_SPEC.loader
export_public_repository = importlib.util.module_from_spec(EXPORT_SPEC)
EXPORT_SPEC.loader.exec_module(export_public_repository)


def test_public_source_configuration_excludes_internal_visual_evidence() -> None:
    config = check_public_source.load_config(ROOT / "public-source.toml")

    assert check_public_source.is_excluded(Path("docs/audits/build/screen.png"), config)
    assert check_public_source.is_excluded(Path("docs/design/old-review.md"), config)
    assert check_public_source.is_excluded(Path("tools/test_reports/ui/frame.png"), config)
    assert not check_public_source.is_excluded(Path("src/debrief/__main__.py"), config)
    assert not check_public_source.is_excluded(Path("docs/product/open_source_release_boundary.md"), config)


def test_retired_character_teacher_tool_does_not_return() -> None:
    assert not (ROOT / "tools" / "extract_teacher_portraits.py").exists()


def test_current_public_source_has_no_technical_violations() -> None:
    report = check_public_source.audit_public_source(ROOT)

    assert report.technical_ready, report.violations
    assert report.publish_ready == (
        report.license_present and not report.source_dirty
    )
    assert report.public_files > 100
    export_manifest = ROOT / "PUBLIC_SOURCE_MANIFEST.json"
    if export_manifest.is_file():
        source_report = json.loads(export_manifest.read_text(encoding="utf-8"))
        assert report.excluded_files == 0
        assert source_report["excluded_files"] > 100
    else:
        assert report.excluded_files > 100
    assert report.public_bytes < MAX_PUBLIC_SOURCE_BYTES
    assert report.largest_file_bytes < MAX_PUBLIC_FILE_BYTES


def test_cross_platform_ci_runs_public_source_gate() -> None:
    workflow = (ROOT / ".github" / "workflows" / "cross-platform-ci.yml").read_text(
        encoding="utf-8"
    )

    assert "public-source" in workflow
    assert "scripts/check_public_source.py --allow-missing-license" in workflow
    assert "build/public-source-report.json" in workflow


def test_public_source_release_requires_a_publish_ready_snapshot() -> None:
    workflow = (
        ROOT / ".github" / "workflows" / "public-source-release.yml"
    ).read_text(encoding="utf-8")

    assert "scripts/check_public_source.py --output" in workflow
    assert "scripts/export_public_repository.py" in workflow
    assert "uv sync --frozen --group dev" in workflow
    assert "timeout-minutes: 25" in workflow
    assert "QT_QPA_PLATFORM: offscreen" in workflow
    assert "bubblewrap" in workflow
    assert "uv run pytest tests -q" in workflow
    assert "--ignore=tests/test_macos_release.py" in workflow
    assert "uv run pyinstaller installer/debrief.spec --noconfirm --clean" in workflow
    assert "uv run python scripts/verify-cross-platform-bundle.py" in workflow
    assert "--allow-missing-license" not in workflow
    assert 'manifest.get("license_present")' in workflow
    assert 'manifest.get("publish_ready")' in workflow
    assert 'manifest.get("source_commit") != os.environ["GITHUB_SHA"]' in workflow
    assert "git bundle verify" in workflow
    assert "debrief-public-source.tar.gz" in workflow
    assert "SHA256SUMS" in workflow


def test_local_public_source_qa_builder_is_restorable_and_fail_closed() -> None:
    source = (ROOT / "scripts" / "build_public_source_qa.py").read_text(
        encoding="utf-8"
    )

    assert '"worktree", "add", "--detach"' in source
    assert '"--allow-missing-license"' in source
    assert 'manifest.get("publish_ready")' in source
    assert '"uv", "sync", "--frozen", "--group", "dev"' in source
    assert '"pytest", "tests", "-q"' in source
    assert '"pyinstaller"' in source
    assert '"installer/debrief.spec"' in source
    assert '"scripts/verify-cross-platform-bundle.py"' in source
    assert '"scripts/package_cross_platform_qa.py"' in source
    assert 'qa_dir = temp / "host-qa"' in source
    assert 'qa_dir = staged / "host-qa"' not in source
    assert '"bundle", "verify"' in source
    assert '"clone", str(bundle), str(clone)' in source
    assert '"fsck", "--full"' in source
    assert '"delivery_kind": "internal-qa"' in source
    assert '"publish_ready": False' in source
    assert '"source_publish_ready": bool(manifest.get("publish_ready"))' in source
    assert '"SHA256SUMS"' in source


def test_public_export_does_not_run_global_git_hooks(monkeypatch) -> None:
    captured = {}

    def fake_run(args, *, cwd, env, check):
        captured.update(args=args, cwd=cwd, env=env, check=check)

    monkeypatch.setattr(export_public_repository.subprocess, "run", fake_run)
    export_public_repository._run_git("status", cwd=ROOT)

    assert captured["args"][:5] == [
        "git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        f"core.hooksPath={export_public_repository.os.devnull}",
    ]
    assert captured["args"][-1] == "status"
    assert captured["env"]["GIT_CONFIG_NOSYSTEM"] == "1"
    assert (
        captured["env"]["GIT_CONFIG_GLOBAL"]
        == export_public_repository.os.devnull
    )
    assert captured["check"] is True


def test_public_export_materializes_the_resolved_source_build_floor(
    monkeypatch,
    tmp_path,
) -> None:
    source = tmp_path / "source"
    output = tmp_path / "output"
    (source / "installer").mkdir(parents=True)
    (output / "installer").mkdir(parents=True)
    (source / "installer" / "macos-build-number.txt").write_text(
        "922\n",
        encoding="ascii",
    )
    (output / "installer" / "macos-build-number.txt").write_text(
        "922\n",
        encoding="ascii",
    )
    monkeypatch.setattr(
        export_public_repository,
        "_git_output",
        lambda *_args, **_kwargs: "954",
    )

    build = export_public_repository._materialize_public_build_floor(source, output)

    assert build == {
        "source_build_floor": 922,
        "source_commit_count": 954,
        "public_build_floor": 954,
    }
    assert (
        output / "installer" / "macos-build-number.txt"
    ).read_text(encoding="ascii") == "954\n"
