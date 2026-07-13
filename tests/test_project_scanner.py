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
