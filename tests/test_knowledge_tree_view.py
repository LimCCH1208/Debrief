from __future__ import annotations

from debrief.ui.knowledge_tree_view import (
    _atlas_metrics,
    _level_from_row,
    _source_summary,
    _source_text,
)


def test_knowledge_tree_atlas_metrics_group_rows() -> None:
    rows = [
        {"concept_name": "函数", "mastery_level": 0, "domain": "Python"},
        {"concept_name": "闭包", "mastery_level": 1, "domain": "Python"},
        {"concept_name": "AST", "mastery_level": 2, "domain": "编译"},
        {"concept_name": "参数解析", "mastery_level": 3, "domain": "项目结构"},
    ]

    assert _atlas_metrics(rows) == {
        "total": 4,
        "learning": 2,
        "mastered": 1,
        "domains": 3,
    }


def test_knowledge_tree_source_copy_hides_raw_json() -> None:
    row = {"source_projects": "[1, 2, 3]", "sessions_count": 5}

    assert _source_text(row) == "3 个项目"
    assert _source_summary(row) == "3 个来源项目 · 5 次复盘会话"


def test_knowledge_tree_level_falls_back_to_mastery_text() -> None:
    assert _level_from_row({"mastery": "mastered"}) == 3
    assert _level_from_row({"mastery_level": "2"}) == 2
