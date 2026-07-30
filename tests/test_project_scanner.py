from __future__ import annotations

from pathlib import Path

import pytest

from debrief.engine import project_scanner


@pytest.mark.parametrize(
    "name",
    [
        "node_modules",
        "ui-tui-node_modules.broken-20260626-110419",
        "node_modules.backup",
        "web-node_modules_old",
        "site-packages.corrupt",
        "python-site-packages-2026-archive",
        "web_dist",
        "dist.backup",
        "frontend-dist-2026",
    ],
)
def test_dependency_directory_variants_are_ignored(name: str) -> None:
    assert project_scanner.is_ignored_project_directory_name(name)


@pytest.mark.parametrize(
    "name",
    [
        "node_module_tools",
        "site_package_builder",
        "modules",
        "src",
        "distribution",
        "distance",
    ],
)
def test_similar_source_directory_names_are_not_ignored(name: str) -> None:
    assert not project_scanner.is_ignored_project_directory_name(name)


def test_first_python_file_stops_after_first_match(monkeypatch, tmp_path) -> None:
    first = tmp_path / "first.py"
    visited: list[int] = []

    def fake_iter(_root: Path, limit: int | None = None):
        assert limit == 1
        visited.append(1)
        yield first
        raise AssertionError("first_python_file should not continue scanning")

    monkeypatch.setattr(project_scanner, "_iter_python_files", fake_iter)

    assert project_scanner.first_python_file(tmp_path) == first
    assert visited == [1]


def test_scanner_prunes_ignored_directories_before_descending(monkeypatch, tmp_path) -> None:
    project = tmp_path / "project"
    source = project / "src" / "main.py"
    visited: list[Path] = []

    def fake_walk(root, *, topdown, onerror, followlinks):
        assert Path(root) == project
        assert topdown is True
        assert callable(onerror)
        assert followlinks is False
        root_dirs = ["node_modules", ".git", ".venv", "vendor", "src"]
        yield str(project), root_dirs, []
        assert root_dirs == ["src"]
        visited.append(project / "src")
        yield str(project / "src"), [], ["main.py"]

    monkeypatch.setattr(project_scanner.os, "walk", fake_walk)
    monkeypatch.setattr(project_scanner, "is_safe_project_file", lambda _root, _path: True)

    assert project_scanner.first_python_file(project) == source
    assert visited == [project / "src"]


def test_scanner_skips_symlinked_code_outside_project(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    inside = project / "main.py"
    inside.write_text("print('inside')\n", encoding="utf-8")
    outside = tmp_path / "private.py"
    outside.write_text("SECRET = 'outside'\n", encoding="utf-8")
    (project / "linked.py").symlink_to(outside)

    assert project_scanner.list_python_files(project) == [inside]
    assert not project_scanner.is_safe_project_file(project, project / "linked.py")


def test_agent_discovery_code_probe_has_a_directory_budget(monkeypatch, tmp_path) -> None:
    project = tmp_path / "oversized-candidate"
    project.mkdir()
    visited: list[int] = []

    def fake_walk(root, *, topdown, onerror, followlinks):
        assert Path(root) == project
        assert topdown is True
        assert callable(onerror)
        assert followlinks is False
        for index in range(20):
            visited.append(index)
            yield str(project / str(index)), [], []

    monkeypatch.setattr(project_scanner.os, "walk", fake_walk)

    assert not project_scanner.has_code_files(project, max_directories=3)
    assert visited == [0, 1, 2]


def test_git_project_evidence_requires_a_safe_supported_file(monkeypatch, tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    source = project / "feature.ts"
    source.write_text("export const value = 1;\n", encoding="utf-8")
    ignored = project / "image.png"
    ignored.write_bytes(b"png")

    monkeypatch.setattr(
        project_scanner,
        "_git_project_files",
        lambda _root: [ignored, source],
    )

    assert project_scanner.has_git_project_evidence(project)


def test_empty_git_project_has_no_replayable_evidence(monkeypatch, tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setattr(project_scanner, "_git_project_files", lambda _root: [])

    assert not project_scanner.has_git_project_evidence(project)


def test_multilanguage_code_files_exclude_vendor_copies(tmp_path) -> None:
    project = tmp_path / "project"
    source = project / "src"
    copied = project / "vendor" / "copied"
    source.mkdir(parents=True)
    copied.mkdir(parents=True)
    app = source / "app.ts"
    app.write_text("export const replay = () => 1;\n", encoding="utf-8")
    (project / "README.md").write_text("# project\n", encoding="utf-8")
    (copied / "vendor.py").write_text("class Vendor: pass\n", encoding="utf-8")

    files = project_scanner.list_code_files(project)

    assert app in files
    assert all("vendor" not in item.parts for item in files)
    assert project_scanner.first_code_file(project) == app


def test_project_fingerprint_survives_folder_move_but_detects_source_change(
    tmp_path,
) -> None:
    project = tmp_path / "project"
    source = project / "src"
    source.mkdir(parents=True)
    app = source / "app.py"
    app.write_text("value = 1\n", encoding="utf-8")
    (project / "README.md").write_text("# demo\n", encoding="utf-8")

    first = project_scanner.fingerprint_project_files(
        project,
        project_scanner.list_code_files(project),
    )
    moved = tmp_path / "renamed-project"
    project.rename(moved)
    second = project_scanner.fingerprint_project_files(
        moved,
        project_scanner.list_code_files(moved),
    )

    assert first == second
    (moved / "src" / "app.py").write_text("value = 2\n", encoding="utf-8")
    changed = project_scanner.fingerprint_project_files(
        moved,
        project_scanner.list_code_files(moved),
    )
    assert changed is not None
    assert changed["sha256"] != first["sha256"]


def test_first_code_file_prefers_declared_python_console_entry(tmp_path) -> None:
    project = tmp_path / "project"
    entry = project / "src" / "opencocoon" / "cli.py"
    extension = project / "Resources" / "background.js"
    entry.parent.mkdir(parents=True)
    extension.parent.mkdir()
    entry.write_text("def main():\n    return 0\n", encoding="utf-8")
    extension.write_text('"use strict";\n', encoding="utf-8")
    (project / "pyproject.toml").write_text(
        """
[project]
name = "opencocoon"
version = "0.1.0"

[project.scripts]
opencocoon = "opencocoon.cli:main"
""".strip(),
        encoding="utf-8",
    )

    assert project_scanner.first_entry_file(project) == entry
    assert project_scanner.first_code_file(project) == entry


def test_first_entry_file_does_not_mislabel_arbitrary_source_as_entry(tmp_path) -> None:
    project = tmp_path / "project"
    source = project / "src" / "worker.py"
    source.parent.mkdir(parents=True)
    source.write_text("async def consume():\n    return 1\n", encoding="utf-8")

    assert project_scanner.first_entry_file(project) is None
    assert project_scanner.first_code_file(project) == source


def test_first_code_file_ignores_invalid_declared_module(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    fallback = project / "app.py"
    fallback.write_text("value = 1\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        """
[project]
name = "invalid-entry"
version = "0.1.0"

[project.scripts]
invalid = "../outside:main"
""".strip(),
        encoding="utf-8",
    )

    assert project_scanner.first_code_file(project) == fallback


def test_first_code_file_falls_back_for_non_table_project_metadata(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    fallback = project / "main.py"
    fallback.write_text("value = 1\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        'project = "not-a-table"\n',
        encoding="utf-8",
    )

    assert project_scanner.first_code_file(project) == fallback


def test_git_projects_follow_repository_ignore_rules(monkeypatch, tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / ".git").mkdir()
    tracked = project / ".codex-temp" / "core" / "route.ts"
    tracked.parent.mkdir(parents=True)
    tracked.write_text("export const route = () => 1;\n", encoding="utf-8")
    ignored = project / "old-work" / "copy.ts"
    ignored.parent.mkdir()
    ignored.write_text("export const copy = () => 1;\n", encoding="utf-8")

    class _Result:
        returncode = 0
        stdout = b".codex-temp/core/route.ts\0"

    monkeypatch.setattr(project_scanner.shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(project_scanner.subprocess, "run", lambda *_args, **_kwargs: _Result())

    assert project_scanner.list_code_files(project) == [tracked]


def test_git_project_scan_disables_fsmonitor_and_injected_git_config(
    monkeypatch, tmp_path
) -> None:
    project = tmp_path / "repo"
    project.mkdir()
    (project / ".git").mkdir()
    source = project / "app.py"
    source.write_text("print('ok')\n", encoding="utf-8")
    captured: dict = {}

    class _Result:
        returncode = 0
        stdout = b"app.py\0"

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["env"] = kwargs["env"]
        return _Result()

    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.fsmonitor")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "/tmp/untrusted-monitor")
    monkeypatch.setenv("GIT_DIR", "/tmp/other-repository")
    monkeypatch.setattr(project_scanner.shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(project_scanner.subprocess, "run", fake_run)

    assert project_scanner.list_code_files(project) == [source]
    assert captured["args"][:7] == [
        "/usr/bin/git",
        "-c",
        "core.fsmonitor=false",
        "-c",
        f"core.hooksPath={project_scanner.os.devnull}",
        "-c",
        "core.untrackedCache=false",
    ]
    assert captured["env"]["GIT_CONFIG_NOSYSTEM"] == "1"
    assert captured["env"]["GIT_CONFIG_GLOBAL"] == project_scanner.os.devnull
    assert captured["env"]["GIT_OPTIONAL_LOCKS"] == "0"
    assert "GIT_CONFIG_COUNT" not in captured["env"]
    assert "GIT_CONFIG_KEY_0" not in captured["env"]
    assert "GIT_CONFIG_VALUE_0" not in captured["env"]
    assert "GIT_DIR" not in captured["env"]


@pytest.mark.skipif(
    project_scanner.os.name == "nt" or project_scanner.shutil.which("git") is None,
    reason="POSIX Git fsmonitor integration fixture",
)
def test_git_project_scan_does_not_execute_repository_fsmonitor(tmp_path) -> None:
    project = tmp_path / "repo"
    project.mkdir()
    source = project / "app.py"
    source.write_text("print('ok')\n", encoding="utf-8")
    marker = project / "fsmonitor-ran"
    monitor = project / "fsmonitor.sh"
    monitor.write_text(
        "#!/bin/sh\n"
        f"printf touched > '{marker}'\n"
        "printf 'unsupported\\n'\n",
        encoding="utf-8",
    )
    monitor.chmod(0o700)
    git = project_scanner.shutil.which("git")
    assert git is not None
    project_scanner.subprocess.run(
        [git, "init", "-q", str(project)],
        check=True,
        capture_output=True,
    )
    project_scanner.subprocess.run(
        [git, "-C", str(project), "config", "core.fsmonitor", str(monitor)],
        check=True,
        capture_output=True,
    )

    files = project_scanner.list_code_files(project)
    assert source in files
    assert monitor in files
    assert not marker.exists()


def test_git_lookup_uses_absolute_fallback_without_shell_path(monkeypatch, tmp_path) -> None:
    fallback = tmp_path / "git"
    fallback.write_text("", encoding="utf-8")
    monkeypatch.setattr(project_scanner.shutil, "which", lambda _name: None)
    monkeypatch.setattr(project_scanner, "_FALLBACK_GIT_PATHS", (fallback,))

    assert project_scanner._find_git_executable() == str(fallback)
