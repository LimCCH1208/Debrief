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
