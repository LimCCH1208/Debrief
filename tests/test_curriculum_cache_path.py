from __future__ import annotations

import json
import os
from pathlib import Path


def test_save_curriculum_reports_failure_when_both_cache_writes_fail(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=900,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="entry", title="程序入口")],
    )

    def fail_write(_path, _payload) -> None:
        raise OSError("injected disk failure")

    monkeypatch.setattr(curriculum_planner, "_atomic_write_text", fail_write)

    assert curriculum_planner.save_curriculum(curriculum) is False


def test_save_curriculum_succeeds_when_backup_remains_recoverable(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        load_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=901,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="entry", title="程序入口")],
    )
    real_write = curriculum_planner._atomic_write_text

    def fail_primary(path, payload) -> None:
        if Path(path) == cache_path(curriculum.project_id):
            raise OSError("injected primary failure")
        real_write(path, payload)

    monkeypatch.setattr(curriculum_planner, "_atomic_write_text", fail_primary)

    assert curriculum_planner.save_curriculum(curriculum) is True
    assert cache_backup_path(curriculum.project_id).is_file()
    restored = load_curriculum(curriculum.project_id)
    assert restored is not None
    assert restored.skeleton[0].title == "程序入口"


def test_curriculum_cache_honors_debrief_data_dir(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        cache_backup_path,
        cache_discard_path,
        cache_path,
        cache_source_change_path,
    )

    data_dir = tmp_path / "isolated-debrief"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))

    assert cache_path(7) == data_dir / "curriculum" / "curriculum_7.json"
    assert cache_backup_path(7) == data_dir / "curriculum" / "curriculum_7.json.bak"
    assert cache_discard_path(7) == data_dir / "curriculum" / "curriculum_7.json.discarded"
    assert (
        cache_source_change_path(7)
        == data_dir / "curriculum" / "curriculum_7.json.source-changed"
    )


def test_curriculum_cache_follows_verified_project_folder_move(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        load_curriculum,
        relocate_curriculum_project_path,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    previous = tmp_path / "project"
    previous.mkdir()
    curriculum = Curriculum(
        project_id=903,
        project_path=str(previous),
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="entry", title="程序入口")],
    )
    assert save_curriculum(curriculum)
    current = tmp_path / "renamed-project"
    previous.rename(current)

    assert relocate_curriculum_project_path(903, previous, current)
    restored = load_curriculum(903, expected_project_path=current)

    assert restored is not None
    assert restored.project_path == str(current.resolve())
    for source in (cache_path(903), cache_backup_path(903)):
        payload = json.loads(source.read_text(encoding="utf-8"))
        assert payload["project_path"] == str(current.resolve())


def test_curriculum_source_change_invalidates_route_without_erasing_history(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        consume_curriculum_source_change,
        curriculum_source_change_pending,
        load_curriculum,
        peek_curriculum_skeleton,
        save_curriculum,
    )

    data_dir = tmp_path / "data"
    project = tmp_path / "project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    curriculum = Curriculum(
        project_id=502,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="entry",
                title="程序从哪里开始运行",
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    )
    save_curriculum(curriculum)
    payload = json.loads(cache_path(502).read_text(encoding="utf-8"))
    assert payload["source_revision"]["main.py"]["sha256"]
    assert load_curriculum(502, expected_project_path=project) is not None

    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    assert peek_curriculum_skeleton(502, expected_project_path=project) == []
    assert cache_path(502).exists()
    assert load_curriculum(502, expected_project_path=project) is None
    assert not cache_path(502).exists()
    assert not cache_backup_path(502).exists()
    assert curriculum_source_change_pending(502)
    archived = sorted((data_dir / "curriculum" / "outdated").iterdir())
    assert len(archived) == 2
    notice = consume_curriculum_source_change(502)
    assert notice is not None
    assert notice["changed_files"] == ["main.py"]
    assert not curriculum_source_change_pending(502)


def test_curriculum_route_inspection_reports_changed_bound_source(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        inspect_curriculum_route,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("print('before')\n", encoding="utf-8")
    save_curriculum(Curriculum(
        project_id=504,
        project_path=str(project),
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="项目入口",
                status="current",
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    ))

    source.write_text("print('after')\n", encoding="utf-8")

    lessons, source_changes = inspect_curriculum_route(
        504,
        expected_project_path=project,
    )

    assert lessons == []
    assert source_changes == ["main.py"]


def test_cached_lesson_checkpoint_only_reports_answers_that_exist(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        inspect_cached_lesson_checkpoint,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    curriculum = Curriculum(
        project_id=505,
        project_path=str(project),
        generated_at="2026-07-27T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="项目入口")],
        details={
            "lesson-1": LessonDetail(exercises=[
                Exercise(user_answer=""),
                Exercise(user_answer="42"),
            ])
        },
    )
    assert save_curriculum(curriculum)

    assert inspect_cached_lesson_checkpoint(
        505,
        "missing",
        expected_project_path=project,
    ) == (False, False)
    assert inspect_cached_lesson_checkpoint(
        505,
        "lesson-1",
        checkpoint_index=1,
        expected_project_path=project,
    ) == (True, False)
    assert inspect_cached_lesson_checkpoint(
        505,
        "lesson-1",
        checkpoint_index=2,
        expected_project_path=project,
    ) == (True, True)


def test_curriculum_source_revision_ignores_touch_and_unreferenced_edits(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "project"
    project.mkdir()
    source = project / "worker.py"
    source.write_text("def work():\n    return 1\n", encoding="utf-8")
    notes = project / "notes.txt"
    notes.write_text("first\n", encoding="utf-8")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    save_curriculum(Curriculum(
        project_id=503,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="work",
                title="理解函数调用",
                user_code_refs=[CodeRef(file="worker.py", lines=[1])],
            )
        ],
    ))

    stat = source.stat()
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    notes.write_text("second\n", encoding="utf-8")

    assert load_curriculum(503, expected_project_path=project) is not None


def test_intentional_curriculum_discard_does_not_restore_the_backup(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_discard_path,
        cache_path,
        discard_curriculum_cache,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=501,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="old", title="旧课程")],
    )
    save_curriculum(curriculum)

    discard_curriculum_cache(curriculum.project_id)

    assert not cache_path(curriculum.project_id).exists()
    assert not cache_backup_path(curriculum.project_id).exists()
    assert cache_discard_path(curriculum.project_id).exists()
    assert load_curriculum(
        curriculum.project_id,
        expected_project_path=curriculum.project_path,
    ) is None

    curriculum.skeleton = [LessonSpec(id="new", title="新课程")]
    save_curriculum(curriculum)
    restored = load_curriculum(
        curriculum.project_id,
        expected_project_path=curriculum.project_path,
    )
    assert restored is not None
    assert [lesson.id for lesson in restored.skeleton] == ["new"]
    assert not cache_discard_path(curriculum.project_id).exists()


def test_curriculum_preview_ignores_reused_project_id_without_mutating_cache(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        peek_curriculum_skeleton,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    old_project = tmp_path / "old-project"
    current_project = tmp_path / "current-project"
    save_curriculum(Curriculum(
        project_id=73,
        project_path=str(old_project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="old", title="旧项目课程", status="current")],
    ))
    primary_before = cache_path(73).read_bytes()
    backup_before = cache_backup_path(73).read_bytes()

    route = peek_curriculum_skeleton(
        73,
        expected_project_path=current_project,
    )

    assert route == []
    assert cache_path(73).read_bytes() == primary_before
    assert cache_backup_path(73).read_bytes() == backup_before


def test_curriculum_load_archives_reused_project_id_before_regeneration(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    old_project = tmp_path / "old-project"
    current_project = tmp_path / "current-project"
    save_curriculum(Curriculum(
        project_id=74,
        project_path=str(old_project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="old", title="旧项目课程", status="current")],
    ))
    expected_payload = cache_path(74).read_bytes()

    loaded = load_curriculum(
        74,
        expected_project_path=current_project,
    )

    assert loaded is None
    assert not cache_path(74).exists()
    assert not cache_backup_path(74).exists()
    archived = sorted((data_dir / "curriculum" / "orphaned").iterdir())
    assert len(archived) == 2
    assert all(path.read_bytes() == expected_payload for path in archived)

    save_curriculum(Curriculum(
        project_id=74,
        project_path=str(current_project),
        generated_at="2026-07-22T01:00:00",
        skeleton=[LessonSpec(id="new", title="当前项目课程", status="current")],
    ))
    restored = load_curriculum(
        74,
        expected_project_path=current_project,
    )
    assert restored is not None
    assert restored.project_path == str(current_project)
    assert [lesson.id for lesson in restored.skeleton] == ["new"]


def test_curriculum_load_recovers_matching_cache_after_database_project_id_rebind(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    data_dir = tmp_path / "data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    current_project = tmp_path / "current-project"
    save_curriculum(
        Curriculum(
            project_id=2,
            project_path=str(tmp_path / "other-project"),
            generated_at="2026-07-22T00:00:00",
            skeleton=[LessonSpec(id="other", title="其他项目课程")],
        )
    )
    save_curriculum(
        Curriculum(
            project_id=3,
            project_path=str(current_project),
            generated_at="2026-07-22T01:00:00",
            skeleton=[
                LessonSpec(
                    id="entry",
                    title="应恢复的课程",
                    status="completed",
                )
            ],
        )
    )

    restored = load_curriculum(
        2,
        expected_project_path=current_project,
    )

    assert restored is not None
    assert restored.project_id == 2
    assert restored.project_path == str(current_project)
    assert [(lesson.id, lesson.status) for lesson in restored.skeleton] == [
        ("entry", "completed")
    ]
    rebound_payload = json.loads(cache_path(2).read_text(encoding="utf-8"))
    assert rebound_payload["project_id"] == 2
    assert rebound_payload["project_path"] == str(current_project)


def test_curriculum_rebind_migrates_pending_route_replacement_marker(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        begin_curriculum_route_replacement,
        cache_source_change_path,
        load_curriculum,
        read_curriculum_source_change,
        save_curriculum,
        stage_curriculum_route_replacement,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    old = Curriculum(
        project_id=3,
        project_path=str(project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="old", title="旧课程")],
    )
    assert save_curriculum(old)
    assert begin_curriculum_route_replacement(old)
    replacement = Curriculum(
        project_id=3,
        project_path=str(project),
        generated_at="2026-07-22T01:00:00",
        skeleton=[LessonSpec(id="new", title="替代课程")],
    )
    assert stage_curriculum_route_replacement(replacement)
    assert save_curriculum(replacement)
    old_notice = read_curriculum_source_change(3)
    assert old_notice is not None
    old_replacement_path = old_notice["replacement_route"]["project_path"]

    restored = load_curriculum(2, expected_project_path=project)

    assert restored is not None
    assert restored.project_id == 2
    notice = read_curriculum_source_change(2)
    assert notice is not None
    assert notice["project_id"] == 2
    assert notice["replacement_route"]["project_id"] == 2
    assert notice["replacement_route"]["project_path"] == old_replacement_path
    assert not cache_source_change_path(3).exists()


def test_curriculum_load_prefers_matching_backup_over_newer_mismatched_primary(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    current_project = tmp_path / "current-project"
    save_curriculum(Curriculum(
        project_id=76,
        project_path=str(current_project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="current", title="当前课程", status="current")],
    ))
    matching_backup = cache_backup_path(76).read_bytes()
    save_curriculum(Curriculum(
        project_id=77,
        project_path=str(tmp_path / "unrelated-project"),
        generated_at="2026-07-22T01:00:00",
        skeleton=[LessonSpec(id="unrelated", title="错误课程", status="current")],
    ))
    cache_path(76).write_bytes(cache_path(77).read_bytes())

    loaded = load_curriculum(
        76,
        expected_project_path=current_project,
    )

    assert loaded is not None
    assert [lesson.id for lesson in loaded.skeleton] == ["current"]
    assert cache_path(76).read_bytes() == matching_backup
    assert cache_backup_path(76).read_bytes() == matching_backup
    orphaned = tmp_path / "data" / "curriculum" / "orphaned"
    assert not orphaned.exists()


def test_curriculum_path_identity_normalizes_windows_drive_paths(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    save_curriculum(Curriculum(
        project_id=75,
        project_path=r"C:\Users\Learner\Project",
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="one", title="Windows 项目", status="current")],
    ))

    loaded = load_curriculum(
        75,
        expected_project_path="c:/users/learner/project",
    )

    assert loaded is not None
    assert [lesson.id for lesson in loaded.skeleton] == ["one"]


def test_curriculum_cache_recovers_latest_progress_when_primary_replace_fails(
    monkeypatch, tmp_path
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=71,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="项目入口", status="current")],
    )
    save_curriculum(curriculum)
    primary = cache_path(71)
    real_replace = os.replace

    curriculum.skeleton[0].status = "completed"

    def fail_primary_replace(source, destination) -> None:
        if Path(destination) == primary:
            raise OSError("injected interrupted primary replace")
        real_replace(source, destination)

    monkeypatch.setattr(curriculum_planner.os, "replace", fail_primary_replace)
    save_curriculum(curriculum)
    primary_data = json.loads(primary.read_text(encoding="utf-8"))
    assert primary_data["skeleton"][0]["status"] == "current"

    monkeypatch.setattr(curriculum_planner.os, "replace", real_replace)
    loaded = load_curriculum(71)

    assert loaded is not None
    assert loaded.skeleton[0].status == "completed"
    repaired_data = json.loads(primary.read_text(encoding="utf-8"))
    assert repaired_data["skeleton"][0]["status"] == "completed"
    assert list(primary.parent.glob(".*.tmp")) == []


def test_curriculum_cache_peek_and_load_fall_back_from_corrupt_primary(
    monkeypatch, tmp_path
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_path,
        load_curriculum,
        peek_curriculum_skeleton,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=72,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="调用顺序", status="completed")],
    )
    save_curriculum(curriculum)
    primary = cache_path(72)
    primary.write_text("{truncated", encoding="utf-8")

    route = peek_curriculum_skeleton(72)
    loaded = load_curriculum(72)

    assert [(item.title, item.status) for item in route] == [("调用顺序", "completed")]
    assert loaded is not None
    assert loaded.skeleton[0].status == "completed"
    repaired_data = json.loads(primary.read_text(encoding="utf-8"))
    assert repaired_data["skeleton"][0]["status"] == "completed"


def test_curriculum_cache_preserves_local_outline_source(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=8,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        outline_source="local",
        skeleton=[LessonSpec(id="local_01", title="本地路线", status="current")],
    )

    save_curriculum(curriculum)
    cache_backup_path(8).unlink()
    loaded = load_curriculum(8)

    assert loaded is not None
    assert loaded.outline_source == "local"
    assert cache_backup_path(8).is_file()


def test_curriculum_route_can_be_peeked_without_repairing_cache(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_path,
        peek_curriculum_skeleton,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=11,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-21T00:00:00",
        skeleton=[
            LessonSpec(id="one", title="项目入口", status="current"),
            LessonSpec(id="two", title="调用顺序"),
        ],
    )
    save_curriculum(curriculum)
    before = cache_path(11).read_bytes()

    route = peek_curriculum_skeleton(11)

    assert [(item.id, item.title) for item in route] == [
        ("one", "项目入口"),
        ("two", "调用顺序"),
    ]
    assert cache_path(11).read_bytes() == before


def test_curriculum_cache_preserves_failed_prefetch_suppression(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec, load_curriculum, save_curriculum

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=10,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
        prefetch_suppressed=["lesson-2", "missing-lesson"],
    )

    save_curriculum(curriculum)
    loaded = load_curriculum(10)

    assert loaded is not None
    assert loaded.prefetch_suppressed == ["lesson-2"]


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
            concept_refs=["output_order"],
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
    assert restored.concept_refs == ["output_order"]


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


def test_curriculum_cache_repairs_toml_runtime_without_losing_learning(
    monkeypatch,
    tmp_path,
) -> None:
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
        project_id=20,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="读取命令入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            type="predict_output",
            intro="安装后运行 greet 会做什么？",
            code='[project.gui-scripts]\ngreet = "hello.cli:say_hello"',
            expected_output="导入 hello.cli 并调用 say_hello",
            hint="看冒号两边",
            explanation="先读取模块名，再定位函数，所以会调用 say_hello。",
            user_answer="导入 hello.cli 并调用 say_hello",
            grade="correct",
            feedback="判断正确。",
            language="Python",
            runtime_status="failed",
            runtime_error="NameError: name 'project' is not defined",
            runtime_exit_code=1,
            runtime_elapsed_ms=25,
            runtime_started_at="2026-07-29T12:00:00",
        )])},
    )

    save_curriculum(curriculum)
    loaded = load_curriculum(20)

    assert loaded is not None
    restored = loaded.details["lesson-1"].exercises[0]
    assert restored.language == "TOML"
    assert restored.user_answer == "导入 hello.cli 并调用 say_hello"
    assert restored.grade == "correct"
    assert restored.feedback == "判断正确。"
    assert restored.runtime_status == ""
    assert restored.runtime_error == ""
    assert restored.runtime_exit_code is None
    assert restored.runtime_elapsed_ms == 0
    assert restored.runtime_started_at == ""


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
    assert loaded.details == {}
    recovered = loaded.recovery_activity["lesson-1"][0]["exercise"]
    assert recovered["grade"] == "correct"
    assert recovered["checkpoint_role"] == "understanding"
    migrated = json.loads(cache_path(10).read_text(encoding="utf-8"))
    assert migrated["prompt_version"] == curriculum.prompt_version
    assert migrated["detail_prompt_version"] == curriculum.detail_prompt_version
    assert migrated["language"] == "Python"
    assert migrated["recovery_activity"]["lesson-1"][0]["exercise"]["grade"] == (
        "correct"
    )


def test_oversized_v7_python_course_is_rebuilt_and_preserves_progress(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        inspect_curriculum_route_status,
        load_curriculum,
        read_curriculum_source_change,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "python-project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\nname='legacy-course'\n",
        encoding="utf-8",
    )
    lessons = [
        LessonSpec(
            id=f"lesson-{index:02d}",
            title=f"旧版逐项课程 {index:02d}",
            part=1 + (index - 1) // 5,
            status="completed" if index == 1 else "pending",
            user_code_refs=[CodeRef(file="app.py", lines=[index])],
        )
        for index in range(1, 18)
    ]
    curriculum = Curriculum(
        project_id=12,
        project_path=str(project),
        generated_at="2026-07-12T00:00:00",
        skeleton=lessons,
        details={
            "lesson-01": LessonDetail(
                content_md="旧版已完成课程",
                exercises=[Exercise(grade="correct", user_answer="入口")],
            )
        },
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(12).read_text(encoding="utf-8"))
    data.pop("language")
    data["prompt_version"] = 7
    data["detail_prompt_version"] = 7
    cache_path(12).write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    lessons_preview, source_changes, refresh_reason, cached_count = (
        inspect_curriculum_route_status(12)
    )

    assert lessons_preview == []
    assert source_changes == []
    assert refresh_reason == "prompt_upgrade"
    assert cached_count == 17
    assert load_curriculum(12) is None
    assert not cache_path(12).exists()
    notice = read_curriculum_source_change(12)
    assert notice is not None
    assert notice["refresh_reason"] == "prompt_upgrade"
    assert len(notice["route_lessons"]) == 17
    recovered = notice["recovery_activity"]["lesson-01"][0]["exercise"]
    assert recovered["user_answer"] == "入口"
    assert recovered["grade"] == "correct"


def test_v8_detail_upgrade_preserves_answers_and_assigns_checkpoint_roles(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=23,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口顺序", status="current")],
        details={"lesson-1": LessonDetail(exercises=[
            Exercise(user_answer="入口", grade="correct"),
            Exercise(user_answer="新场景", grade=""),
        ])},
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(23).read_text(encoding="utf-8"))
    data["detail_prompt_version"] = 8
    for exercise in data["details"]["lesson-1"]["exercises"]:
        exercise.pop("checkpoint_role", None)
    cache_path(23).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    loaded = load_curriculum(23)

    assert loaded is not None
    assert loaded.details == {}
    exercises = [
        entry["exercise"]
        for entry in loaded.recovery_activity["lesson-1"]
    ]
    assert [exercise["checkpoint_role"] for exercise in exercises] == [
        "understanding", "transfer",
    ]
    assert exercises[0]["user_answer"] == "入口"
    assert exercises[0]["grade"] == "correct"
    assert exercises[1]["user_answer"] == "新场景"
    migrated = json.loads(cache_path(23).read_text(encoding="utf-8"))
    assert migrated["detail_prompt_version"] == curriculum.detail_prompt_version
    assert [
        entry["exercise"]["checkpoint_role"]
        for entry in migrated["recovery_activity"]["lesson-1"]
    ] == ["understanding", "transfer"]


def test_current_cache_repairs_unfinishable_roles_without_losing_answers(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=230,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口顺序",
            status="current",
        )],
        details={"lesson-1": LessonDetail(
            content_md="旧课程正文仍保留用户已经完成的学习证据。",
            exercises=[
                Exercise(
                    checkpoint_role="practice",
                    user_answer="入口先运行",
                    grade="correct",
                ),
                Exercise(
                    checkpoint_role="understanding",
                    user_answer="新场景仍从入口开始",
                    grade="correct",
                ),
            ],
        )},
    )
    save_curriculum(curriculum)

    loaded = load_curriculum(230)

    assert loaded is not None
    exercises = loaded.details["lesson-1"].exercises
    assert [exercise.checkpoint_role for exercise in exercises] == [
        "understanding", "transfer",
    ]
    assert [exercise.user_answer for exercise in exercises] == [
        "入口先运行", "新场景仍从入口开始",
    ]
    assert [exercise.grade for exercise in exercises] == ["correct", "correct"]
    persisted = json.loads(cache_path(230).read_text(encoding="utf-8"))
    assert [
        exercise["checkpoint_role"]
        for exercise in persisted["details"]["lesson-1"]["exercises"]
    ] == ["understanding", "transfer"]


def test_cache_drops_invalid_unstarted_detail_for_on_demand_regeneration(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=24,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-21T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口顺序", status="current")],
        details={"lesson-1": LessonDetail(
            content_md="缺少完整教学结构",
            exercises=[Exercise(intro="还没有开始")],
        )},
    )
    save_curriculum(curriculum)

    loaded = load_curriculum(24)

    assert loaded is not None
    assert loaded.details == {}
    repaired = json.loads(cache_path(24).read_text(encoding="utf-8"))
    assert repaired["details"] == {}


def test_cache_quality_gate_receives_python_output_progress(
    monkeypatch, tmp_path,
) -> None:
    import debrief.engine.curriculum_planner as planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=241,
        project_path=str(tmp_path / "project"),
        generated_at="2026-08-01T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="variables",
                title="先看懂变量",
                concept_refs=["value", "variable", "assignment"],
            ),
            LessonSpec(
                id="output",
                title="再看懂输出",
                concept_refs=["print"],
            ),
        ],
        details={
            "variables": LessonDetail(content_md="旧变量课程"),
            "output": LessonDetail(content_md="旧输出课程"),
        },
    )
    save_curriculum(curriculum)
    observed: dict[str, bool | None] = {}

    def quality_issues(
        detail, spec, *, is_first_lesson=False, output_taught=None,
    ):
        observed[spec.id] = output_taught
        return ["force regeneration"]

    monkeypatch.setattr(planner, "lesson_detail_quality_issues", quality_issues)

    loaded = load_curriculum(241)

    assert loaded is not None
    assert loaded.details == {}
    assert observed == {"variables": False, "output": True}


def test_cache_regenerates_invalid_detail_without_losing_learner_activity(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        apply_curriculum_recovery_activity,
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
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        ("\n" * 13)
        + "if __name__ == '__main__':\n"
        "    run()\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=25,
        project_path=str(project),
        generated_at="2026-07-21T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口顺序",
            status="current",
            concept_refs=["entry_point"],
            user_code_refs=[CodeRef(
                file="main.py",
                lines=[14],
                why_relevant="项目的实际启动入口",
            )],
        )],
        details={"lesson-1": LessonDetail(
            content_md=(
                "## 3. 用法逐步拆\n"
                "例子 1：读取设置后显示首页。先读取设置，再显示首页。\n"
                "## 5. 容易踩的坑\n不要把所有代码当成同时执行。"
            ),
            exercises=[
                Exercise(
                    checkpoint_role="understanding",
                    user_answer="程序从入口开始",
                ),
                Exercise(
                    type="mcq",
                    checkpoint_role="transfer",
                    intro="读取设置后显示首页，下面哪个顺序正确？",
                    expected_output="B",
                ),
            ],
        )},
    )
    save_curriculum(curriculum)
    cached = json.loads(cache_path(25).read_text(encoding="utf-8"))
    cached["detail_prompt_version"] = 9
    cache_path(25).write_text(json.dumps(cached, ensure_ascii=False), encoding="utf-8")

    loaded = load_curriculum(25)

    assert loaded is not None
    assert loaded.details == {}
    recovered = loaded.recovery_activity["lesson-1"]
    assert len(recovered) == 1
    assert recovered[0]["source_lesson_title"] == "入口顺序"
    assert recovered[0]["exercise"]["user_answer"] == "程序从入口开始"
    replacement = LessonDetail(
        content_md="新的合格课程正文",
        exercises=[
            Exercise(checkpoint_role="understanding"),
            Exercise(checkpoint_role="transfer"),
        ],
    )
    assert apply_curriculum_recovery_activity(
        loaded,
        "lesson-1",
        replacement,
    ) == 1
    assert replacement.exercises[0].user_answer == "程序从入口开始"
    assert replacement.exercises[1].user_answer == ""
    repaired = json.loads(cache_path(25).read_text(encoding="utf-8"))
    assert repaired["detail_prompt_version"] == curriculum.detail_prompt_version
    assert repaired["details"] == {}
    assert repaired["recovery_activity"]["lesson-1"][0]["exercise"][
        "user_answer"
    ] == "程序从入口开始"


def test_cache_repairs_repetitive_prose_without_losing_learning_activity(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    curriculum = Curriculum(
        project_id=251,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步等待", status="completed")],
        details={"lesson-1": LessonDetail(
            content_md=(
                "## 3. 用法逐步拆\n"
                "例子 1：等待任务。执行后，执行后，结果返回。"
                "你可以这样判断：先先找任务，再再看接收位置。"
            ),
            exercises=[Exercise(
                checkpoint_role="understanding",
                user_answer="等待结果后继续",
                grade="correct",
            )],
        )},
    )
    save_curriculum(curriculum)

    loaded = load_curriculum(251)

    assert loaded is not None
    detail = loaded.details["lesson-1"]
    assert "执行后，执行后" not in detail.content_md
    assert "先先" not in detail.content_md
    assert "再再" not in detail.content_md
    assert detail.exercises[0].user_answer == "等待结果后继续"
    assert detail.exercises[0].grade == "correct"
    persisted = json.loads(cache_path(251).read_text(encoding="utf-8"))
    assert "执行后，执行后" not in persisted["details"]["lesson-1"]["content_md"]
    assert persisted["details"]["lesson-1"]["exercises"][0]["user_answer"] == (
        "等待结果后继续"
    )


def test_cache_never_replaces_an_answered_transfer_checkpoint(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("run()\n", encoding="utf-8")
    answered_transfer = Exercise(
        type="mcq",
        checkpoint_role="transfer",
        intro="读取设置后显示首页，下面哪个顺序正确？",
        code="读取设置后显示首页",
        expected_output="B",
        user_answer="B",
        grade="correct",
    )
    curriculum = Curriculum(
        project_id=26,
        project_path=str(project),
        generated_at="2026-07-21T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口顺序",
            user_code_refs=[CodeRef(file="main.py", lines=[1])],
        )],
        details={"lesson-1": LessonDetail(
            content_md=(
                "## 3. 用法逐步拆\n"
                "例子 1：读取设置后显示首页。先读取设置，再显示首页。"
            ),
            exercises=[
                Exercise(checkpoint_role="understanding", user_answer="入口"),
                answered_transfer,
            ],
        )},
    )
    save_curriculum(curriculum)

    loaded = load_curriculum(26)

    assert loaded is not None
    preserved = loaded.details["lesson-1"].exercises[-1]
    assert preserved.type == "mcq"
    assert preserved.user_answer == "B"
    assert preserved.grade == "correct"
    assert preserved.code == "读取设置后显示首页"


def test_v7_non_python_course_is_regenerated(monkeypatch, tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        cache_path,
        load_curriculum,
        read_curriculum_source_change,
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
        details={
            "lesson-1": LessonDetail(
                exercises=[
                    Exercise(
                        checkpoint_role="understanding",
                        user_answer="入口先注册路由",
                        grade="partial",
                        feedback="还需要说明启动调用。",
                    )
                ]
            )
        },
    )
    save_curriculum(curriculum)
    data = json.loads(cache_path(11).read_text(encoding="utf-8"))
    data.pop("language")
    data["prompt_version"] = 7
    data["detail_prompt_version"] = 7
    cache_path(11).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    assert load_curriculum(11) is None
    assert not cache_path(11).exists()
    notice = read_curriculum_source_change(11)
    assert notice is not None
    assert notice["refresh_reason"] == "prompt_upgrade"
    recovered = notice["recovery_activity"]["lesson-1"][0]["exercise"]
    assert recovered["user_answer"] == "入口先注册路由"
    assert recovered["grade"] == "partial"
    assert recovered["feedback"] == "还需要说明启动调用。"
    assert notice["recovery_activity"]["lesson-1"][0][
        "source_lesson_title"
    ] == "入口复盘"


def test_source_change_recovery_restores_answer_without_reusing_old_teaching(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        apply_curriculum_recovery_activity,
        load_curriculum,
        read_curriculum_source_change,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    source = project / "main.py"
    source.write_text("print('before')\n", encoding="utf-8")
    old = Curriculum(
        project_id=82,
        project_path=str(project),
        generated_at="2026-07-25T00:00:00",
        skeleton=[
            LessonSpec(
                id="old-entry",
                title="程序入口",
                concept_refs=["entry_point"],
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
        details={
            "old-entry": LessonDetail(
                content_md="旧课程正文，不应复制到新课程。",
                exercises=[
                    Exercise(
                        intro="旧题面",
                        checkpoint_role="understanding",
                        user_answer="先读取入口",
                        grade="partial",
                        feedback="方向正确。",
                        runtime_status="passed",
                        runtime_stdout="before",
                        runtime_exit_code=0,
                        runtime_elapsed_ms=8,
                    )
                ],
            )
        },
    )
    save_curriculum(old)
    source.write_text("print('after')\n", encoding="utf-8")

    assert load_curriculum(82, expected_project_path=project) is None
    notice = read_curriculum_source_change(82)
    assert notice is not None
    assert notice["refresh_reason"] == "source_changed"

    refreshed = Curriculum(
        project_id=82,
        project_path=str(project),
        generated_at="2026-07-25T01:00:00",
        skeleton=[
            LessonSpec(
                id="new-entry",
                title="程序入口",
                concept_refs=["entry_point"],
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
        recovery_activity={
            "new-entry": notice["recovery_activity"]["old-entry"],
        },
    )
    new_detail = LessonDetail(
        content_md="这是按当前代码生成的新课程正文。",
        exercises=[
            Exercise(
                intro="新题面",
                checkpoint_role="understanding",
            )
        ],
    )

    assert apply_curriculum_recovery_activity(
        refreshed,
        "new-entry",
        new_detail,
    ) == 1
    restored = new_detail.exercises[0]
    assert new_detail.content_md == "这是按当前代码生成的新课程正文。"
    assert restored.intro == "新题面"
    assert restored.user_answer == "先读取入口"
    assert restored.grade == "partial"
    assert restored.feedback == "方向正确。"
    assert restored.runtime_status == "interrupted"
    assert restored.runtime_stdout == ""
    assert "重新运行验证" in restored.runtime_error


def test_cached_course_binds_verified_entry_and_concept_evidence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "state = 'ready'\nfrom app import run\n\nif __name__ == '__main__':\n    run()\n",
        encoding="utf-8",
    )
    workers = project / "src" / "workers.py"
    workers.parent.mkdir()
    workers.write_text(
        "async def fetch():\n"
        "    return await load_result()\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=21,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[
            LessonSpec(id="entry", title="程序从哪里开始运行", concept_refs=["entry_point"]),
            LessonSpec(id="state", title="变量如何保存项目状态", concept_refs=["variable"]),
            LessonSpec(id="call", title="函数如何串起一次任务", concept_refs=["function", "call"]),
            LessonSpec(id="async", title="异步任务为什么需要等待", concept_refs=["await"]),
        ],
    )

    changed = bind_curriculum_evidence(curriculum, [
        {
            "file_path": "src/workers.py",
            "line": 1,
            "name": "async def fetch",
            "kind": "async_def",
        },
    ])

    assert changed
    assert curriculum.skeleton[0].user_code_refs[0].file == "main.py"
    assert curriculum.skeleton[0].user_code_refs[0].lines == [4]
    assert curriculum.skeleton[1].user_code_refs[0].lines == [1]
    assert curriculum.skeleton[2].user_code_refs[0].lines == [5]
    assert curriculum.skeleton[3].user_code_refs[0].file == "src/workers.py"
    assert curriculum.skeleton[3].user_code_refs[0].lines == [2]


def test_command_entry_lesson_binds_pep621_manifest_not_main_guard(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "def main():\n"
        "    return 0\n\n"
        "if __name__ == '__main__':\n"
        "    main()\n",
        encoding="utf-8",
    )
    package = project / "src" / "demo"
    package.mkdir(parents=True)
    (package / "__main__.py").write_text(
        "def main():\n"
        "    return 0\n",
        encoding="utf-8",
    )
    (project / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n\n'
        "[project.gui-scripts]\n"
        'demo = "demo.__main__:main"\n',
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=24,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="command-entry",
                title="入口脚本：gui-scripts 怎么让 demo 变成命令",
                part=2,
                concept_refs=["gui-scripts", "entry point"],
                user_code_refs=[
                    CodeRef(
                        file="main.py",
                        lines=[4],
                        why_relevant="旧课程误绑的源码入口",
                    )
                ],
            )
        ],
    )

    assert bind_curriculum_evidence(curriculum, [])
    assert curriculum.skeleton[0].user_code_refs == [
        CodeRef(
            file="pyproject.toml",
            lines=[5],
            why_relevant="`demo` 命令映射到 Python 调用目标的真实声明",
        ),
        CodeRef(
            file="src/demo/__main__.py",
            lines=[1],
            why_relevant="`demo` 命令最终调用的 `main` 函数定义",
        ),
    ]
    assert bind_curriculum_evidence(curriculum, []) is False


def test_command_entry_lesson_does_not_invent_manifest_evidence(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "if __name__ == '__main__':\n"
        "    run()\n",
        encoding="utf-8",
    )
    (project / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n',
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=25,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="command-entry",
                title="gui-scripts 怎么让 demo 变成命令",
                part=2,
                concept_refs=["gui-scripts", "entry point"],
            )
        ],
    )

    assert bind_curriculum_evidence(curriculum, []) is False
    assert curriculum.skeleton[0].user_code_refs == []


def test_part_one_print_lesson_drops_unrelated_call_without_losing_activity(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "import sys\n"
        "from app import main\n\n"
        'if __name__ == "__main__":\n'
        "    sys.exit(main())\n",
        encoding="utf-8",
    )
    wrong_ref = CodeRef(
        file="main.py",
        lines=[5],
        why_relevant="项目入口中的函数调用",
    )
    answered = Exercise(
        checkpoint_role="understanding",
        user_answer="hello",
        grade="correct",
    )
    curriculum = Curriculum(
        project_id=22,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="print",
                title="用 print 让程序说话",
                part=1,
                concept_refs=["print", "function_call", "output"],
                user_code_refs=[wrong_ref],
            )
        ],
        details={
            "print": LessonDetail(
                content_md=(
                    "## 3. 用法逐步拆\n先学习 print 的基本规则。\n"
                    "## 4. 你的项目里在哪用了\n"
                    "旧课程把 main.py 第 5 行当成 print 证据。\n"
                    "## 5. 容易踩的坑\n不要忘记括号。"
                ),
                user_code_refs=[wrong_ref],
                exercises=[answered],
            )
        },
    )

    changed = bind_curriculum_evidence(curriculum, [])

    assert changed
    assert curriculum.skeleton[0].user_code_refs == []
    detail = curriculum.details["print"]
    assert detail.user_code_refs == []
    assert detail.exercises[0].user_answer == "hello"
    assert detail.exercises[0].grade == "correct"
    assert "当前项目索引没有提供能直接支持" in detail.content_md
    assert "不会拿无关文件或行号充当项目证据" in detail.content_md
    assert "全局搜索 `print`" in detail.content_md
    assert "main.py 第 5 行" not in detail.content_md


def test_part_one_print_lesson_keeps_direct_print_evidence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        'message = "hello"\nprint(message)\n',
        encoding="utf-8",
    )
    ref = CodeRef(
        file="main.py",
        lines=[2],
        why_relevant="项目中的真实输出",
    )
    curriculum = Curriculum(
        project_id=23,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="print",
                title="用 print 让程序说话",
                part=1,
                concept_refs=["print", "function_call", "output"],
                user_code_refs=[ref],
            )
        ],
    )

    assert bind_curriculum_evidence(curriculum, []) is False
    assert curriculum.skeleton[0].user_code_refs == [ref]


def test_cached_lesson_drops_blank_reference_and_deduplicates_evidence(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonDetail,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "from __future__ import annotations\n"
        "\n"
        "\n"
        "import sys\n"
        "from pathlib import Path\n",
        encoding="utf-8",
    )
    old_ref = CodeRef(file="main.py", lines=[3, 4])
    curriculum = Curriculum(
        project_id=24,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="imports",
                title="认识 import",
                part=1,
                concept_refs=["import", "sys", "pathlib"],
                user_code_refs=[old_ref],
            )
        ],
        details={
            "imports": LessonDetail(
                content_md=(
                    "## 3. 用法逐步拆\n先理解 import。\n"
                    "## 4. 回到项目\n旧证据。\n"
                    "## 5. 容易踩的坑\n注意大小写。"
                ),
                user_code_refs=[old_ref],
            )
        },
    )

    assert bind_curriculum_evidence(curriculum, [])
    assert curriculum.skeleton[0].user_code_refs[0].lines == [4, 5]
    detail = curriculum.details["imports"]
    assert detail.user_code_refs[0].lines == [4, 5]
    assert detail.content_md.count("import sys") == 1
    assert "   3 →" not in detail.content_md
    assert "   4 → import sys" in detail.content_md
    assert "   5 → from pathlib import Path" in detail.content_md


def test_cached_lesson_moves_nearby_syntax_evidence_to_exact_lines(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonDetail,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        '"""entry"""\n'
        "from __future__ import annotations\n\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "_SRC = Path(__file__).parent / 'src'\n"
        "if _SRC.exists() and str(_SRC) not in sys.path:\n"
        "    sys.path.insert(0, str(_SRC))\n\n"
        "from app import main\n\n"
        'if __name__ == "__main__":\n'
        "    sys.exit(main())\n",
        encoding="utf-8",
    )
    old_ref = CodeRef(file="main.py", lines=[9, 11])
    curriculum = Curriculum(
        project_id=26,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="main-guard",
                title="main 函数与 __name__ 守卫",
                part=2,
                concept_refs=["def main", "if __name__"],
                user_code_refs=[old_ref],
            )
        ],
        details={
            "main-guard": LessonDetail(
                content_md=(
                    "## 3. 用法逐步拆\n理解入口守卫。\n"
                    "## 4. 回到项目\n旧证据。\n"
                    "## 5. 容易踩的坑\n不要混淆导入和直接运行。"
                ),
                user_code_refs=[old_ref],
            )
        },
    )

    assert bind_curriculum_evidence(curriculum, [])
    expected = [11, 13]
    assert curriculum.skeleton[0].user_code_refs[0].lines == expected
    detail = curriculum.details["main-guard"]
    assert detail.user_code_refs[0].lines == expected
    assert "`main.py` · 第 11、13 行" in detail.content_md
    assert "  11 → from app import main" in detail.content_md
    assert '  13 → if __name__ == "__main__":' in detail.content_md


def test_cached_sys_path_lesson_uses_code_not_comment_and_keeps_mutation(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonDetail,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        '"""entry"""\n'
        "from __future__ import annotations\n\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "# Let python main.py import the package\n"
        "_SRC = Path(__file__).parent / 'src'\n"
        "if _SRC.exists() and str(_SRC) not in sys.path:\n"
        "    sys.path.insert(0, str(_SRC))\n",
        encoding="utf-8",
    )
    old_ref = CodeRef(file="main.py", lines=[7, 8, 9])
    curriculum = Curriculum(
        project_id=27,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="import-path",
                title="sys.path 给 Python 指路",
                part=2,
                concept_refs=["sys.path", "Path", "import path"],
                user_code_refs=[old_ref],
            )
        ],
        details={
            "import-path": LessonDetail(
                content_md=(
                    "## 3. 用法逐步拆\n理解模块搜索路径。\n"
                    "## 4. 回到项目\n旧证据。\n"
                    "## 5. 容易踩的坑\n不要覆盖默认路径。"
                ),
                user_code_refs=[old_ref],
            )
        },
    )

    assert bind_curriculum_evidence(curriculum, [])
    expected = [5, 8, 9, 10]
    assert curriculum.skeleton[0].user_code_refs[0].lines == expected
    detail = curriculum.details["import-path"]
    assert detail.user_code_refs[0].lines == expected
    assert "`main.py` · 第 5、8、9、10 行" in detail.content_md
    assert "   7 →" not in detail.content_md
    assert "   5 → from pathlib import Path" in detail.content_md
    assert "  10 →     sys.path.insert(0, str(_SRC))" in detail.content_md


def test_cached_manifest_evidence_uses_its_own_syntax_fence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _verified_project_evidence_section,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n'
        "dependencies = [\n"
        '    "requests>=2.28",\n'
        "]\n",
        encoding="utf-8",
    )
    section = _verified_project_evidence_section(
        LessonSpec(
            id="dependencies",
            title="看懂项目依赖",
            part=2,
            concept_refs=["dependencies", "toml"],
            user_code_refs=[
                CodeRef(file="pyproject.toml", lines=[3])
            ],
        ),
        str(project),
        "Python",
    )

    assert "### `pyproject.toml` · 第 3 行" in section
    assert "```toml\n" in section
    assert "```python\n" not in section


def test_class_evidence_window_includes_first_method(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _verified_project_evidence_section,
    )

    project = tmp_path / "project"
    source = project / "src" / "demo.py"
    source.parent.mkdir(parents=True)
    source.write_text(
        "from __future__ import annotations\n"
        "\n"
        "\n"
        "class DemoController:\n"
        "    \"\"\"Keep project state.\"\"\"\n"
        "\n"
        "    def __init__(self):\n"
        "        self.ready = False\n",
        encoding="utf-8",
    )

    section = _verified_project_evidence_section(
        LessonSpec(
            id="class",
            title="class 类与对象",
            part=3,
            concept_refs=["class", "object", "instance", "method"],
            user_code_refs=[
                CodeRef(file="src/demo.py", lines=[4])
            ],
        ),
        str(project),
        "Python",
    )

    assert "   4 → class DemoController:" in section
    assert "   7       def __init__(self):" in section


def test_capstone_evidence_renders_all_three_route_checkpoints(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        LessonSpec,
        _verified_project_evidence_section,
    )

    project = tmp_path / "project"
    project.mkdir()
    for filename, source in (
        ("main.py", "def main():\n    return load_state()\n"),
        ("store.py", "def load_state():\n    return validate_state()\n"),
        ("validate.py", "def validate_state():\n    return True\n"),
    ):
        (project / filename).write_text(source, encoding="utf-8")

    section = _verified_project_evidence_section(
        LessonSpec(
            id="final",
            title="用真实代码完成一次综合复盘",
            part=4,
            concept_refs=["control_flow"],
            user_code_refs=[
                CodeRef(file="main.py", lines=[1]),
                CodeRef(file="store.py", lines=[1]),
                CodeRef(file="validate.py", lines=[1]),
            ],
        ),
        str(project),
        "Python",
    )

    assert section.startswith("## 4. 沿真实代码完成综合复盘")
    assert "### `main.py` · 第 1 行" in section
    assert "### `store.py` · 第 1 行" in section
    assert "### `validate.py` · 第 1 行" in section


def test_loading_cached_lesson_repairs_blank_reference_and_persists_it(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "from __future__ import annotations\n"
        "\n"
        "\n"
        "import sys\n"
        "from pathlib import Path\n",
        encoding="utf-8",
    )
    old_ref = CodeRef(file="main.py", lines=[3, 4])
    curriculum = Curriculum(
        project_id=25,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        language="Python",
        skeleton=[
            LessonSpec(
                id="imports",
                title="认识 import",
                part=1,
                concept_refs=["import", "sys", "pathlib"],
                user_code_refs=[old_ref],
            )
        ],
        details={
            "imports": LessonDetail(
                content_md=(
                    "## 3. 用法逐步拆\n先理解 import。\n"
                    "## 4. 回到项目\n旧证据。\n"
                    "## 5. 容易踩的坑\n注意大小写。"
                ),
                user_code_refs=[old_ref],
                exercises=[
                    Exercise(
                        type="mcq",
                        user_answer="A",
                        expected_output="A",
                    )
                ],
            )
        },
    )
    assert save_curriculum(curriculum)

    loaded = load_curriculum(25, expected_project_path=project)

    assert loaded is not None
    assert loaded.skeleton[0].user_code_refs[0].lines == [4]
    detail = loaded.details["imports"]
    assert detail.user_code_refs[0].lines == [4]
    assert detail.content_md.count("import sys") == 1
    assert "   3 →" not in detail.content_md
    restored = load_curriculum(25, expected_project_path=project)
    assert restored is not None
    assert restored.skeleton[0].user_code_refs[0].lines == [4]


def test_cached_course_repairs_wrong_existing_entry_without_losing_learning_activity(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "agent"
    entry = project / "agent_cli" / "main.py"
    unrelated = project / "acp_adapter" / "server.py"
    entry.parent.mkdir(parents=True)
    unrelated.parent.mkdir()
    entry.write_text(
        "def main():\n    return 0\n\nif __name__ == '__main__':\n    main()\n",
        encoding="utf-8",
    )
    unrelated.write_text("async def send_usage():\n    return None\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        "[project]\nname='agent'\nversion='0.1.0'\n"
        "[project.scripts]\nagent='agent_cli.main:main'\n",
        encoding="utf-8",
    )
    wrong_ref = CodeRef(
        file="acp_adapter/server.py",
        lines=[1],
        why_relevant="旧缓存误认的入口",
    )
    answered = Exercise(
        checkpoint_role="understanding",
        user_answer="入口会先调用 main",
        grade="correct",
    )
    curriculum = Curriculum(
        project_id=31,
        project_path=str(project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="entry",
            title="从 Python 项目入口读懂执行顺序",
            concept_refs=["entry_point"],
            user_code_refs=[wrong_ref],
        )],
        details={"entry": LessonDetail(
            content_md=(
                "## 3. 逐步拆解\n先找到入口，再按调用顺序阅读。\n"
                "## 4. 回到旧证据\n"
                "旧课程把 `acp_adapter/server.py` 第 1 行当成入口。\n"
                "## 5. 容易踩的坑\n不要从任意函数猜启动顺序。"
            ),
            user_code_refs=[wrong_ref],
            exercises=[answered],
        )},
    )

    changed = bind_curriculum_evidence(curriculum, [])

    assert changed
    expected_ref = CodeRef(
        file="agent_cli/main.py",
        lines=[4],
        why_relevant="项目的实际启动入口",
    )
    assert curriculum.skeleton[0].user_code_refs == [expected_ref]
    detail = curriculum.details["entry"]
    assert detail.user_code_refs == [expected_ref]
    assert detail.exercises[0].user_answer == "入口会先调用 main"
    assert detail.exercises[0].grade == "correct"
    assert detail.content_md.count("## 4.") == 1
    assert "`agent_cli/main.py` · 第 4 行" in detail.content_md
    assert "acp_adapter/server.py" not in detail.content_md


def test_cached_entry_lesson_does_not_guess_an_arbitrary_source_file(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "worker-library"
    source = project / "src" / "worker.py"
    source.parent.mkdir(parents=True)
    source.write_text("async def consume():\n    return 1\n", encoding="utf-8")
    curriculum = Curriculum(
        project_id=32,
        project_path=str(project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="entry",
            title="程序从哪里开始运行",
            concept_refs=["entry_point"],
        )],
    )

    changed = bind_curriculum_evidence(curriculum, [{
        "file_path": "src/worker.py",
        "line": 1,
        "name": "async def consume",
        "kind": "async_def",
    }])

    assert not changed
    assert curriculum.skeleton[0].user_code_refs == []


def test_course_binds_cjs_main_variable_and_route_evidence_without_conventional_entry(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "worker-suite"
    source = project / "scripts" / "job.cjs"
    source.parent.mkdir(parents=True)
    source.write_text(
        "const status = 'ready';\n"
        "async function main() {\n"
        "  return status;\n"
        "}\n"
        "main();\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=34,
        project_path=str(project),
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(
                id="entry",
                title="程序从哪里开始运行",
                concept_refs=["entry_point"],
            ),
            LessonSpec(
                id="state",
                title="变量如何保存项目状态",
                concept_refs=["variable"],
            ),
            LessonSpec(
                id="call",
                title="函数如何串起一次任务",
                concept_refs=["function", "call"],
            ),
            LessonSpec(
                id="async",
                title="异步任务为什么需要等待",
                concept_refs=["async", "await"],
            ),
            LessonSpec(
                id="route",
                title="从入口复盘完整执行路线",
                concept_refs=["control_flow"],
            ),
        ],
    )
    concepts = [
        {
            "file": "scripts/job.cjs",
            "line": 1,
            "name": "status",
            "kind": "variable",
        },
        {
            "file": "scripts/job.cjs",
            "line": 2,
            "name": "async main",
            "kind": "async_def",
        },
    ]

    changed = bind_curriculum_evidence(curriculum, concepts)

    assert changed
    assert all(spec.user_code_refs for spec in curriculum.skeleton)
    assert curriculum.skeleton[0].user_code_refs[0].lines == [2]
    assert curriculum.skeleton[1].user_code_refs[0].lines == [1]
    assert curriculum.skeleton[-1].user_code_refs[0].lines == [2]


def test_generated_course_replaces_unsupported_lesson_with_local_project_evidence(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonDetail,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "quant-New-project-2"
    project.mkdir()
    (project / "app.py").write_text(
        "def main() -> None:\n"
        '    project_name = "quant-New-project-2"\n'
        "    print(project_name)\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    main()\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=35,
        project_path=str(project),
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(
                id="entry",
                title="程序从哪里开始运行",
                part=1,
                concept_refs=["entry_point"],
            ),
            LessonSpec(
                id="state",
                title="变量如何保存项目状态",
                part=2,
                concept_refs=["variable"],
                prereqs=["entry"],
            ),
            LessonSpec(
                id="call",
                title="函数如何串起一次任务",
                part=2,
                concept_refs=["function", "call"],
                prereqs=["state"],
            ),
            LessonSpec(
                id="async",
                title="异步任务为什么需要等待",
                part=3,
                concept_refs=["async", "await"],
                prereqs=["call"],
            ),
            LessonSpec(
                id="route",
                title="从入口复盘完整执行路线",
                part=4,
                concept_refs=["control_flow"],
                prereqs=["async"],
            ),
        ],
        details={"async": LessonDetail(content_md="旧的异步课程内容")},
    )
    concepts = [
        {
            "file": "app.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        },
        {
            "file": "app.py",
            "line": 2,
            "name": "project_name",
            "kind": "variable",
        },
    ]

    changed = reconcile_generated_curriculum_evidence(curriculum, concepts)

    assert changed
    assert len(curriculum.skeleton) == 5
    assert all(spec.user_code_refs for spec in curriculum.skeleton)
    assert [spec.part for spec in curriculum.skeleton] == [1, 2, 2, 3, 4]
    repaired = next(spec for spec in curriculum.skeleton if spec.id == "async")
    assert "异步" not in repaired.title
    assert "async" not in repaired.concept_refs
    assert repaired.prereqs == ["call"]
    assert "async" not in curriculum.details


def test_generated_course_keeps_unanchored_foundation_in_part_one(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "app"
    project.mkdir()
    foundation = LessonSpec(
        id="foundation",
        title="程序到底是什么",
        part=1,
        concept_refs=["program", "instruction"],
    )
    curriculum = Curriculum(
        project_id=36,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[foundation],
    )

    changed = reconcile_generated_curriculum_evidence(curriculum, [])

    assert not changed
    assert curriculum.skeleton == [foundation]
    assert curriculum.skeleton[0].part == 1
    assert curriculum.skeleton[0].title == "程序到底是什么"
    assert curriculum.skeleton[0].user_code_refs == []


def test_generated_course_replaces_missing_model_paths_with_verified_evidence(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "debrief"
    worker = project / "src" / "debrief" / "app" / "workers.py"
    worker.parent.mkdir(parents=True)
    worker.write_text(
        "class AgentScanWorker:\n"
        "    pass\n",
        encoding="utf-8",
    )
    async_worker = project / "src" / "debrief" / "util" / "async_worker.py"
    async_worker.parent.mkdir(parents=True)
    async_worker.write_text(
        "async def run_task():\n"
        "    return 1\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=37,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="class",
                title="class 类与对象：AgentScanWorker 为什么是个类",
                part=3,
                concept_refs=["class", "AgentScanWorker"],
                user_code_refs=[CodeRef(
                    file="src/debrief/engine/agent_scan_worker.py",
                    lines=[1],
                )],
            ),
            LessonSpec(
                id="async",
                title="async/await 异步：AsyncWorker 怎么不卡界面",
                part=3,
                prereqs=["class"],
                concept_refs=["async", "await"],
                user_code_refs=[CodeRef(
                    file="src/debrief/engine/async_worker.py",
                    lines=[1],
                )],
            ),
        ],
    )
    concepts = [
        {
            "file": "src/debrief/app/workers.py",
            "line": 1,
            "name": "AgentScanWorker",
            "kind": "class_def",
        },
        {
            "file": "src/debrief/util/async_worker.py",
            "line": 1,
            "name": "run_task",
            "kind": "async_def",
        },
    ]

    changed = reconcile_generated_curriculum_evidence(curriculum, concepts)

    assert changed
    assert [
        spec.user_code_refs[0].file for spec in curriculum.skeleton
    ] == [
        "src/debrief/app/workers.py",
        "src/debrief/util/async_worker.py",
    ]
    assert all(
        (project / spec.user_code_refs[0].file).is_file()
        for spec in curriculum.skeleton
    )


def test_cached_first_lesson_keeps_existing_non_entry_evidence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "app"
    project.mkdir()
    (project / "main.py").write_text(
        "if __name__ == '__main__':\n    run()\n",
        encoding="utf-8",
    )
    variable = project / "state.py"
    variable.write_text("status = 'ready'\n", encoding="utf-8")
    state_ref = CodeRef(file="state.py", lines=[1], why_relevant="状态变量")
    curriculum = Curriculum(
        project_id=33,
        project_path=str(project),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="state",
            title="变量如何保存项目状态",
            concept_refs=["variable"],
            user_code_refs=[state_ref],
        )],
    )

    changed = bind_curriculum_evidence(curriculum, [])

    assert not changed
    assert curriculum.skeleton[0].user_code_refs == [state_ref]


def test_cached_course_with_complete_evidence_does_not_reopen_project_files(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("run()\n", encoding="utf-8")
    curriculum = Curriculum(
        project_id=23,
        project_path=str(project),
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(
            id="entry",
            title="程序从哪里开始运行",
            user_code_refs=[CodeRef(file="main.py", lines=[1])],
        )],
    )
    monkeypatch.setattr(
        curriculum_planner,
        "first_code_file",
        lambda _root: (_ for _ in ()).throw(AssertionError("project file reopened")),
    )

    assert not curriculum_planner.bind_curriculum_evidence(curriculum, [])


def test_cached_course_does_not_bind_stale_or_missing_evidence(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    curriculum = Curriculum(
        project_id=22,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(id="variable", title="变量如何保存项目状态", concept_refs=["variable"])],
    )

    changed = bind_curriculum_evidence(curriculum, [{
        "file_path": "src/missing.py",
        "line": 8,
        "name": "state",
        "kind": "class_def",
    }])

    assert not changed
    assert curriculum.skeleton[0].user_code_refs == []


def test_execution_flow_lesson_binds_real_application_entry(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        bind_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        '"""Application entry."""\n'
        "from __future__ import annotations\n\n"
        "import sys\n"
        "from debrief.__main__ import main\n\n"
        'if __name__ == "__main__":\n'
        "    sys.exit(main())\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=34,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="flow",
                title="从头到尾走一遍应用执行顺序",
                part=4,
                concept_refs=["execution flow", "application start"],
                user_code_refs=[
                    CodeRef(
                        file="main.py",
                        lines=[2],
                        why_relevant="旧缓存只指向 future import",
                    )
                ],
            )
        ],
    )

    assert bind_curriculum_evidence(curriculum, [])
    assert curriculum.skeleton[0].user_code_refs == [
        CodeRef(
            file="main.py",
            lines=[7],
            why_relevant="项目的实际启动入口",
        )
    ]


def test_reconcile_preserves_answers_when_replacing_unsupported_final_lesson(
    monkeypatch, tmp_path,
) -> None:
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    (project / "worker.py").write_text(
        "def load_state():\n    return 'ready'\n",
        encoding="utf-8",
    )
    stale = LessonSpec(
        id="final",
        title="用真实代码完成一次综合复盘",
        part=4,
        concept_refs=["ChatController", "acquire"],
    )
    curriculum = Curriculum(
        project_id=35,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[stale],
        details={
            "final": LessonDetail(
                exercises=[
                    Exercise(
                        checkpoint_role="understanding",
                        user_answer="先找到真实定义",
                        grade="correct",
                    )
                ]
            )
        },
    )
    replacement = LessonSpec(
        id="local-final",
        title="沿真实 main 函数完成综合复盘",
        part=4,
        concept_refs=["control_flow"],
        user_code_refs=[
            CodeRef(file="main.py", lines=[1], why_relevant="真实入口函数"),
            CodeRef(file="worker.py", lines=[1], why_relevant="真实状态读取"),
        ],
    )
    monkeypatch.setattr(
        curriculum_planner,
        "build_local_curriculum_outline",
        lambda *_args, **_kwargs: Curriculum(
            project_id=35,
            project_path=str(project),
            generated_at="2026-07-29T00:00:00",
            skeleton=[replacement],
        ),
    )

    assert reconcile_generated_curriculum_evidence(
        curriculum,
        [
            {
                "file_path": "main.py",
                "line": 1,
                "name": "main",
                "kind": "function_def",
            },
            {
                "file_path": "worker.py",
                "line": 1,
                "name": "load_state",
                "kind": "function_def",
            },
        ],
    )
    assert curriculum.skeleton[0].title == replacement.title
    assert curriculum.skeleton[0].concept_refs == ["control_flow"]
    assert curriculum.skeleton[0].user_code_refs == replacement.user_code_refs
    assert "final" not in curriculum.details
    assert (
        curriculum.recovery_activity["final"][0]["exercise"]["user_answer"]
        == "先找到真实定义"
    )


def test_reconcile_replaces_disconnected_capstone_without_project_entry(
    tmp_path,
) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "from worker import run\n\n"
        "def main():\n"
        "    return run()\n\n"
        'if __name__ == "__main__":\n'
        "    main()\n",
        encoding="utf-8",
    )
    (project / "worker.py").write_text(
        "def run():\n    return load_state()\n",
        encoding="utf-8",
    )
    (project / "store.py").write_text(
        "def load_state():\n    return 'ready'\n",
        encoding="utf-8",
    )
    curriculum = Curriculum(
        project_id=36,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="final",
                title="用真实代码完成一次综合复盘",
                part=4,
                concept_refs=["control_flow"],
                user_code_refs=[
                    CodeRef(file="worker.py", lines=[1]),
                    CodeRef(file="store.py", lines=[1]),
                ],
            )
        ],
    )
    concepts = [
        {
            "file_path": "main.py",
            "line": 3,
            "name": "main",
            "kind": "function_def",
        },
        {
            "file_path": "worker.py",
            "line": 1,
            "name": "run",
            "kind": "function_def",
        },
        {
            "file_path": "store.py",
            "line": 1,
            "name": "load_state",
            "kind": "function_def",
        },
    ]

    assert reconcile_generated_curriculum_evidence(curriculum, concepts)
    final = curriculum.skeleton[0]
    assert final.user_code_refs[0].file == "main.py"
    assert {ref.file for ref in final.user_code_refs} >= {"main.py", "worker.py"}


def test_reconcile_keeps_completed_capstone_history_stable(tmp_path) -> None:
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        reconcile_generated_curriculum_evidence,
    )

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text("def main():\n    return 0\n", encoding="utf-8")
    (project / "worker.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    original_refs = [CodeRef(file="worker.py", lines=[1])]
    curriculum = Curriculum(
        project_id=37,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="final",
                title="用真实代码完成一次综合复盘",
                part=4,
                concept_refs=["legacy_concept"],
                user_code_refs=list(original_refs),
                status="completed",
            )
        ],
    )

    changed = reconcile_generated_curriculum_evidence(
        curriculum,
        [
            {
                "file_path": "main.py",
                "line": 1,
                "name": "main",
                "kind": "function_def",
            },
            {
                "file_path": "worker.py",
                "line": 1,
                "name": "run",
                "kind": "function_def",
            },
        ],
    )

    assert not changed
    assert curriculum.skeleton[0].concept_refs == ["legacy_concept"]
    assert curriculum.skeleton[0].user_code_refs == original_refs
