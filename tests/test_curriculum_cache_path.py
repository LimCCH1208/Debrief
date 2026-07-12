from __future__ import annotations

import json


def test_curriculum_cache_honors_debrief_data_dir(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import cache_path

    data_dir = tmp_path / "isolated-debrief"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))

    assert cache_path(7) == data_dir / "curriculum" / "curriculum_7.json"


def test_lesson_prompt_upgrade_keeps_route_but_drops_stale_teaching(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "isolated-debrief"))
    curriculum = Curriculum(
        project_id=9,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口", status="current")],
        details={"lesson-1": LessonDetail(content_md="旧版讲解")},
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(9).read_text(encoding="utf-8"))
    data["detail_prompt_version"] = 1
    cache_path(9).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    loaded = load_curriculum(9)

    assert loaded is not None
    assert [lesson.title for lesson in loaded.skeleton] == ["异步入口"]
    assert loaded.skeleton[0].status == "current"
    assert loaded.details == {}
