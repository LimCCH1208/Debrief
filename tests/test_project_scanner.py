from __future__ import annotations

from pathlib import Path

from debrief.engine import project_scanner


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

    assert project_scanner.first_code_file(project) == entry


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


def test_git_lookup_uses_absolute_fallback_without_shell_path(monkeypatch, tmp_path) -> None:
    fallback = tmp_path / "git"
    fallback.write_text("", encoding="utf-8")
    monkeypatch.setattr(project_scanner.shutil, "which", lambda _name: None)
    monkeypatch.setattr(project_scanner, "_FALLBACK_GIT_PATHS", (fallback,))

    assert project_scanner._find_git_executable() == str(fallback)
