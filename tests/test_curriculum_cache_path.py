from __future__ import annotations

import json


def test_curriculum_cache_honors_debrief_data_dir(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import cache_path

    data_dir = tmp_path / "isolated-debrief"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))

    assert cache_path(7) == data_dir / "curriculum" / "curriculum_7.json"


def test_curriculum_cache_preserves_local_outline_source(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec, load_curriculum, save_curriculum

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=8,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        outline_source="local",
        skeleton=[LessonSpec(id="local_01", title="本地路线", status="current")],
    )

    save_curriculum(curriculum)
    loaded = load_curriculum(8)

    assert loaded is not None
    assert loaded.outline_source == "local"


def test_curriculum_cache_restores_bounded_runtime_evidence(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=18,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出顺序")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            code="print('real')",
            user_answer="guess",
            runtime_status="passed",
            runtime_stdout="real",
            runtime_exit_code=0,
            runtime_elapsed_ms=12,
        )])},
    )

    save_curriculum(curriculum)
    loaded = load_curriculum(18)

    assert loaded is not None
    restored = loaded.details["lesson-1"].exercises[0]
    assert restored.runtime_status == "passed"
    assert restored.runtime_stdout == "real"
    assert restored.runtime_elapsed_ms == 12


def test_curriculum_cache_marks_inflight_runtime_as_interrupted(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=19,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出顺序")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            code="print('pending')",
            runtime_status="running",
        )])},
    )

    save_curriculum(curriculum)
    loaded = load_curriculum(19)

    assert loaded is not None
    assert loaded.details["lesson-1"].exercises[0].runtime_status == "interrupted"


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


def test_v7_python_course_migrates_without_losing_progress(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "python-project"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    curriculum = Curriculum(
        project_id=10,
        project_path=str(project),
        generated_at="2026-07-15T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口复盘",
            part=2,
            status="completed",
            user_code_refs=[CodeRef(file="app.py", lines=[1])],
        )],
        details={"lesson-1": LessonDetail(
            content_md="已完成的课程",
            exercises=[Exercise(grade="correct", user_answer="ok")],
        )},
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(10).read_text(encoding="utf-8"))
    data.pop("language")
    data["prompt_version"] = 7
    data["detail_prompt_version"] = 7
    cache_path(10).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    loaded = load_curriculum(10)

    assert loaded is not None
    assert loaded.language == "Python"
    assert loaded.skeleton[0].status == "completed"
    assert loaded.details["lesson-1"].exercises[0].grade == "correct"
    migrated = json.loads(cache_path(10).read_text(encoding="utf-8"))
    assert migrated["prompt_version"] == curriculum.prompt_version
    assert migrated["detail_prompt_version"] == curriculum.detail_prompt_version
    assert migrated["language"] == "Python"


def test_v7_non_python_course_is_regenerated(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "typescript-project"
    project.mkdir()
    (project / "tsconfig.json").write_text("{}", encoding="utf-8")
    curriculum = Curriculum(
        project_id=11,
        project_path=str(project),
        generated_at="2026-07-15T00:00:00",
        language="TypeScript",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口复盘",
            user_code_refs=[CodeRef(file="src/app.ts", lines=[1])],
        )],
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(11).read_text(encoding="utf-8"))
    data.pop("language")
    data["prompt_version"] = 7
    data["detail_prompt_version"] = 7
    cache_path(11).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    assert load_curriculum(11) is None
    assert not cache_path(11).exists()
