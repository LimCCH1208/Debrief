from __future__ import annotations

from debrief.engine.curriculum_planner import _gather_entry_code, _read_code_snippet
from debrief.engine.project_namer import _gather_context


def test_curriculum_never_reads_symlink_or_parent_traversal(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "private.py"
    outside.write_text("SECRET = 'outside'\n", encoding="utf-8")
    (project / "app.py").symlink_to(outside)

    assert _gather_entry_code(project) == "(没找到典型入口文件)"
    assert _read_code_snippet(str(project), "../private.py", [1]) == ""
    assert _read_code_snippet(str(project), "app.py", [1]) == ""


def test_project_index_never_reads_symlinked_metadata(tmp_path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "README.md"
    outside.write_text("private project notes", encoding="utf-8")
    (project / "README.md").symlink_to(outside)

    context = _gather_context(project)

    assert "private project notes" not in context
