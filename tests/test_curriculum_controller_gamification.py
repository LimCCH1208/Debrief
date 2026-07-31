from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from debrief.core.outbound_privacy import (
    CURRENT_REMOTE_DATA_CONSENT_VERSION,
    remote_data_scope,
)


_TEST_API_BASE = "https://relay.example.com/v1"


class _DummyCurriculumView:
    def __init__(self) -> None:
        self.curriculum = None
        self.applied: list[tuple[str, str, str]] = []
        self.progress_events: list[dict] = []
        self.retry_capped: list[tuple[str, str]] = []
        self.retry_failures: list[tuple[str, str]] = []
        self.grade_failures: list[tuple[str, str]] = []
        self.teaching_save_failures: list[tuple[str, str]] = []
        self.runtime_save_failures: list[tuple[str, str]] = []
        self.awards: list[tuple[str, dict]] = []
        self.game_states: list[dict] = []
        self.learning_events: list[tuple[str, str]] = []
        self.quest_feedback: list[tuple[str, int, int, bool]] = []
        self.model_required: list[tuple[str, str]] = []
        self.model_required_options: list[dict] = []
        self.lesson_errors: list[tuple[str, str]] = []
        self.lesson_error_options: list[dict] = []
        self.course_model_required: list[tuple[str, bool]] = []
        self.course_errors: list[str] = []
        self.shown_lessons: list[str] = []
        self.loading_lessons: list[str] = []
        self.cleared_lesson_progress: list[str] = []
        self.daily_quests: list[tuple[dict, bool]] = []
        self.project_context = None
        self.generating_messages: list[str | None] = []
        self.refreshing_messages: list[str | None] = []
        self.completion_rejections: list[tuple[str, str]] = []
        self.preserved_regenerations = 0
        self.preserved_regeneration_failures: list[tuple[str, bool]] = []
        self.route_recovery_pending: list[str] = []
        self.review_completions: list[str] = []

    def set_project_context(self, project) -> None:
        self.project_context = project

    def set_curriculum(self, curriculum) -> None:
        self.curriculum = curriculum

    def show_generating(self, message: str | None = None) -> None:
        self.generating_messages.append(message)

    def show_refreshing_project_evidence(
        self,
        message: str | None = None,
    ) -> None:
        self.refreshing_messages.append(message)

    def show_regenerating_preserving_course(self) -> None:
        self.preserved_regenerations += 1

    def show_regeneration_failed_preserving_course(
        self,
        message: str,
        *,
        model_setup_required: bool = False,
    ) -> None:
        self.preserved_regeneration_failures.append(
            (message, model_setup_required)
        )

    def show_route_recovery_pending(self, message: str) -> None:
        self.route_recovery_pending.append(message)

    def apply_grade(self, lesson_id: str, grade: str, feedback: str) -> None:
        self.applied.append((lesson_id, grade, feedback))
        if self.curriculum is None:
            return
        base, _, index_text = lesson_id.partition("#")
        detail = self.curriculum.details.get(base)
        if detail is None:
            return
        exercises = detail.exercises or ([detail.exercise] if detail.exercise else [])
        try:
            index = int(index_text or 0)
        except ValueError:
            index = 0
        if 0 <= index < len(exercises):
            exercises[index].grade = grade
            exercises[index].feedback = feedback

    def apply_generation_progress(self, event: dict) -> None:
        self.progress_events.append(event)

    def show_retry_capped(self, lesson_id: str, message: str) -> None:
        self.retry_capped.append((lesson_id, message))

    def show_retry_failed(self, lesson_id: str, message: str) -> None:
        self.retry_failures.append((lesson_id, message))

    def show_grade_failed(self, lesson_id: str, message: str) -> None:
        self.grade_failures.append((lesson_id, message))

    def show_teaching_save_failed(self, lesson_id: str, message: str) -> None:
        self.teaching_save_failures.append((lesson_id, message))

    def show_runtime_save_failed(self, lesson_id: str, message: str) -> None:
        self.runtime_save_failures.append((lesson_id, message))

    def show_progress_award(self, lesson_id: str, payload: dict) -> None:
        self.awards.append((lesson_id, payload))

    def set_daily_quest(self, progress: dict, *, animate: bool = False) -> None:
        self.daily_quests.append((dict(progress), animate))

    def set_game_states(self, states: list[dict]) -> None:
        self.game_states = states

    def update_game_state(self, lesson_id: str, state: dict) -> None:
        self.game_states = [dict(state)]

    def show_learning_event(self, event: str, message: str = "") -> None:
        self.learning_events.append((event, message))

    def clear_lesson_progress(self, lesson_id: str) -> None:
        self.cleared_lesson_progress.append(lesson_id)

    def show_quest_feedback(
        self,
        grade: str,
        *,
        correct_chain: int = 0,
        support_level: int = 0,
        repaired: bool = False,
    ) -> None:
        self.quest_feedback.append((grade, correct_chain, support_level, repaired))

    def show_lesson_model_required(self, lesson_id: str, message: str, **options) -> None:
        self.model_required.append((lesson_id, message))
        self.model_required_options.append(dict(options))

    def show_model_required(self, message: str, *, retry_enabled: bool = False) -> None:
        self.course_model_required.append((message, retry_enabled))

    def show_error(self, message: str) -> None:
        self.course_errors.append(message)

    def show_lesson_error(self, lesson_id: str, message: str, **options) -> None:
        self.lesson_errors.append((lesson_id, message))
        self.lesson_error_options.append(dict(options))

    def show_lesson(self, lesson_id: str) -> None:
        self.shown_lessons.append(lesson_id)

    def show_lesson_loading(self, lesson_id: str) -> None:
        self.loading_lessons.append(lesson_id)

    def refresh_lesson(self, lesson_id: str) -> None:
        pass

    def reject_lesson_completion(self, lesson_id: str, message: str) -> None:
        self.completion_rejections.append((lesson_id, message))

    def show_review_completed(self, lesson_id: str) -> None:
        self.review_completions.append(lesson_id)


class _DummyStatusLabel:
    def __init__(self) -> None:
        self.text = ""

    def setText(self, text: str) -> None:  # noqa: N802 - Qt-compatible test double
        self.text = text


class _DummyMainWindow:
    def __init__(self, home_widget) -> None:
        self._curriculum_view = _DummyCurriculumView()
        self._curriculum = None
        self._db = None
        self._project_id = None
        self._total_xp = 0
        self._home_widget = home_widget
        self._status_label = _DummyStatusLabel()
        self._current_lesson_id = "lesson-1"
        self._cfg = {
            "api_key": "sk-test",
            "model": "test/model",
            "provider": "relay",
            "api_base": _TEST_API_BASE,
            "remote_data_consent_version": CURRENT_REMOTE_DATA_CONSENT_VERSION,
            "remote_data_consent_scope": remote_data_scope(
                "relay",
                _TEST_API_BASE,
            ),
        }
        self._router = SimpleNamespace(
            config=SimpleNamespace(api_key="sk-test", model="test/model")
        )
        self._grade_workers = {}
        self._lesson_workers = {}
        self._curriculum_worker = None
        self._project_root = None
        self._concepts = []
        self._current_ctx = None
        self.shown_page = None

    def _show_page(self, page) -> None:
        self.shown_page = page


def test_show_curriculum_fully_reconciles_cached_model_evidence(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "project"
    project.mkdir()
    curriculum = Curriculum(
        project_id=91,
        project_path=str(project),
        generated_at="2026-07-29T00:00:00",
        outline_source="model",
        skeleton=[
            LessonSpec(
                id="final",
                title="用真实代码完成一次综合复盘",
                part=4,
            )
        ],
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 91
    mw._project_root = project
    mw._curriculum = curriculum
    calls: list[tuple[Curriculum, list[dict]]] = []
    saved: list[Curriculum] = []

    def reconcile(current: Curriculum, concepts: list[dict]) -> bool:
        calls.append((current, concepts))
        current.skeleton[0].title = "已按真实证据修复"
        return True

    monkeypatch.setattr(
        curriculum_planner,
        "reconcile_generated_curriculum_evidence",
        reconcile,
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", saved.append)

    CurriculumController(mw).show_curriculum()

    assert calls == [(curriculum, [])]
    assert saved == [curriculum]
    assert mw._curriculum_view.curriculum is curriculum
    assert curriculum.skeleton[0].title == "已按真实证据修复"


def test_teaching_handoff_is_durable_and_exposed_to_course_view(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-28T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="对象初始化")],
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="observing",
        micro_goal="找到变化位置",
    )

    CurriculumController(mw).on_lesson_teaching_completed("lesson-1")

    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None
    assert run["beat"] == "checkpoint_ready"
    assert len(mw._curriculum_view.game_states) == 1
    assert mw._curriculum_view.game_states[0]["lesson_id"] == "lesson-1"
    assert mw._curriculum_view.game_states[0]["beat"] == "checkpoint_ready"
    db.close()


def test_teaching_handoff_blocks_checkpoint_when_progress_cannot_be_saved(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="对象初始化")],
    )
    save_progress = db.upsert_learning_quest_run

    def fail_progress_write(**_kwargs) -> None:
        raise sqlite3.OperationalError("disk is unavailable")

    monkeypatch.setattr(db, "upsert_learning_quest_run", fail_progress_write)

    CurriculumController(mw).on_lesson_teaching_completed("lesson-1")

    assert mw._curriculum_view.teaching_save_failures == [
        (
            "lesson-1",
            "讲解仍保留在当前页面，但学习位置没有保存。"
            "请重试后再进入理解检查。",
        )
    ]
    assert mw._status_label.text == "学习位置保存失败 · 请重试保存并继续"
    assert db.get_learning_quest_run(project_id, "lesson-1") is None

    monkeypatch.setattr(db, "upsert_learning_quest_run", save_progress)
    CurriculumController(mw).on_lesson_teaching_completed("lesson-1")

    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None
    assert run["beat"] == "checkpoint_ready"
    db.close()


def test_entered_lesson_position_is_durable_without_unlocking_checkpoint(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-30T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="对象初始化")],
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="observing",
        micro_goal="找到变化位置",
    )

    controller = CurriculumController(mw)
    controller.on_lesson_story_entered("lesson-1")

    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None
    assert run["beat"] == "lesson_opened"
    assert run["checkpoint_index"] == 0
    assert mw._curriculum_view.game_states[0]["beat"] == "lesson_opened"

    controller.on_lesson_teaching_completed("lesson-1")
    controller.on_lesson_story_entered("lesson-1")
    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None
    assert run["beat"] == "checkpoint_ready"
    db.close()


def test_course_map_uses_local_project_outline_without_credentials(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import load_curriculum

    project = tmp_path / "demo"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    mw._project_id = 12
    mw._project_root = project
    mw._debt_label = _DummyStatusLabel()
    mw._concepts = [
        {"file_path": "src/main.py", "line": 1, "name": "main", "kind": "function_def"},
        {"file_path": "src/cli.py", "line": 6, "name": "Main", "kind": "call"},
        {"file_path": "src/service.py", "line": 8, "name": "Service", "kind": "class_def"},
    ]

    CurriculumController(mw).show_curriculum()

    assert mw.shown_page is mw._curriculum_view
    assert mw._curriculum is not None
    assert mw._curriculum.outline_source == "local"
    assert len(mw._curriculum.skeleton) >= 5
    assert mw._curriculum_view.curriculum is mw._curriculum
    assert mw._debt_label.text == "demo · 3 个概念"
    assert mw._curriculum_worker is None
    restored = load_curriculum(12)
    assert restored is not None
    assert restored.outline_source == "local"
    assert [item.title for item in restored.skeleton] == [
        item.title for item in mw._curriculum.skeleton
    ]


def test_local_course_map_stays_stable_when_project_index_changes(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController

    project = tmp_path / "demo"
    project.mkdir()
    first = _DummyMainWindow(home_widget=None)
    first._cfg["api_key"] = ""
    first._router.config.api_key = ""
    first._project_id = 15
    first._project_root = project
    first._concepts = [
        {
            "file_path": "src/main.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        },
        {
            "file_path": "src/service.py",
            "line": 8,
            "name": "Service",
            "kind": "class_def",
        },
    ]

    CurriculumController(first).show_curriculum()
    original_titles = [item.title for item in first._curriculum.skeleton]
    original_generated_at = first._curriculum.generated_at

    restarted = _DummyMainWindow(home_widget=None)
    restarted._cfg["api_key"] = ""
    restarted._router.config.api_key = ""
    restarted._project_id = 15
    restarted._project_root = project
    restarted._concepts = [
        {
            "file_path": "src/new.py",
            "line": 3,
            "name": "NewPath",
            "kind": "class_def",
        },
        *reversed(first._concepts),
    ]

    CurriculumController(restarted).show_curriculum()

    assert restarted._curriculum is not None
    assert restarted._curriculum.outline_source == "local"
    assert restarted._curriculum.generated_at == original_generated_at
    assert [item.title for item in restarted._curriculum.skeleton] == original_titles


def test_changed_course_evidence_rescans_before_rebuilding_route(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    save_curriculum(Curriculum(
        project_id=16,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="entry",
                title="程序从哪里开始运行",
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    ))
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 16
    mw._project_root = project
    imported: list[Path] = []
    mw._import_ctrl = SimpleNamespace(import_project=imported.append)
    cleared: list[int] = []
    mw._db = SimpleNamespace(clear_learning_route_state=cleared.append)
    controller = CurriculumController(mw)

    controller.show_curriculum()

    assert imported == [project]
    assert cleared == []
    assert curriculum_source_change_pending(16)
    assert "重新扫描项目并重建路线" in mw._curriculum_view.refreshing_messages[-1]
    assert mw._curriculum_view.generating_messages == []

    started: list[bool] = []
    controller.kick_off_skeleton_worker = lambda: started.append(True)
    controller.show_curriculum(source_scan_current=True)

    assert cleared == []
    assert started == [True]
    assert controller._pending_source_refresh_count == 1
    assert controller._pending_source_refresh_lessons is not None
    assert curriculum_source_change_pending(16)


def test_source_refresh_uses_local_evidence_without_waiting_for_model(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    save_curriculum(
        Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-25T00:00:00",
            skeleton=[
                LessonSpec(
                    id="old-entry",
                    title="程序从哪里开始运行",
                    concept_refs=["entry_point"],
                    user_code_refs=[CodeRef(file="main.py", lines=[1])],
                )
            ],
        )
    )
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._concepts = [
        {
            "file_path": "main.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        }
    ]
    imported: list[Path] = []
    mw._import_ctrl = SimpleNamespace(import_project=imported.append)
    controller = CurriculumController(mw)

    try:
        controller.show_curriculum()
        assert imported == [project]
        assert curriculum_source_change_pending(project_id)

        controller.show_curriculum(source_scan_current=True)

        assert mw._curriculum_worker is None
        assert mw._curriculum is not None
        assert mw._curriculum.outline_source == "local"
        assert not curriculum_source_change_pending(project_id)
        assert mw._status_label.text == (
            "项目代码已更新 · 课程地图已按本地证据刷新"
        )
        restored = load_curriculum(project_id, expected_project_path=project)
        assert restored is not None
        assert restored.outline_source == "local"
    finally:
        db.close()


def test_no_model_source_refresh_keeps_answer_until_new_detail_is_ready(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        curriculum_source_change_pending,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_lesson = LessonSpec(
        id="old-entry",
        title="程序从哪里开始运行",
        concept_refs=["entry_point"],
        user_code_refs=[CodeRef(file="main.py", lines=[1])],
        status="current",
    )
    save_curriculum(
        Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-25T00:00:00",
            skeleton=[old_lesson],
            details={
                "old-entry": LessonDetail(
                    exercises=[
                        Exercise(
                            checkpoint_role="understanding",
                            user_answer="先找到 main",
                            grade="partial",
                            feedback="还要说明调用顺序。",
                        )
                    ]
                )
            },
        )
    )
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    new_lesson = LessonSpec(
        id="new-entry",
        title="程序从哪里开始运行",
        concept_refs=["entry_point"],
        user_code_refs=[CodeRef(file="main.py", lines=[1])],
        status="current",
    )

    def build_local(project_id_arg, project_path, _concepts):
        return Curriculum(
            project_id=project_id_arg,
            project_path=project_path,
            generated_at="2026-07-25T01:00:00",
            outline_source="local",
            skeleton=[new_lesson],
        )

    monkeypatch.setattr(
        curriculum_planner,
        "build_local_curriculum_outline",
        build_local,
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._concepts = []
    mw._import_ctrl = SimpleNamespace(import_project=lambda _path: None)
    controller = CurriculumController(mw)

    try:
        controller.show_curriculum(source_scan_current=True)

        assert mw._curriculum is not None
        assert "new-entry" in mw._curriculum.recovery_activity
        assert not curriculum_source_change_pending(project_id)
        cached = load_curriculum(project_id, expected_project_path=project)
        assert cached is not None
        assert cached.recovery_activity["new-entry"][0]["exercise"][
            "user_answer"
        ] == "先找到 main"

        mw._current_lesson_id = "another-lesson"
        controller.on_lesson_detail_ok(
            "new-entry",
            LessonDetail(
                content_md="根据最新 main.py 生成的新课程。",
                exercises=[
                    Exercise(
                        intro="新检查点",
                        checkpoint_role="understanding",
                    )
                ],
            ),
        )

        restored = load_curriculum(project_id, expected_project_path=project)
        assert restored is not None
        exercise = restored.details["new-entry"].exercises[0]
        assert exercise.intro == "新检查点"
        assert exercise.user_answer == "先找到 main"
        assert exercise.grade == "partial"
        assert exercise.feedback == "还要说明调用顺序。"
        assert restored.recovery_activity == {}
    finally:
        db.close()


def test_model_failure_after_source_change_persists_local_route_for_restart(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        curriculum_source_change_pending,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    save_curriculum(
        Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-25T00:00:00",
            skeleton=[
                LessonSpec(
                    id="old-entry",
                    title="程序从哪里开始运行",
                    concept_refs=["entry_point"],
                    user_code_refs=[CodeRef(file="main.py", lines=[1])],
                    status="current",
                )
            ],
            details={
                "old-entry": LessonDetail(
                    exercises=[
                        Exercise(
                            checkpoint_role="understanding",
                            user_answer="先找到 main",
                            grade="partial",
                        )
                    ]
                )
            },
        )
    )
    source.write_text("def main():\n    return 2\n", encoding="utf-8")
    concepts = [
        {
            "file_path": "main.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        }
    ]

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._concepts = concepts
    mw._import_ctrl = SimpleNamespace(import_project=lambda _path: None)
    controller = CurriculumController(mw)
    controller.kick_off_skeleton_worker = lambda: None

    try:
        controller.show_curriculum(source_scan_current=True)
        assert curriculum_source_change_pending(project_id)

        controller.on_skeleton_err("LLM 没返回合法 JSON")

        assert mw._curriculum is not None
        assert mw._curriculum.outline_source == "local"
        assert not curriculum_source_change_pending(project_id)
        assert sum(
            len(entries)
            for entries in mw._curriculum.recovery_activity.values()
        ) == 1
        assert "已按最新本地代码生成" in mw._status_label.text

        restarted = _DummyMainWindow(home_widget=None)
        restarted._db = db
        restarted._project_id = project_id
        restarted._project_root = project
        restarted._concepts = concepts
        restarted._import_ctrl = SimpleNamespace(import_project=lambda _path: None)
        CurriculumController(restarted).show_curriculum()

        assert restarted._curriculum is not None
        assert restarted._curriculum.outline_source == "local"
        assert restarted._curriculum_view.curriculum is restarted._curriculum
        restored = load_curriculum(project_id, expected_project_path=project)
        assert restored is not None
        assert restored.outline_source == "local"
        assert sum(len(entries) for entries in restored.recovery_activity.values()) == 1
    finally:
        db.close()


def test_source_refresh_maps_only_semantically_matching_lessons() -> None:
    from debrief.app.curriculum_controller import _source_refresh_lesson_map
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    old_lessons = [
        LessonSpec(
            id="old-entry",
            title="从 Python 项目入口读懂执行顺序",
            part=1,
            concept_refs=["main"],
            user_code_refs=[CodeRef(file="main.py", lines=[1])],
        ),
        LessonSpec(
            id="old-async",
            title="理解异步任务",
            part=2,
            concept_refs=["asyncio"],
            user_code_refs=[CodeRef(file="worker.py", lines=[8])],
        ),
    ]
    new_lessons = [
        LessonSpec(
            id="new-entry",
            title="从 Python 项目入口读懂执行顺序",
            part=1,
            concept_refs=["main"],
            user_code_refs=[CodeRef(file="main.py", lines=[4])],
        ),
        LessonSpec(
            id="old-async",
            title="理解数据库事务",
            part=2,
            concept_refs=["transaction"],
            user_code_refs=[CodeRef(file="db.py", lines=[8])],
        ),
    ]

    assert _source_refresh_lesson_map(old_lessons, new_lessons) == {
        "old-entry": "new-entry",
    }


def test_source_refresh_maps_model_route_to_local_semantic_anchors() -> None:
    from debrief.app.curriculum_controller import _source_refresh_lesson_map
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    old_lessons = [
        LessonSpec(
            id="lesson-entry",
            title="程序从哪里开始运行",
            part=1,
            concept_refs=["entry_point"],
            user_code_refs=[CodeRef(file="main.py", lines=[14])],
        ),
        LessonSpec(
            id="lesson-state",
            title="变量如何保存项目状态",
            part=1,
            concept_refs=["variable"],
            user_code_refs=[CodeRef(file="main.py", lines=[8])],
        ),
        LessonSpec(
            id="lesson-route",
            title="从入口复盘完整执行路线",
            part=4,
            concept_refs=["control_flow"],
            user_code_refs=[CodeRef(file="main.py", lines=[14])],
        ),
    ]
    new_lessons = [
        LessonSpec(
            id="local-entry",
            title="从 Python 项目入口读懂执行顺序",
            part=1,
            concept_refs=["entry_point", "pathlib.Path"],
            user_code_refs=[CodeRef(file="main.py", lines=[5])],
        ),
        LessonSpec(
            id="local-route",
            title="用真实代码完成一次综合复盘",
            part=4,
            concept_refs=["control_flow", "ChatController"],
            user_code_refs=[CodeRef(file="src/chat_controller.py", lines=[31])],
        ),
    ]

    assert _source_refresh_lesson_map(old_lessons, new_lessons) == {
        "lesson-entry": "local-entry",
        "lesson-route": "local-route",
    }


def test_source_refresh_does_not_map_a_shared_file_without_concept_overlap() -> None:
    from debrief.app.curriculum_controller import _source_refresh_lesson_map
    from debrief.engine.curriculum_planner import CodeRef, LessonSpec

    assert _source_refresh_lesson_map(
        [
            LessonSpec(
                id="old-state",
                title="变量如何保存项目状态",
                part=1,
                concept_refs=["variable"],
                user_code_refs=[CodeRef(file="main.py", lines=[8])],
            )
        ],
        [
            LessonSpec(
                id="new-entry",
                title="从 Python 项目入口读懂执行顺序",
                part=1,
                concept_refs=["entry_point"],
                user_code_refs=[CodeRef(file="main.py", lines=[5])],
            )
        ],
    ) == {}


def test_source_refresh_reconciles_progress_after_new_route_is_saved(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        save_curriculum,
    )
    from debrief.engine.learning_progress import record_lesson_completed

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="old-entry",
                title="从 Python 项目入口读懂执行顺序",
                part=1,
                concept_refs=["main"],
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            ),
            LessonSpec(
                id="old-removed",
                title="已经消失的调用",
                part=2,
                concept_refs=["removed_call"],
                user_code_refs=[CodeRef(file="main.py", lines=[2])],
            ),
        ],
    )
    save_curriculum(old_curriculum)
    for lesson_id in ("old-entry", "old-removed"):
        db.upsert_learning_node_state(
            project_id=project_id,
            lesson_id=lesson_id,
            part=1,
            state="archived",
            checkpoint_index=2,
        )
        db.upsert_learning_quest_run(
            project_id=project_id,
            lesson_id=lesson_id,
            beat="lesson_complete",
            best_chain=3,
        )
    record_lesson_completed(
        db,
        project_id=project_id,
        lesson_id="old-entry",
        occurred_at="2026-07-23T09:05:00",
    )
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._import_ctrl = SimpleNamespace(import_project=lambda _root: None)
    controller = CurriculumController(mw)
    try:
        controller.show_curriculum()
        assert curriculum_source_change_pending(project_id)

        controller.kick_off_skeleton_worker = lambda: None
        controller.show_curriculum(source_scan_current=True)
        controller.on_skeleton_ok(Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-24T00:00:00",
            skeleton=[
                LessonSpec(
                    id="new-entry",
                    title="从 Python 项目入口读懂执行顺序",
                    part=1,
                    concept_refs=["main"],
                    user_code_refs=[CodeRef(file="main.py", lines=[1])],
                ),
                LessonSpec(
                    id="new-path",
                    title="新的执行分支",
                    part=2,
                    concept_refs=["new_path"],
                    user_code_refs=[CodeRef(file="main.py", lines=[2])],
                ),
            ],
        ))

        kept_node = db.get_learning_node_state(project_id, "new-entry")
        kept_run = db.get_learning_quest_run(project_id, "new-entry")
        assert kept_node is not None
        assert kept_node["state"] == "archived"
        assert kept_node["checkpoint_index"] == 2
        assert kept_run is not None
        assert kept_run["beat"] == "lesson_complete"
        assert kept_run["best_chain"] == 3
        assert mw._curriculum.skeleton[0].status == "completed"
        assert db.list_learning_events()[0]["lesson_id"] == "new-entry"
        assert record_lesson_completed(
            db,
            project_id=project_id,
            lesson_id="new-entry",
        ).xp == 0
        assert db.get_learning_progress()["total_xp"] == 30
        assert db.get_learning_node_state(project_id, "old-entry") is None
        assert db.get_learning_node_state(project_id, "old-removed") is None
        assert db.get_learning_quest_run(project_id, "old-removed") is None
        assert not curriculum_source_change_pending(project_id)
    finally:
        db.close()


def test_source_refresh_keeps_completed_lesson_due_for_review(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "demo"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_lesson = LessonSpec(
        id="old-entry",
        title="从 Python 项目入口读懂执行顺序",
        part=1,
        concept_refs=["main"],
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id=old_lesson.id,
        part=1,
        state="review_due",
        checkpoint_index=2,
        review_due_at="2026-07-29T08:00:00",
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    controller = CurriculumController(mw)
    controller._pending_source_refresh_lessons = [old_lesson]
    controller._pending_source_refresh_activity = {}
    controller._pending_source_refresh_reason = "source_changed"

    try:
        controller.on_skeleton_ok(Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-29T09:00:00",
            skeleton=[
                LessonSpec(
                    id="new-entry",
                    title="从 Python 项目入口读懂执行顺序",
                    part=1,
                    concept_refs=["main"],
                ),
            ],
        ))

        node = db.get_learning_node_state(project_id, "new-entry")
        assert node is not None
        assert node["state"] == "review_due"
        assert node["checkpoint_index"] == 2
        assert node["review_due_at"] == "2026-07-29T08:00:00"
        assert mw._curriculum.skeleton[0].status == "completed"
        assert mw._curriculum_view.game_states[0]["state"] == "review_due"
    finally:
        db.close()


def test_source_refresh_save_failure_leaves_old_progress_untouched(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "demo"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_lesson = LessonSpec(
        id="old-entry",
        title="从 Python 项目入口读懂执行顺序",
        part=1,
        concept_refs=["main"],
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id=old_lesson.id,
        part=1,
        state="archived",
        checkpoint_index=2,
    )
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id=old_lesson.id,
        beat="lesson_complete",
        best_chain=3,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    controller = CurriculumController(mw)
    controller._pending_source_refresh_lessons = [old_lesson]
    controller._pending_source_refresh_activity = {
        old_lesson.id: [{"kind": "answer", "text": "old answer"}],
    }
    controller._pending_source_refresh_reason = "source_changed"
    clear_calls: list[int] = []
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curr: False)
    monkeypatch.setattr(
        curriculum_planner,
        "clear_curriculum_source_change",
        lambda value: clear_calls.append(value),
    )

    try:
        controller.on_skeleton_ok(Curriculum(
            project_id=project_id,
            project_path=str(project),
            generated_at="2026-07-29T00:00:00",
            skeleton=[
                LessonSpec(
                    id="new-entry",
                    title="从 Python 项目入口读懂执行顺序",
                    part=1,
                    concept_refs=["main"],
                ),
            ],
        ))

        old_node = db.get_learning_node_state(project_id, "old-entry")
        old_run = db.get_learning_quest_run(project_id, "old-entry")
        assert old_node is not None
        assert old_node["state"] == "archived"
        assert old_run is not None
        assert old_run["beat"] == "lesson_complete"
        assert db.get_learning_node_state(project_id, "new-entry") is None
        assert db.get_learning_quest_run(project_id, "new-entry") is None
        assert controller._pending_source_refresh_lessons is not None
        assert controller._pending_source_refresh_reason == "source_changed"
        assert clear_calls == []
        assert "恢复记录尚未安全保存" in mw._status_label.text
    finally:
        db.close()


def test_fresh_generated_route_is_not_published_when_cache_write_fails(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 17
    mw._project_root = project
    candidate = Curriculum(
        project_id=17,
        project_path=str(project),
        generated_at="2026-07-31T09:00:00",
        skeleton=[LessonSpec(id="new-entry", title="未落盘的新路线")],
    )
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: False,
    )

    CurriculumController(mw).on_skeleton_ok(candidate)

    assert mw._curriculum is None
    assert mw._curriculum_view.curriculum is None
    assert mw._curriculum_view.course_errors == [
        "新课程地图已经生成，但没有安全写入磁盘。"
        "请检查磁盘空间或应用数据目录权限后重新生成。"
    ]
    assert mw._status_label.text == "课程地图未保存 · 尚未发布到学习路线"


def test_failed_route_publish_restores_existing_course(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "project"
    project.mkdir()
    old = Curriculum(
        project_id=18,
        project_path=str(project),
        generated_at="2026-07-31T08:00:00",
        skeleton=[LessonSpec(id="old-entry", title="仍可学习的原路线")],
    )
    candidate = Curriculum(
        project_id=18,
        project_path=str(project),
        generated_at="2026-07-31T09:00:00",
        skeleton=[LessonSpec(id="new-entry", title="未落盘的新路线")],
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 18
    mw._project_root = project
    mw._curriculum = old
    controller = CurriculumController(mw)
    controller._regeneration_fallback_curriculum = old
    assert save_curriculum(old)
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: False,
    )

    controller.on_skeleton_ok(candidate)

    assert mw._curriculum is old
    assert mw._curriculum_view.curriculum is old
    assert controller._regeneration_fallback_curriculum is old
    assert mw._curriculum_view.preserved_regeneration_failures == [(
        "新课程地图已经生成，但没有安全写入磁盘。"
        "请检查磁盘空间或应用数据目录权限后重新生成。\n"
        "原课程和学习进度仍然保留。",
        False,
    )]
    assert mw._status_label.text == "新课程未保存 · 原课程和学习进度已保留"
    restarted = load_curriculum(18, expected_project_path=project)
    assert restarted is not None
    assert restarted.skeleton[0].title == "仍可学习的原路线"


def test_fresh_local_route_is_not_published_when_cache_write_fails(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "project"
    project.mkdir()
    candidate = Curriculum(
        project_id=19,
        project_path=str(project),
        generated_at="2026-07-31T09:00:00",
        outline_source="local",
        skeleton=[LessonSpec(id="local-entry", title="未落盘的本地路线")],
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 19
    mw._project_root = project
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    monkeypatch.setattr(
        curriculum_planner,
        "build_local_curriculum_outline",
        lambda *_args, **_kwargs: candidate,
    )
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: False,
    )

    CurriculumController(mw).kick_off_skeleton_worker()

    assert mw._curriculum is None
    assert mw._curriculum_view.curriculum is None
    assert mw._curriculum_view.course_errors == [
        "新课程地图已经生成，但没有安全写入磁盘。"
        "请检查磁盘空间或应用数据目录权限后重新生成。"
    ]
    assert mw._status_label.text == "课程地图未保存 · 尚未发布到学习路线"


def test_source_refresh_retries_saved_route_migration_after_restart(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-29T08:00:00",
        skeleton=[
            LessonSpec(
                id="old-entry",
                title="从 Python 项目入口读懂执行顺序",
                part=1,
                concept_refs=["main"],
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    )
    assert save_curriculum(old_curriculum)
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="old-entry",
        part=1,
        state="archived",
        checkpoint_index=2,
    )
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id="old-entry",
        beat="lesson_complete",
        best_chain=3,
    )
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._concepts = []
    mw._import_ctrl = SimpleNamespace(import_project=lambda _path: None)
    controller = CurriculumController(mw)
    controller.kick_off_skeleton_worker = lambda: None
    controller.show_curriculum(source_scan_current=True)
    assert curriculum_source_change_pending(project_id)

    original_reconcile = db.reconcile_learning_route_state

    def fail_reconcile(_project_id, _mapping):
        raise OSError("simulated migration interruption")

    monkeypatch.setattr(db, "reconcile_learning_route_state", fail_reconcile)
    controller.on_skeleton_ok(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-29T09:00:00",
        skeleton=[
            LessonSpec(
                id="new-entry",
                title="从 Python 项目入口读懂执行顺序",
                part=1,
                concept_refs=["main"],
                user_code_refs=[CodeRef(file="main.py", lines=[1])],
            )
        ],
    ))
    assert curriculum_source_change_pending(project_id)
    assert db.get_learning_node_state(project_id, "old-entry") is not None
    assert db.get_learning_node_state(project_id, "new-entry") is None
    assert mw._curriculum is None
    assert mw._curriculum_view.route_recovery_pending == [
        "新课程地图已经安全保存，但原课程的作答、XP、掌握度和关卡位置"
        "还没有完整迁移。点击“继续恢复课程”会在本地重试，"
        "不会重新调用复盘模型。"
    ]
    assert mw._status_label.text == (
        "课程地图已保存 · 学习进度迁移待恢复 · 尚未发布"
    )

    monkeypatch.setattr(
        db,
        "reconcile_learning_route_state",
        original_reconcile,
    )
    restarted = _DummyMainWindow(home_widget=None)
    restarted._db = db
    restarted._project_id = project_id
    restarted._project_root = project
    restarted._concepts = []
    restarted._import_ctrl = SimpleNamespace(import_project=lambda _path: None)

    try:
        CurriculumController(restarted).show_curriculum()

        node = db.get_learning_node_state(project_id, "new-entry")
        run = db.get_learning_quest_run(project_id, "new-entry")
        assert node is not None
        assert node["state"] == "archived"
        assert node["checkpoint_index"] == 2
        assert run is not None
        assert run["beat"] == "lesson_complete"
        assert run["best_chain"] == 3
        assert restarted._curriculum.skeleton[0].status == "completed"
        assert db.get_learning_node_state(project_id, "old-entry") is None
        assert not curriculum_source_change_pending(project_id)
    finally:
        db.close()


def test_route_recovery_command_retries_migration_without_regenerating(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
    )

    project = tmp_path / "demo"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_lesson = LessonSpec(
        id="old-entry",
        title="从项目入口读懂执行顺序",
        concept_refs=["main"],
    )
    replacement = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-31T09:00:00",
        skeleton=[
            LessonSpec(
                id="new-entry",
                title="从项目入口读懂执行顺序",
                concept_refs=["main"],
            )
        ],
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="old-entry",
        part=1,
        state="archived",
        checkpoint_index=2,
    )
    db.upsert_learning_quest_run(
        project_id=project_id,
        lesson_id="old-entry",
        beat="lesson_complete",
        checkpoint_index=2,
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    controller = CurriculumController(mw)
    controller._pending_source_refresh_lessons = [old_lesson]
    controller._pending_source_refresh_activity = {}
    controller._pending_source_refresh_reason = "manual_regeneration"
    original_reconcile = db.reconcile_learning_route_state
    attempts = 0

    def fail_once(project_id_arg, mapping):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OSError("simulated migration interruption")
        return original_reconcile(project_id_arg, mapping)

    monkeypatch.setattr(db, "reconcile_learning_route_state", fail_once)
    generated: list[bool] = []
    controller.kick_off_skeleton_worker = lambda: generated.append(True)
    try:
        controller.on_skeleton_ok(replacement)

        assert mw._curriculum is None
        assert curriculum_source_change_pending(project_id)
        assert mw._curriculum_view.route_recovery_pending

        controller.regenerate_curriculum()

        assert attempts == 2
        assert generated == []
        assert mw._curriculum is not None
        assert mw._curriculum.skeleton[0].id == "new-entry"
        assert mw._curriculum.skeleton[0].status == "completed"
        assert mw._curriculum_view.curriculum is mw._curriculum
        assert db.get_learning_node_state(project_id, "old-entry") is None
        restored = db.get_learning_node_state(project_id, "new-entry")
        assert restored is not None and restored["state"] == "archived"
        assert not curriculum_source_change_pending(project_id)
        assert controller._regeneration_fallback_curriculum is None
    finally:
        db.close()


def test_manual_regeneration_retries_saved_route_migration_after_restart(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        read_curriculum_source_change,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), project.name)
    old_curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-29T08:00:00",
        skeleton=[
            LessonSpec(
                id="old-entry",
                title="从项目入口读懂执行顺序",
                concept_refs=["main"],
            )
        ],
    )
    assert save_curriculum(old_curriculum)
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="old-entry",
        part=1,
        state="archived",
        checkpoint_index=3,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._curriculum = old_curriculum
    controller = CurriculumController(mw)
    controller.kick_off_skeleton_worker = lambda: None
    controller.regenerate_curriculum()

    marker = read_curriculum_source_change(project_id)
    assert marker is not None
    assert marker["refresh_reason"] == "manual_regeneration"
    assert curriculum_source_change_pending(project_id)

    original_reconcile = db.reconcile_learning_route_state

    def fail_reconcile(_project_id, _mapping):
        raise OSError("simulated process interruption")

    monkeypatch.setattr(
        db,
        "reconcile_learning_route_state",
        fail_reconcile,
    )
    controller.on_skeleton_ok(Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-29T09:00:00",
        skeleton=[
            LessonSpec(
                id="new-entry",
                title="从项目入口读懂执行顺序",
                concept_refs=["main"],
            )
        ],
    ))
    assert db.get_learning_node_state(project_id, "old-entry") is not None
    assert curriculum_source_change_pending(project_id)

    monkeypatch.setattr(
        db,
        "reconcile_learning_route_state",
        original_reconcile,
    )
    restarted = _DummyMainWindow(home_widget=None)
    restarted._db = db
    restarted._project_id = project_id
    restarted._project_root = project

    try:
        CurriculumController(restarted).show_curriculum()

        node = db.get_learning_node_state(project_id, "new-entry")
        assert node is not None
        assert node["state"] == "archived"
        assert node["checkpoint_index"] == 3
        assert restarted._curriculum.skeleton[0].status == "completed"
        assert not curriculum_source_change_pending(project_id)
    finally:
        db.close()


def test_loaded_course_rechecks_referenced_source_when_reopened(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import (
        CodeRef,
        Curriculum,
        LessonSpec,
        curriculum_source_change_pending,
        save_curriculum,
    )

    project = tmp_path / "demo"
    project.mkdir()
    source = project / "main.py"
    source.write_text("def main():\n    return 1\n", encoding="utf-8")
    curriculum = Curriculum(
        project_id=17,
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

    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 17
    mw._project_root = project
    mw._curriculum = curriculum
    imported: list[Path] = []
    mw._import_ctrl = SimpleNamespace(import_project=imported.append)
    source.write_text("def main():\n    return 2\n", encoding="utf-8")

    CurriculumController(mw).show_curriculum()

    assert mw._curriculum is None
    assert imported == [project]
    assert curriculum_source_change_pending(17)
    assert "重新扫描项目并重建路线" in mw._curriculum_view.refreshing_messages[-1]
    assert mw._curriculum_view.generating_messages == []


def test_course_map_upgrades_cached_route_with_verified_entry_evidence(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "demo"
    project.mkdir()
    (project / "main.py").write_text(
        "if __name__ == '__main__':\n    print('ready')\n",
        encoding="utf-8",
    )
    curriculum_planner.save_curriculum(Curriculum(
        project_id=13,
        project_path=str(project),
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="程序从哪里开始运行",
            concept_refs=["entry_point"],
        )],
    ))
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 13
    mw._project_root = project

    CurriculumController(mw).show_curriculum()

    assert mw._curriculum is not None
    assert mw._curriculum.skeleton[0].user_code_refs[0].file == "main.py"
    assert mw._curriculum.skeleton[0].user_code_refs[0].lines == [1]
    restored = curriculum_planner.load_curriculum(13)
    assert restored is not None
    assert restored.skeleton[0].user_code_refs[0].file == "main.py"


def test_uncached_lesson_without_credentials_opens_model_recovery() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
    )
    controller = CurriculumController(mw)

    controller.on_lesson_open_requested("lesson-1")

    assert controller._pending_model_lesson_id == "lesson-1"
    assert len(mw._curriculum_view.model_required) == 1
    assert mw._curriculum_view.model_required[0][0] == "lesson-1"
    assert "自动回到这里继续" in mw._curriculum_view.model_required[0][1]
    assert getattr(mw, "_lesson_workers", {}) == {}


def test_keychain_recovery_names_api_key_instead_of_claiming_model_is_missing() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class RecoveryConfig(dict):
        def api_key_recovery_message(self) -> str:
            return (
                "旧版安全槽位无法由当前版本读取。模型和 API Base 已保留；"
                "请最后重新输入一次 API Key。"
            )

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg = RecoveryConfig(mw._cfg)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
    )

    CurriculumController(mw).on_lesson_open_requested("lesson-1")

    lesson_id, message = mw._curriculum_view.model_required[-1]
    assert lesson_id == "lesson-1"
    assert "模型和 API Base 已保留" in message
    assert "重新验证 API Key 后" in message
    assert mw._curriculum_view.model_required_options[-1] == {
        "title": "API Key 需要重新验证",
        "action_text": "重新验证 API Key",
        "progress_text": "等待 API Key",
    }
    assert mw._status_label.text == "当前关卡未生成 · 等待重新验证 API Key"


def test_cached_lesson_without_credentials_saves_answer_and_defers_grade(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    exercise = Exercise(code="print(42)")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    controller = CurriculumController(mw)

    controller.on_exercise_submitted("lesson-1#0", "42")

    assert exercise.user_answer == "42"
    assert controller._pending_model_submission == ("lesson-1#0", "42")
    assert mw._grade_workers == {}
    assert mw._curriculum_view.model_required == [
        ("lesson-1", "当前答案已经保存。选择复盘模型后，debrief 会自动继续判分。")
    ]


def test_wrong_grade_waits_for_its_runtime_receipt_before_retry(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        user_answer="3",
        grade="wrong",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-17T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0")
    controller._maybe_kick_retry("lesson-1#0")

    assert controller._pending_runtime_retry_keys == {"lesson-1#0"}
    assert controller._retry_workers == {}

    resumed: list[str] = []
    controller._maybe_kick_retry = resumed.append
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9
    )

    assert resumed == ["lesson-1#0"]
    assert controller._pending_runtime_retry_keys == set()
    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_elapsed_ms == 9


def test_runtime_start_cache_failure_invalidates_attempt_before_receipt(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        grade="correct",
        runtime_status="passed",
        runtime_stdout="4",
        runtime_exit_code=0,
        runtime_elapsed_ms=8,
        runtime_started_at="2026-07-30T12:00:00.000000",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )

    def fail_runtime_start(_curriculum) -> None:
        raise sqlite3.OperationalError("disk is unavailable")

    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        fail_runtime_start,
    )
    attempts: list[tuple] = []
    mw._on_exercise_finished = lambda *args, **_kwargs: attempts.append(args)
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "failed-start")

    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_error == ""
    assert exercise.runtime_exit_code == 0
    assert exercise.runtime_elapsed_ms == 8
    assert exercise.runtime_started_at == "2026-07-30T12:00:00.000000"
    assert "lesson-1#0" not in controller._runtime_project_tokens
    assert mw._curriculum_view.runtime_save_failures == [
        (
            "lesson-1#0",
            "运行验证尚未开始：运行状态没有安全保存。请重新运行验证。",
        )
    ]

    controller.on_exercise_runtime_recorded(
        "lesson-1#0",
        "print(4)",
        "4\n",
        "",
        0,
        9,
        "failed-start",
    )

    assert attempts == []
    assert exercise.runtime_status == "passed"


def test_runtime_receipt_from_previous_project_is_discarded(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 1
    mw._project_id = 1
    mw._project_root = Path("/tmp/first-project")
    old_exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path=str(mw._project_root),
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[old_exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    attempts = []
    mw._on_exercise_finished = lambda *args, **_kwargs: attempts.append(args)
    controller = CurriculumController(mw)
    controller.on_exercise_runtime_started("lesson-1#0")

    new_exercise = Exercise(code="print(4)", expected_output="4")
    mw._project_epoch = 2
    mw._project_id = 2
    mw._project_root = Path("/tmp/second-project")
    mw._curriculum = Curriculum(
        project_id=2,
        project_path=str(mw._project_root),
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[new_exercise])},
    )

    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9
    )

    assert new_exercise.runtime_status == ""
    assert attempts == []


def test_runtime_receipt_from_previous_course_route_is_discarded(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 1
    mw._project_id = 1
    mw._project_root = Path("/tmp/project")
    old_exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path=str(mw._project_root),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="旧路线")],
        details={"lesson-1": LessonDetail(exercises=[old_exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    attempts = []
    mw._on_exercise_finished = lambda *args, **_kwargs: attempts.append(args)
    controller = CurriculumController(mw)
    controller.on_exercise_runtime_started("lesson-1#0", "old-route-run")

    controller._curriculum_epoch += 1
    new_exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path=str(mw._project_root),
        generated_at="2026-07-23T00:01:00",
        skeleton=[LessonSpec(id="lesson-1", title="新路线")],
        details={"lesson-1": LessonDetail(exercises=[new_exercise])},
    )

    controller.on_exercise_runtime_recorded(
        "lesson-1#0",
        "print(4)",
        "4\n",
        "",
        0,
        9,
        "old-route-run",
    )

    assert new_exercise.runtime_status == ""
    assert attempts == []
    assert "lesson-1#0" not in controller._runtime_project_tokens


def test_stale_runtime_instance_cannot_consume_current_lesson_receipt(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    attempts: list[tuple] = []
    mw._on_exercise_finished = lambda *args, **_kwargs: attempts.append(args)
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "old-run")
    controller.on_exercise_runtime_started("lesson-1#0", "current-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "old\n", "", 0, 7, "old-run"
    )

    assert exercise.runtime_status == "running"
    assert attempts == []
    assert controller._runtime_project_tokens["lesson-1#0"][0] == "current-run"

    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9, "current-run"
    )

    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert attempts == [("print(4)", "4\n", "", 0, 9, "lesson-1#0")]
    assert "lesson-1#0" not in controller._runtime_project_tokens


def test_runtime_receipt_keeps_its_starting_code_location(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )
    from debrief.util.line_context import LineContext

    mw = _DummyMainWindow(home_widget=None)
    mw._current_ctx = LineContext("src/first.py", 7, "print(4)")
    exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: None)
    attempts: list[tuple[tuple, dict]] = []
    mw._on_exercise_finished = (
        lambda *args, **kwargs: attempts.append((args, kwargs)) or True
    )
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "location-run")
    mw._current_ctx = LineContext("src/second.py", 19, "print(5)")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9, "location-run"
    )

    assert attempts == [
        (
            ("print(4)", "4\n", "", 0, 9, "lesson-1#0"),
            {"file_path": "src/first.py", "line": 7},
        )
    ]


def test_runtime_receipt_database_failure_blocks_progress_and_requires_rerun(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        grade="correct",
        runtime_status="running",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-24T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    saved_statuses: list[str] = []
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: saved_statuses.append(exercise.runtime_status),
    )
    mw._on_exercise_finished = lambda *_args, **_kwargs: False
    controller = CurriculumController(mw)
    progress: list[str] = []
    controller._record_grade_progress = (
        lambda lesson_key, *_args, **_kwargs: progress.append(lesson_key)
    )
    game_states: list[str] = []
    controller._persist_game_state = (
        lambda _lesson_key, state, **_kwargs: game_states.append(state) or True
    )

    controller.on_exercise_runtime_started("lesson-1#0", "receipt-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0",
        "print(4)",
        "4\n",
        "",
        0,
        9,
        "receipt-run",
    )

    assert exercise.runtime_status == "interrupted"
    assert exercise.runtime_exit_code is None
    assert "没有安全保存" in exercise.runtime_error
    assert progress == []
    assert game_states == ["validating"]
    assert mw._curriculum_view.runtime_save_failures == [
        (
            "lesson-1#0",
            "代码已经运行，但运行回执没有安全保存。本关不会计入进度，请重新运行验证。",
        )
    ]
    assert saved_statuses[-1] == "interrupted"
    assert "lesson-1#0" not in controller._runtime_project_tokens


def test_runtime_course_cache_failure_blocks_progress_after_database_receipt(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        grade="correct",
        runtime_status="running",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-24T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )

    def save_curriculum(_curriculum) -> bool | None:
        if exercise.runtime_status == "passed":
            return False
        return None

    monkeypatch.setattr(curriculum_planner, "save_curriculum", save_curriculum)
    persisted: list[tuple] = []
    mw._on_exercise_finished = (
        lambda *args, **_kwargs: persisted.append(args) or True
    )
    controller = CurriculumController(mw)
    progress: list[str] = []
    controller._record_grade_progress = (
        lambda lesson_key, *_args, **_kwargs: progress.append(lesson_key)
    )
    game_states: list[str] = []
    controller._persist_game_state = (
        lambda _lesson_key, state, **_kwargs: game_states.append(state) or True
    )

    controller.on_exercise_runtime_started("lesson-1#0", "cache-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0",
        "print(4)",
        "4\n",
        "",
        0,
        9,
        "cache-run",
    )

    assert persisted == [
        ("print(4)", "4\n", "", 0, 9, "lesson-1#0")
    ]
    assert exercise.runtime_status == "interrupted"
    assert exercise.runtime_exit_code is None
    assert "课程状态没有完整保存" in exercise.runtime_error
    assert progress == []
    assert game_states == ["validating"]
    assert mw._curriculum_view.runtime_save_failures == [
        (
            "lesson-1#0",
            "代码已经运行，数据库回执也已保留，但课程状态没有完整保存。"
            "本关不会计入进度，请重新运行验证。",
        )
    ]
    assert "lesson-1#0" not in controller._runtime_project_tokens


def test_interrupted_runtime_recovers_exact_success_receipt(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project("/project", "project")
    db.record_exercise_attempt(
        None,
        "print(4)",
        "4\n",
        "",
        0,
        9,
        project_id=project_id,
        lesson_id="lesson-1#0",
    )
    exercise = Exercise(
        code="print(4)",
        grade="correct",
        runtime_status="interrupted",
        runtime_started_at="2000-01-01T00:00:00",
        runtime_previous_evidence={
            "status": "failed",
            "stdout": "",
            "error": "旧运行失败",
            "exit_code": 1,
            "elapsed_ms": 7,
            "started_at": "2026-07-30T12:00:00.000000",
        },
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path="/project",
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    saved: list[str] = []
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: saved.append(exercise.runtime_status),
    )

    try:
        CurriculumController(mw)._reconcile_runtime_receipts()
    finally:
        db.close()

    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_exit_code == 0
    assert exercise.runtime_previous_evidence == {}
    assert saved == ["passed"]


@pytest.mark.parametrize(
    ("stderr", "exit_code", "elapsed_ms", "expected_status", "expected_error"),
    [
        (
            "Traceback (most recent call last):\nNameError: missing",
            1,
            12,
            "failed",
            "NameError: missing",
        ),
        ("运行超时", -1, 5000, "timeout", "运行超时"),
        ("安全策略已拦截", 126, 7, "blocked", "安全策略已拦截"),
    ],
)
def test_interrupted_runtime_recovers_exact_non_success_receipt(
    monkeypatch,
    tmp_path,
    stderr,
    exit_code,
    elapsed_ms,
    expected_status,
    expected_error,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project("/project", "project")
    db.record_exercise_attempt(
        None,
        "print(missing)",
        "",
        stderr,
        exit_code,
        elapsed_ms,
        project_id=project_id,
        lesson_id="lesson-1#0",
    )
    exercise = Exercise(
        code="print(missing)",
        grade="correct",
        runtime_status="interrupted",
        runtime_started_at="2000-01-01T00:00:00",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path="/project",
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    saved: list[str] = []
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: saved.append(exercise.runtime_status),
    )

    try:
        CurriculumController(mw)._reconcile_runtime_receipts()
    finally:
        db.close()

    assert exercise.runtime_status == expected_status
    assert exercise.runtime_error == expected_error
    assert exercise.runtime_exit_code == exit_code
    assert exercise.runtime_elapsed_ms == elapsed_ms
    assert saved == [expected_status]


def test_interrupted_runtime_does_not_reuse_receipt_from_an_older_run(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project("/project", "project")
    db.record_exercise_attempt(
        None,
        "print(4)",
        "4\n",
        "",
        0,
        9,
        project_id=project_id,
        lesson_id="lesson-1#0",
    )
    exercise = Exercise(
        code="print(4)",
        grade="correct",
        runtime_status="interrupted",
        runtime_started_at="2099-01-01T00:00:00",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path="/project",
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: None,
    )

    try:
        CurriculumController(mw)._reconcile_runtime_receipts()
    finally:
        db.close()

    assert exercise.runtime_status == "interrupted"
    assert exercise.runtime_exit_code is None


def test_invalidated_runtime_instance_is_discarded(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        runtime_status="passed",
        runtime_stdout="4",
        runtime_exit_code=0,
        runtime_elapsed_ms=8,
        runtime_started_at="2026-07-30T12:00:00.000000",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    attempts: list[tuple] = []
    mw._on_exercise_finished = lambda *args, **_kwargs: attempts.append(args)
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "retired-run")
    controller.on_exercise_runtime_invalidated("lesson-1#0", "retired-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9, "retired-run"
    )

    assert exercise.runtime_status == "passed"
    assert exercise.runtime_stdout == "4"
    assert exercise.runtime_exit_code == 0
    assert exercise.runtime_elapsed_ms == 8
    assert exercise.runtime_started_at == "2026-07-30T12:00:00.000000"
    assert attempts == []
    assert "lesson-1#0" not in controller._runtime_project_tokens
    assert "lesson-1#0" not in controller._runtime_evidence_snapshots


def test_only_current_runtime_can_restore_pre_run_evidence(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        runtime_status="failed",
        runtime_error="旧运行失败",
        runtime_exit_code=1,
        runtime_elapsed_ms=7,
        runtime_started_at="2026-07-30T12:00:00.000000",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        lambda _curriculum: True,
    )
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "old-run")
    controller.on_exercise_runtime_started("lesson-1#0", "current-run")
    controller.on_exercise_runtime_invalidated("lesson-1#0", "old-run")

    assert exercise.runtime_status == "running"
    assert controller._runtime_project_tokens["lesson-1#0"][0] == "current-run"

    controller.on_exercise_runtime_invalidated("lesson-1#0", "current-run")

    assert exercise.runtime_status == "failed"
    assert exercise.runtime_error == "旧运行失败"
    assert exercise.runtime_exit_code == 1
    assert exercise.runtime_elapsed_ms == 7
    assert exercise.runtime_started_at == "2026-07-30T12:00:00.000000"
    assert "lesson-1#0" not in controller._runtime_evidence_snapshots


def test_invalidated_runtime_restores_previous_receipt_after_restart(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "project"
    project.mkdir()
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        runtime_status="passed",
        runtime_stdout="4",
        runtime_exit_code=0,
        runtime_elapsed_ms=8,
        runtime_started_at="2026-07-30T12:00:00.000000",
    )
    curriculum = Curriculum(
        project_id=99001,
        project_path=str(project),
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    assert save_curriculum(curriculum)
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = curriculum
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "cancelled-run")
    controller.on_exercise_runtime_invalidated("lesson-1#0", "cancelled-run")

    restored = load_curriculum(
        99001,
        expected_project_path=project,
    )

    assert restored is not None
    restored_exercise = restored.details["lesson-1"].exercises[0]
    assert restored_exercise.runtime_status == "passed"
    assert restored_exercise.runtime_stdout == "4"
    assert restored_exercise.runtime_exit_code == 0
    assert restored_exercise.runtime_elapsed_ms == 8
    assert (
        restored_exercise.runtime_started_at
        == "2026-07-30T12:00:00.000000"
    )


def test_interrupted_runtime_without_new_receipt_restores_previous_receipt(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(project), "project")
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        runtime_status="passed",
        runtime_stdout="4",
        runtime_exit_code=0,
        runtime_elapsed_ms=8,
        runtime_started_at="2026-07-30T12:00:00.000000",
    )
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    assert save_curriculum(curriculum)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._curriculum = curriculum

    try:
        CurriculumController(mw).on_exercise_runtime_started(
            "lesson-1#0",
            "crashed-run",
        )
        interrupted = load_curriculum(
            project_id,
            expected_project_path=project,
        )
        assert interrupted is not None
        interrupted_exercise = interrupted.details["lesson-1"].exercises[0]
        assert interrupted_exercise.runtime_status == "interrupted"
        assert interrupted_exercise.runtime_previous_evidence["status"] == "passed"

        restarted = _DummyMainWindow(home_widget=None)
        restarted._db = db
        restarted._project_id = project_id
        restarted._project_root = project
        restarted._curriculum = interrupted
        CurriculumController(restarted)._reconcile_runtime_receipts()

        restored = load_curriculum(
            project_id,
            expected_project_path=project,
        )
    finally:
        db.close()

    assert restored is not None
    restored_exercise = restored.details["lesson-1"].exercises[0]
    assert restored_exercise.runtime_status == "passed"
    assert restored_exercise.runtime_stdout == "4"
    assert restored_exercise.runtime_exit_code == 0
    assert restored_exercise.runtime_elapsed_ms == 8
    assert (
        restored_exercise.runtime_started_at
        == "2026-07-30T12:00:00.000000"
    )
    assert restored_exercise.runtime_previous_evidence == {}


def test_runtime_invalidation_cache_failure_does_not_escape_signal_slot(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(code="print(4)", expected_output="4")
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    calls = 0

    def save_curriculum(_curriculum) -> bool:
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("disk is unavailable")
        return True

    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        save_curriculum,
    )
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "cancelled-run")
    controller.on_exercise_runtime_invalidated("lesson-1#0", "cancelled-run")

    assert calls == 2
    assert exercise.runtime_status == ""
    assert exercise.runtime_started_at == ""
    assert "lesson-1#0" not in controller._runtime_project_tokens
    assert "lesson-1#0" not in controller._runtime_evidence_snapshots


def test_correct_grade_waits_for_runtime_before_mastery_and_verified_state(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="print(4)",
        expected_output="4",
        grade="correct",
        runtime_status="running",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    controller = CurriculumController(mw)
    mastery: list[str] = []
    states: list[str] = []
    controller._advance_lesson_mastery = (
        lambda lesson_key, **_kwargs: mastery.append(lesson_key) or True
    )
    controller._persist_game_state = (
        lambda _lesson_key, state, **_kwargs: states.append(state) or True
    )

    controller.on_exercise_runtime_started("lesson-1#0", "failed-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "", "timeout", -1, 5000, "failed-run"
    )

    assert mastery == []
    assert states == ["validating"]

    controller.on_exercise_runtime_started("lesson-1#0", "passed-run")
    controller.on_exercise_runtime_recorded(
        "lesson-1#0", "print(4)", "4\n", "", 0, 9, "passed-run"
    )

    assert mastery == ["lesson-1#0"]
    assert states == ["validating", "verified"]


def test_correct_blocked_checkpoint_generates_runtime_repair_without_mistake(
    monkeypatch,
) -> None:
    from debrief.app import workers
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    created: list[tuple[str, int]] = []

    class _Signal:
        def connect(self, _callback) -> None:
            pass

    class _RetryWorker:
        def __init__(self, _router, lesson_key, *_args, retry_level: int, **_kwargs):
            created.append((lesson_key, retry_level))
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def start(self) -> None:
            pass

    monkeypatch.setattr(workers, "ExerciseRetryWorker", _RetryWorker)
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: True)
    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(
        code="import threading\nprint(threading.Lock())",
        expected_output="锁对象",
    )
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-28T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="锁状态")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    controller = CurriculumController(mw)

    controller.on_exercise_runtime_started("lesson-1#0", "blocked-run")
    controller.on_grade_ok("lesson-1#0", "correct", "判断正确")
    assert created == []

    controller.on_exercise_runtime_recorded(
        "lesson-1#0",
        exercise.code,
        "",
        "练习沙箱拦截: threading",
        126,
        0,
        "blocked-run",
    )

    assert exercise.runtime_status == "blocked"
    assert created == [("lesson-1#0", 1)]
    assert controller._retry_count == {}


def test_correct_python_grade_awards_progress_only_after_runtime_pass(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project = tmp_path / "project"
    project.mkdir()
    project_id = db.upsert_project(str(project), "project")
    exercise = Exercise(
        type="predict_output",
        language="Python",
        code="print(4)",
        expected_output="4",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="输出")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    try:
        controller.on_exercise_runtime_started("lesson-1#0", "failed-run")
        controller.on_grade_ok("lesson-1#0", "correct", "预测正确")

        assert db.list_learning_events() == []
        assert mw._total_xp == 0
        assert mw._curriculum_view.awards == []
        assert mw._curriculum_view.daily_quests == []
        assert "本地代码验证通过后" in mw._status_label.text
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert run is None or run["beat"] != "checkpoint_clear"

        controller.on_exercise_runtime_recorded(
            "lesson-1#0",
            "print(4)",
            "",
            "timeout",
            -1,
            5000,
            "failed-run",
        )
        controller._reconcile_cached_grade_progress()

        assert db.list_learning_events() == []
        assert mw._total_xp == 0
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert run is None or run["beat"] != "checkpoint_clear"

        controller.on_exercise_runtime_started("lesson-1#0", "passed-run")
        controller.on_exercise_runtime_recorded(
            "lesson-1#0",
            "print(4)",
            "4\n",
            "",
            0,
            9,
            "passed-run",
        )

        assert len(db.list_learning_events()) == 1
        assert mw._total_xp == 10
        assert mw._curriculum_view.awards[-1][1]["xp"] == 10
        assert mw._curriculum_view.daily_quests[-1][0]["done"] is True
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert run is not None
        assert run["beat"] == "checkpoint_clear"
        assert run["correct_chain"] == 1
        persisted = load_curriculum(
            project_id,
            expected_project_path=project,
        )
        assert persisted is not None
        persisted_exercise = persisted.details["lesson-1"].exercises[0]
        assert persisted_exercise.runtime_status == "passed"
        assert persisted_exercise.runtime_previous_evidence == {}
    finally:
        db.close()


def test_saved_answer_resumes_after_controller_restart(monkeypatch, tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")

    def curriculum_with_answer(answer: str = "") -> Curriculum:
        return Curriculum(
            project_id=project_id,
            project_path=str(tmp_path / "project"),
            generated_at="2026-07-17T00:00:00",
            skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
            details={"lesson-1": LessonDetail(exercises=[Exercise(user_answer=answer)])},
        )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    first = _DummyMainWindow(home_widget=None)
    first._db = db
    first._project_id = project_id
    first._curriculum = curriculum_with_answer()
    first._cfg["api_key"] = ""
    first._router.config.api_key = ""
    CurriculumController(first).on_exercise_submitted("lesson-1#0", "42")

    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None and run["beat"] == "waiting_model_grade"
    assert run["checkpoint_index"] == 1
    assert first._status_label.text == "当前答案已保存 · 等待选择复盘模型"

    restarted = _DummyMainWindow(home_widget=None)
    restarted._db = db
    restarted._project_id = project_id
    restarted._project_root = tmp_path / "project"
    restarted._curriculum = curriculum_with_answer("42")
    restarted._cfg["api_key"] = ""
    restarted._router.config.api_key = ""
    controller = CurriculumController(restarted)
    controller.show_curriculum()

    assert controller._pending_model_submission == ("lesson-1#0", "42")
    assert restarted._curriculum_view.model_required == [
        ("lesson-1", "当前答案已经保存。选择复盘模型后，debrief 会自动继续判分。")
    ]
    assert restarted._status_label.text == "当前答案已保存 · 等待选择复盘模型"

    resumed: list[tuple[str, str]] = []
    restarted._cfg["api_key"] = "sk-restored"
    restarted._router.config.api_key = "sk-restored"
    controller.on_exercise_submitted = lambda key, answer: resumed.append((key, answer))
    controller.resume_after_model_setup()

    assert resumed == [("lesson-1#0", "42")]
    db.close()


def test_every_saved_answer_resumes_after_controller_restart(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-17T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="异步入口"),
            LessonSpec(id="lesson-2", title="状态流转"),
        ],
        details={
            "lesson-1": LessonDetail(exercises=[Exercise(user_answer="42")]),
            "lesson-2": LessonDetail(exercises=[Exercise(user_answer="24")]),
        },
    )
    monkeypatch.setattr(
        curriculum_planner,
        "load_curriculum",
        lambda _project_id, **_kwargs: curriculum,
    )
    for lesson_id in ("lesson-1", "lesson-2"):
        db.upsert_learning_quest_run(
            project_id=project_id,
            lesson_id=lesson_id,
            beat="waiting_model_grade",
            checkpoint_index=1,
        )

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = tmp_path / "project"
    mw._cfg["api_key"] = "sk-restored"
    mw._router.config.api_key = "sk-restored"
    controller = CurriculumController(mw)
    resumed: list[tuple[str, str]] = []
    controller.on_exercise_submitted = lambda key, answer: resumed.append((key, answer))

    controller.show_curriculum()

    assert resumed == [
        ("lesson-1#0", "42"),
        ("lesson-2#0", "24"),
    ]
    assert mw._curriculum_view.shown_lessons == ["lesson-1"]
    assert controller._pending_model_submissions == {}
    db.close()


def test_model_setup_resumes_pending_grade_before_reopening_lesson() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={"lesson-1": LessonDetail()},
    )
    controller = CurriculumController(mw)
    controller._pending_model_lesson_id = "lesson-1"
    controller._pending_model_submission = ("lesson-1#0", "42")
    resumed: list[tuple[str, str]] = []
    controller.on_exercise_submitted = lambda key, answer: resumed.append((key, answer))

    controller.resume_after_model_setup()

    assert resumed == [("lesson-1#0", "42")]
    assert mw._curriculum_view.shown_lessons == ["lesson-1"]
    assert controller._pending_model_submission is None
    assert controller._pending_model_lesson_id is None


def test_model_setup_resumes_every_pending_grade_in_order() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="异步入口"),
            LessonSpec(id="lesson-2", title="状态流转"),
        ],
        details={
            "lesson-1": LessonDetail(),
            "lesson-2": LessonDetail(),
        },
    )
    controller = CurriculumController(mw)
    controller._pending_model_lesson_id = "lesson-1"
    controller._remember_pending_model_submission("lesson-1#0", "42")
    controller._remember_pending_model_submission("lesson-2#1", "24")
    resumed: list[tuple[str, str]] = []
    controller.on_exercise_submitted = lambda key, answer: resumed.append((key, answer))

    controller.resume_after_model_setup()

    assert resumed == [
        ("lesson-1#0", "42"),
        ("lesson-2#1", "24"),
    ]
    assert mw._curriculum_view.shown_lessons == ["lesson-1"]
    assert controller._pending_model_submission is None
    assert controller._pending_model_submissions == {}
    assert controller._pending_model_lesson_id is None


def test_skeleton_model_error_resumes_after_model_setup() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller.on_skeleton_err("401 invalid API key", "authentication")

    assert controller._pending_model_skeleton
    assert mw._curriculum_view.course_model_required == [
        (
            "复盘路线生成失败: 401 invalid API key\n"
            "当前项目证据已经保留，重新生成即可从这里继续。",
            True,
        )
    ]

    resumed: list[bool] = []
    controller.kick_off_skeleton_worker = lambda: resumed.append(True)
    controller.resume_after_model_setup()

    assert resumed == [True]
    assert not controller._pending_model_skeleton


def test_transient_skeleton_error_recovers_with_local_project_route(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import load_curriculum

    project = tmp_path / "project"
    project.mkdir()
    (project / "main.py").write_text(
        "def main():\n    return 1\n",
        encoding="utf-8",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 27
    mw._project_root = project
    mw._concepts = [
        {
            "file_path": "main.py",
            "line": 1,
            "name": "main",
            "kind": "function_def",
        }
    ]
    controller = CurriculumController(mw)

    controller.on_skeleton_err("模型连接暂时不可用", "connection")

    assert not controller._pending_model_skeleton
    assert mw._curriculum_view.course_model_required == []
    assert mw._curriculum_view.course_errors == []
    assert mw._curriculum is not None
    assert mw._curriculum.outline_source == "local"
    assert mw._curriculum_view.curriculum is mw._curriculum
    assert "已从本地项目证据生成课程地图" in mw._status_label.text
    restored = load_curriculum(27, expected_project_path=project)
    assert restored is not None
    assert restored.outline_source == "local"


def test_model_setup_resumes_pending_retry() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={"lesson-1": LessonDetail()},
    )
    controller = CurriculumController(mw)
    controller._pending_model_lesson_id = "lesson-1"
    controller._pending_model_retry_key = "lesson-1#0"
    resumed: list[str] = []
    controller._maybe_kick_retry = resumed.append

    controller.resume_after_model_setup()

    assert resumed == ["lesson-1#0"]
    assert mw._curriculum_view.shown_lessons == ["lesson-1"]
    assert controller._pending_model_retry_key is None
    assert controller._pending_model_lesson_id is None


def test_router_supplied_credentials_enable_model_work() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = "keychain-or-environment-key"

    assert CurriculumController(mw)._has_model_credentials()


def test_api_key_without_a_selected_model_waits_for_model_setup() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["model"] = ""
    mw._router.config.model = ""

    assert not CurriculumController(mw)._has_model_credentials()


def test_retry_without_credentials_waits_for_model_setup() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="wrong")])},
    )
    controller = CurriculumController(mw)

    controller._maybe_kick_retry("lesson-1#0")

    assert controller._pending_model_retry_key == "lesson-1#0"
    assert controller._retry_workers == {}
    assert mw._curriculum_view.model_required == [
        (
            "lesson-1",
            "错题证据已经保存。选择复盘模型后，debrief 会自动生成下一道修复题。",
        )
    ]


def test_model_setup_resumes_pending_lesson() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = "sk-test"
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
    )
    controller = CurriculumController(mw)
    controller._pending_model_lesson_id = "lesson-1"
    resumed: list[tuple[str, bool]] = []
    controller.kick_lesson_detail = lambda lesson_id, *, prefetch: resumed.append((lesson_id, prefetch))
    controller.prefetch_ahead = lambda *args, **kwargs: None

    controller.resume_after_model_setup()

    assert resumed == [("lesson-1", False)]
    assert mw._curriculum_view.loading_lessons == ["lesson-1"]
    assert controller._pending_model_lesson_id is None


def test_curriculum_grade_keeps_reward_visible(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    mw = _DummyMainWindow(widget)
    CurriculumController(mw).on_grade_ok("lesson-1#0", "correct", "答对了")

    assert mw._total_xp == 10
    assert mw._curriculum_view.applied == [("lesson-1#0", "correct", "答对了")]
    assert widget._xp_label.text() == "10 XP"
    assert widget._detail_label.text() == "验证通过 +10 XP"
    assert mw._curriculum_view.awards[0][1]["event_type"] == "exercise_correct"
    assert mw._curriculum_view.awards[0][1]["xp"] == 10


def test_curriculum_grade_uses_persisted_deduplicated_progress(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec
    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    widget = HomeWidget()
    mw = _DummyMainWindow(widget)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-11T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口", concept_refs=["异步任务"])],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )
    shell_snapshots: list[tuple[int, dict | None]] = []

    def sync_home_learning_state(*, reward=None) -> None:
        shell_snapshots.append((db.get_mastery_level("异步任务"), reward))
        widget.update_state(mw._total_xp)
        if reward:
            widget.show_reward(reward)

    mw.sync_home_learning_state = sync_home_learning_state
    try:
        controller = CurriculumController(mw)
        controller.on_grade_ok("lesson-1#0", "correct", "答对了")
        controller.on_grade_ok("lesson-1#0", "correct", "仍然答对")

        assert mw._total_xp == 10
        assert widget._xp_label.text() == "10 XP"
        assert len(db.list_learning_events()) == 1
        assert mw._curriculum_view.awards[0][1]["progress"]["total_xp"] == 10
        assert db.get_mastery_level("异步任务") == 1
        assert shell_snapshots[0] == (
            1,
            {"title": "验证通过", "xp": 10},
        )
        assert shell_snapshots[1] == (1, None)
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None
        assert node["state"] == "verified"
        assert node["micro_goal"] == "解释为什么成立"
        run = db.get_learning_quest_run(mw._project_id, "lesson-1")
        assert run is not None
        assert run["beat"] == "checkpoint_clear"
        assert run["correct_chain"] == 1
        assert mw._curriculum_view.quest_feedback == [("correct", 1, 0, False)]
        assert [animate for _progress, animate in mw._curriculum_view.daily_quests] == [True, False]
        assert all(progress["done"] for progress, _animate in mw._curriculum_view.daily_quests)
    finally:
        widget.close()
        db.close()
        app.processEvents()


def test_locked_grade_progress_is_retried_from_the_persisted_course_receipt(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        load_curriculum,
    )

    app = QApplication.instance() or QApplication([])
    db_path = tmp_path / "debrief.sqlite3"
    db = DB(db_path)
    db._conn.execute("PRAGMA busy_timeout = 20")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="入口",
                status="current",
                concept_refs=["异步任务"],
            )
        ],
        details={
            "lesson-1": LessonDetail(
                exercises=[
                    Exercise(
                        user_answer="先等待结果",
                        concept_refs=["异步任务"],
                    )
                ]
            )
        },
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    locker = sqlite3.connect(db_path, timeout=0.1, isolation_level=None)
    locker.execute("PRAGMA journal_mode = WAL")
    locker.execute("BEGIN IMMEDIATE")
    try:
        started = time.monotonic()
        controller.on_grade_ok("lesson-1#0", "correct", "证据成立")
        elapsed = time.monotonic() - started

        assert db.list_learning_events() == []
        assert elapsed < 0.5
        assert db._conn.execute("PRAGMA busy_timeout").fetchone()[0] == 20
        assert mw._total_xp == 0
        assert "后台补写" in mw._status_label.text
        cached = load_curriculum(
            mw._project_id,
            expected_project_path=mw._curriculum.project_path,
        )
        assert cached is not None
        receipt = cached.details["lesson-1"].exercises[0]
        assert receipt.grade == "correct"
        assert receipt.feedback == "证据成立"
        assert receipt.graded_at

        locker.execute("ROLLBACK")
        deadline = time.monotonic() + 4.0
        while not db.list_learning_events() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

        assert len(db.list_learning_events()) == 1
        assert mw._total_xp == 10
        assert db.get_mastery_level("异步任务") == 1
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None
        assert node["state"] == "verified"
        assert mw._status_label.text == "学习进度已补写 · 当前关卡已恢复"
    finally:
        if locker.in_transaction:
            locker.execute("ROLLBACK")
        locker.close()
        deadline = time.monotonic() + 3.0
        while controller._progress_workers and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        db.close()


def test_course_open_reconciles_a_cached_grade_missing_from_sqlite(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        save_curriculum,
    )

    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    project_path = str(tmp_path / "project")
    project_id = db.upsert_project(project_path, "project")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="入口", status="current")
        ],
        details={
            "lesson-1": LessonDetail(
                exercises=[
                    Exercise(
                        grade="correct",
                        feedback="已在上次进程完成判分",
                        graded_at="2026-07-23T09:30:00+08:00",
                    )
                ]
            )
        },
    )
    save_curriculum(curriculum)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = Path(project_path)
    mw._curriculum = None
    controller = CurriculumController(mw)
    try:
        controller.show_curriculum()
        deadline = time.monotonic() + 3.0
        while not db.list_learning_events() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

        events = db.list_learning_events()
        assert len(events) == 1
        assert events[0]["lesson_id"] == "lesson-1#0"
        assert events[0]["occurred_at"] == "2026-07-23T09:30:00+08:00"
        assert mw._total_xp == 10
    finally:
        deadline = time.monotonic() + 3.0
        while controller._progress_workers and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        db.close()


def test_course_open_reconciles_each_cached_checkpoint_independently(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        save_curriculum,
    )

    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    project_path = str(tmp_path / "project")
    project_id = db.upsert_project(project_path, "project")
    first_graded_at = "2026-07-23T09:30:00+08:00"
    second_graded_at = "2026-07-23T09:35:00+08:00"
    curriculum = Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口", status="current")],
        details={
            "lesson-1": LessonDetail(
                exercises=[
                    Exercise(
                        grade="correct",
                        feedback="第一道已完整结算",
                        graded_at=first_graded_at,
                    ),
                    Exercise(
                        grade="correct",
                        feedback="第二道只来得及写入课程缓存",
                        graded_at=second_graded_at,
                    ),
                ]
            )
        },
    )
    save_curriculum(curriculum)
    learning_progress.record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        occurred_at=first_graded_at,
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = Path(project_path)
    mw._curriculum = None
    controller = CurriculumController(mw)
    try:
        controller.show_curriculum()
        deadline = time.monotonic() + 3.0
        while len(db.list_learning_events()) < 2 and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        app.processEvents()

        events = db.list_learning_events()
        assert {event["lesson_id"] for event in events} == {
            "lesson-1#0",
            "lesson-1#1",
        }
        assert db.get_learning_progress()["total_xp"] == 20
    finally:
        deadline = time.monotonic() + 3.0
        while controller._progress_workers and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        db.close()


def test_course_open_repairs_grade_derivatives_after_process_interruption(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
        save_curriculum,
    )

    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    project_path = str(tmp_path / "project")
    project_id = db.upsert_project(project_path, "project")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="异步入口",
                status="current",
                concept_refs=["异步任务"],
            )
        ],
        details={
            "lesson-1": LessonDetail(
                exercises=[
                    Exercise(
                        grade="correct",
                        feedback="验证成立",
                        graded_at="2026-07-23T09:30:00+08:00",
                        concept_refs=["异步任务"],
                    )
                ]
            )
        },
    )
    save_curriculum(curriculum)
    learning_progress.record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        occurred_at="2026-07-23T09:30:00+08:00",
    )
    assert db.get_mastery_level("异步任务") == 0
    assert db.get_learning_node_state(project_id, "lesson-1") is None
    assert db.get_learning_quest_run(project_id, "lesson-1") is None

    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = Path(project_path)
    mw._curriculum = None
    controller = CurriculumController(mw)
    try:
        controller.show_curriculum()
        app.processEvents()

        assert len(db.list_learning_events()) == 1
        assert db.get_mastery_level("异步任务") == 1
        node = db.get_learning_node_state(project_id, "lesson-1")
        assert node is not None
        assert node["state"] == "verified"
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert run is not None
        assert run["beat"] == "checkpoint_clear"
        assert run["correct_chain"] == 1

        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 1
        assert db.get_mastery_level("异步任务") == 1
        assert db.get_learning_quest_run(project_id, "lesson-1")["correct_chain"] == 1

        db.upsert_learning_quest_run(
            project_id=project_id,
            lesson_id="lesson-1",
            beat="lesson_complete",
            checkpoint_index=1,
            correct_chain=1,
            best_chain=1,
            mistakes=1,
        )
        controller._reconcile_cached_grade_progress()

        completed_run = db.get_learning_quest_run(project_id, "lesson-1")
        assert completed_run is not None
        assert completed_run["beat"] == "lesson_complete"
        assert completed_run["correct_chain"] == 1
        assert completed_run["mistakes"] == 1
    finally:
        db.close()


def test_saved_review_grade_resumes_atomic_derivatives_after_restart(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_path = str(tmp_path / "project")
    project_id = db.upsert_project(project_path, "project")
    graded_at = "2026-07-31T09:00:00+08:00"
    exercise = Exercise(
        type="explain",
        user_answer="await 会把控制权交还事件循环",
        grade="correct",
        feedback="记忆仍然有效",
        graded_at=graded_at,
        checkpoint_role="review",
        review=True,
        concept_refs=["await"],
    )
    wrong_review = Exercise(
        type="explain",
        user_answer="await 会阻塞整个程序",
        grade="wrong",
        feedback="它只暂停当前协程",
        graded_at=graded_at,
        checkpoint_role="review",
        review=True,
        concept_refs=["event_loop"],
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = Path(project_path)
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=project_path,
        generated_at="2026-07-31T08:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="异步复习",
                status="completed",
                concept_refs=["await"],
            ),
            LessonSpec(
                id="lesson-2",
                title="事件循环复习",
                status="completed",
                concept_refs=["event_loop"],
            ),
        ],
        details={
            "lesson-1": LessonDetail(exercises=[exercise]),
            "lesson-2": LessonDetail(exercises=[wrong_review]),
        },
    )
    db.upsert_user_concept_v3("await", 2, source_project_id=project_id)
    db.upsert_user_concept_v3("event_loop", 2, source_project_id=project_id)
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="review_due",
        micro_goal="确认记忆仍然有效",
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-2",
        part=2,
        state="review_due",
        micro_goal="找出记忆偏差",
    )
    learning_progress.record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        occurred_at=graded_at,
    )
    learning_progress.record_grade(
        db,
        project_id=project_id,
        lesson_key="lesson-2#0",
        grade="wrong",
        occurred_at=graded_at,
    )
    initial_xp = db.get_learning_progress()["total_xp"]
    assert db.get_mastery_level("await") == 2
    assert db.get_mastery_level("event_loop") == 2
    assert db.get_learning_node_state(project_id, "lesson-1")["state"] == "review_due"
    assert db.get_learning_node_state(project_id, "lesson-2")["state"] == "review_due"

    controller = CurriculumController(mw)
    try:
        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 2
        assert db.get_learning_progress()["total_xp"] == initial_xp
        assert db.get_mastery_level("await") == 3
        assert db.get_mastery_level("event_loop") == 2
        assert db.get_learning_node_state(
            project_id,
            "lesson-1",
        )["state"] == "archived"
        assert db.get_learning_node_state(
            project_id,
            "lesson-2",
        )["state"] == "repairing"

        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 2
        assert db.get_learning_progress()["total_xp"] == initial_xp
        assert db.get_mastery_level("await") == 3
        assert db.get_mastery_level("event_loop") == 2
        assert db.get_learning_node_state(
            project_id,
            "lesson-1",
        )["state"] == "archived"
        assert db.get_learning_node_state(
            project_id,
            "lesson-2",
        )["state"] == "repairing"
    finally:
        db.close()


def test_grade_advances_only_the_checkpoint_bound_concepts(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="等待不会阻塞其他任务",
            concept_refs=["async_await", "event_loop"],
        )],
        details={"lesson-1": LessonDetail(exercises=[
            Exercise(checkpoint_role="understanding", concept_refs=["async-await"]),
            Exercise(checkpoint_role="transfer", concept_refs=["event_loop"]),
            Exercise(checkpoint_role="practice", concept_refs=["other_lesson"]),
        ])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    try:
        controller.on_grade_ok("lesson-1#0", "correct", "等待点判断正确")

        assert db.get_mastery_level("async_await") == 1
        assert db.get_mastery_level("event_loop") == 0

        controller.on_grade_ok("lesson-1#1", "correct", "调度关系判断正确")

        assert db.get_mastery_level("async_await") == 1
        assert db.get_mastery_level("event_loop") == 1

        controller.on_grade_ok("lesson-1#2", "correct", "旧缓存标签不属于本关")

        assert db.get_mastery_level("async_await") == 1
        assert db.get_mastery_level("event_loop") == 1
    finally:
        db.close()


def test_lesson_completion_advances_only_verified_concept_coverage(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="等待与调度",
            concept_refs=["await", "event_loop"],
        )],
        details={"lesson-1": LessonDetail(exercises=[
            Exercise(
                checkpoint_role="understanding",
                concept_refs=["await"],
                grade="correct",
            ),
            Exercise(
                checkpoint_role="transfer",
                concept_refs=["await"],
                grade="correct",
            ),
        ])},
    )
    try:
        CurriculumController(mw).on_lesson_completed("lesson-1")

        assert db.get_mastery_level("await") == 2
        assert db.get_mastery_level("event_loop") == 0
    finally:
        db.close()


def test_learning_signal_surprise_praise_triggers_on_real_xp_milestone(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )
    for index in range(4):
        learning_progress.record_grade(
            db,
            project_id=mw._project_id,
            lesson_key=f"warmup-{index}",
            grade="correct",
        )
    try:
        controller = CurriculumController(mw)
        controller.on_grade_ok("lesson-1#0", "correct", "答对了")

        assert mw._total_xp == 50
        assert mw._curriculum_view.learning_events[-1][0] == "surprise_praise"
        assert "漂亮" in mw._curriculum_view.learning_events[-1][1]
        assert "证据" in mw._curriculum_view.learning_events[-1][1]
    finally:
        db.close()


def test_lesson_completion_backend_rejects_unverified_checkpoint(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="wrong")])},
    )
    try:
        CurriculumController(mw).on_lesson_completed("lesson-1")

        assert db.list_learning_events() == []
        assert db.get_learning_node_state(mw._project_id, "lesson-1") is None
        assert mw._curriculum_view.retry_capped == [
            ("lesson-1", "还差 1 个检查点。验证完成后，才会解锁下一关。")
        ]
    finally:
        db.close()


def test_lesson_completion_rejects_settlement_when_progress_write_fails(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import learning_progress
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )

    def fail_progress_write(*args, **kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(
        learning_progress,
        "record_lesson_completed",
        fail_progress_write,
    )
    try:
        CurriculumController(mw).on_lesson_completed("lesson-1")

        assert db.list_learning_events() == []
        assert db.get_learning_node_state(mw._project_id, "lesson-1") is None
        assert mw._curriculum_view.completion_rejections == [
            (
                "lesson-1",
                "关卡结算保存失败，尚未写入部分进度。请重试完成本关。",
            )
        ]
        assert mw._status_label.text == (
            "关卡结算保存失败，尚未写入部分进度。请重试完成本关。"
        )
    finally:
        db.close()


def test_lesson_completion_rejects_settlement_when_route_state_write_fails(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口",
            concept_refs=["程序入口"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )

    def fail_route_write(**kwargs):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(db, "upsert_learning_node_state", fail_route_write)
    try:
        CurriculumController(mw).on_lesson_completed("lesson-1")

        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
        assert db.get_learning_node_state(mw._project_id, "lesson-1") is None
        assert mw._curriculum_view.completion_rejections == [
            (
                "lesson-1",
                "关卡结算保存失败，尚未写入部分进度。请重试完成本关。",
            )
        ]
        assert db.get_learning_quest_run(mw._project_id, "lesson-1") is None
        assert db.get_mastery_level("程序入口") == 0
    finally:
        db.close()


def test_lesson_completion_retries_mastery_without_duplicate_progress(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口",
            concept_refs=["程序入口"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            grade="correct",
            concept_refs=["程序入口"],
        )])},
    )
    original = db.apply_mastery_evidence_batch
    attempts = 0

    def fail_once(**kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise sqlite3.OperationalError("disk I/O error")
        return original(**kwargs)

    monkeypatch.setattr(db, "apply_mastery_evidence_batch", fail_once)
    try:
        controller = CurriculumController(mw)
        controller.on_lesson_completed("lesson-1")

        assert db.get_mastery_level("程序入口") == 0
        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
        assert db.get_learning_node_state(mw._project_id, "lesson-1") is None
        assert mw._curriculum_view.completion_rejections[-1] == (
            "lesson-1",
            "关卡结算保存失败，尚未写入部分进度。请重试完成本关。",
        )

        controller.on_lesson_completed("lesson-1")

        assert attempts == 3
        assert db.get_mastery_level("程序入口") == 2
        assert len(db.list_learning_events()) == 1
        assert db._conn.execute(
            "SELECT COUNT(*) FROM mastery_evidence"
        ).fetchone()[0] == 2
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None and node["state"] == "archived"
        assert mw._curriculum.skeleton[0].status == "completed"
    finally:
        db.close()


def test_lesson_completion_recovers_from_durable_state_when_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="入口",
            status="current",
            concept_refs=["程序入口"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            grade="correct",
            concept_refs=["程序入口"],
        )])},
    )
    assert curriculum_planner.save_curriculum(mw._curriculum)

    def fail_cache_write(_curriculum):
        raise OSError("disk full")

    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        fail_cache_write,
    )
    try:
        controller = CurriculumController(mw)
        controller.on_lesson_completed("lesson-1")

        assert len(db.list_learning_events()) == 1
        assert db.get_learning_progress()["total_xp"] > 0
        assert db.get_mastery_level("程序入口") == 2
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None and node["state"] == "archived"

        mw._curriculum.skeleton[0].status = "current"
        assert controller._reconcile_durable_lesson_completions()
        assert mw._curriculum.skeleton[0].status == "completed"

        db.upsert_learning_node_state(
            project_id=mw._project_id,
            lesson_id="lesson-1",
            part=1,
            state="review_due",
            review_due_at="2026-07-29T08:00:00",
        )
        mw._curriculum.skeleton[0].status = "current"
        assert controller._reconcile_durable_lesson_completions()
        assert mw._curriculum.skeleton[0].status == "completed"
    finally:
        db.close()


def test_grade_progress_worker_does_not_write_after_project_switch_stop(
    monkeypatch, tmp_path,
) -> None:
    import threading

    from debrief.app.workers import GradeProgressWorker
    from debrief.data.db import DB
    from debrief.engine import learning_progress

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "old-project"), "old-project")
    original_record_grade = learning_progress.record_grade
    worker = GradeProgressWorker(
        db,
        project_id=project_id,
        lesson_key="lesson-1#0",
        grade="correct",
        feedback="正确",
    )
    write_started = threading.Event()
    allow_write = threading.Event()

    def stop_before_write(worker_db, **kwargs):
        write_started.set()
        assert allow_write.wait(timeout=5)
        return original_record_grade(worker_db, **kwargs)

    monkeypatch.setattr(
        learning_progress,
        "record_grade",
        stop_before_write,
    )
    try:
        worker.start()
        assert write_started.wait(timeout=5)
        worker.request_stop()
        allow_write.set()
        assert worker.wait(5000)

        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
    finally:
        db.close()


def test_review_mastery_failure_keeps_review_due_until_retry(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="异步复习",
            status="completed",
            concept_refs=["await"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            review=True,
            checkpoint_role="review",
            concept_refs=["await"],
        )])},
    )
    db.upsert_user_concept_v3("await", 2, source_project_id=mw._project_id)
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="review_due",
        micro_goal="确认记忆仍然有效",
    )
    original = db.apply_mastery_evidence_batch
    attempts = 0

    def fail_once(**kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise sqlite3.OperationalError("disk I/O error")
        return original(**kwargs)

    monkeypatch.setattr(db, "apply_mastery_evidence_batch", fail_once)
    try:
        controller = CurriculumController(mw)
        controller._pending_review_lessons.add("lesson-1")
        controller.on_grade_ok("lesson-1#0", "correct", "记忆仍然有效")

        assert db.get_mastery_level("await") == 2
        assert db.get_learning_node_state(
            mw._project_id,
            "lesson-1",
        )["state"] == "review_due"
        assert "lesson-1" in controller._pending_review_lessons
        assert mw._curriculum_view.retry_capped[-1] == (
            "lesson-1",
            "复习答案已保留，但掌握度保存失败。请重试完成本次复习。",
        )

        controller.on_grade_ok("lesson-1#0", "correct", "记忆仍然有效")

        assert attempts == 2
        assert db.get_mastery_level("await") == 3
        assert len(db.list_learning_events()) == 1
        assert db.get_learning_node_state(
            mw._project_id,
            "lesson-1",
        )["state"] == "archived"
        assert "lesson-1" not in controller._pending_review_lessons
    finally:
        db.close()


def test_review_route_failure_rolls_back_mastery_and_schedule(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-31T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="异步复习",
            status="completed",
            concept_refs=["await"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            review=True,
            checkpoint_role="review",
            concept_refs=["await"],
        )])},
    )
    db.upsert_user_concept_v3("await", 2, source_project_id=mw._project_id)
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="review_due",
        micro_goal="确认记忆仍然有效",
    )
    original = db.upsert_learning_node_state
    archive_attempts = 0

    def fail_archive_once(**kwargs):
        nonlocal archive_attempts
        if kwargs.get("state") == "archived":
            archive_attempts += 1
            if archive_attempts == 1:
                raise sqlite3.OperationalError("disk I/O error")
        return original(**kwargs)

    monkeypatch.setattr(db, "upsert_learning_node_state", fail_archive_once)
    try:
        controller = CurriculumController(mw)
        controller._pending_review_lessons.add("lesson-1")
        controller.on_grade_ok("lesson-1#0", "correct", "记忆仍然有效")

        assert db.get_mastery_level("await") == 2
        assert db.get_learning_node_state(
            mw._project_id,
            "lesson-1",
        )["state"] == "review_due"
        assert db.get_due_reviews(
            mw._project_id,
            "2100-01-01T00:00:00",
        ) == []
        assert "lesson-1" in controller._pending_review_lessons
        assert mw._curriculum_view.retry_capped[-1] == (
            "lesson-1",
            "复习成果未完整保存，掌握度和课程路线均已回滚。"
            "请重试完成本次复习。",
        )

        controller.on_grade_ok("lesson-1#0", "correct", "记忆仍然有效")

        assert archive_attempts == 2
        assert db.get_mastery_level("await") == 3
        assert db.get_learning_node_state(
            mw._project_id,
            "lesson-1",
        )["state"] == "archived"
        assert "lesson-1" not in controller._pending_review_lessons
    finally:
        db.close()


def test_curriculum_generation_progress_reaches_shell_and_view() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    event = {
        "task": "lesson_detail",
        "title": "DeepSeek 正在生成节点内容",
        "message": "已接收 1200 字符",
        "model": "deepseek/deepseek-v4-pro",
        "queue": [{"code": "03", "label": "生成节点", "state": "active"}],
    }

    CurriculumController(mw).on_generation_progress(event)

    assert "节点内容: DeepSeek 正在生成节点内容" in mw._status_label.text
    assert "已接收 1200 字符" in mw._status_label.text
    assert mw._curriculum_view.progress_events == [event]


def test_background_lesson_progress_is_scoped_and_settles() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    class PrefetchWorker:
        _user_facing = False

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="变量如何保存项目状态"),
        ],
    )
    mw._lesson_workers = {"lesson-2": PrefetchWorker()}
    controller = CurriculumController(mw)
    event = {
        "task": "lesson_detail",
        "lesson_id": "lesson-2",
        "title": "正在连接复盘模型",
        "message": "准备节点内容",
        "model": "openai/debrief-qa-learning",
    }

    controller.on_generation_progress(event)

    assert mw._status_label.text.startswith(
        "后台准备「变量如何保存项目状态」: 正在连接复盘模型"
    )
    controller.on_lesson_detail_ok("lesson-2", LessonDetail(content_md="ready"))
    assert mw._status_label.text == "后台已准备「变量如何保存项目状态」"
    assert mw._curriculum_view.cleared_lesson_progress == ["lesson-2"]


def test_opening_cached_lesson_clears_stale_foreground_generation_status() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
        details={"lesson-2": LessonDetail(content_md="ready")},
    )
    mw._status_label.setText("课程节点已生成: 当前关卡")
    controller = CurriculumController(mw)

    controller.kick_lesson_detail("lesson-2", prefetch=False)

    assert mw._curriculum_view.shown_lessons == ["lesson-2"]
    assert mw._status_label.text == "准备就绪。"


def test_foreground_lesson_generation_settles_as_ready() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    class ForegroundWorker:
        _user_facing = True

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-2", title="下一关")],
    )
    mw._current_lesson_id = "lesson-2"
    mw._lesson_workers = {"lesson-2": ForegroundWorker()}
    controller = CurriculumController(mw)
    controller._visible_generation_status_key = ("lesson_detail", "lesson-2")

    controller.on_lesson_detail_ok("lesson-2", LessonDetail(content_md="ready"))

    assert mw._curriculum_view.shown_lessons == ["lesson-2"]
    assert mw._status_label.text == "准备就绪。"


def test_retry_generation_progress_reaches_current_checkpoint() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    event = {
        "task": "retry",
        "lesson_id": "lesson-1",
        "title": "正在生成修复题",
        "message": "根据错题缩小范围",
        "queue": [
            {"code": "01", "label": "读取错题", "state": "done"},
            {"code": "02", "label": "模型出题", "state": "active"},
            {"code": "03", "label": "写回练习", "state": "pending"},
        ],
    }

    CurriculumController(mw).on_generation_progress(event)

    assert mw._curriculum_view.progress_events == [event]
    assert "练习重出: 正在生成修复题" in mw._status_label.text


def test_lesson_completion_award_uses_controller_and_deduplicates(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from PySide6.QtWidgets import QApplication

    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec
    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    widget = HomeWidget()
    mw = _DummyMainWindow(widget)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-11T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口", concept_refs=["异步任务"])],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )
    try:
        controller = CurriculumController(mw)
        controller.on_lesson_completed("lesson-1")
        controller.on_lesson_completed("lesson-1")
        assert mw._total_xp == 30
        assert widget._xp_label.text() == "30 XP"
        assert len(db.list_learning_events()) == 1
        assert db.list_learning_events()[0]["event_type"] == "lesson_completed"
        assert db.get_mastery_level("异步任务") == 2
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None and node["state"] == "archived"
    finally:
        widget.close()
        db.close()
        app.processEvents()


def test_retry_error_uses_replay_assist_language() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    controller.on_retry_err("lesson-1#0", "DeepSeek timeout")

    assert controller._retry_count["lesson-1"] == 0
    assert mw._curriculum_view.retry_capped == [
        (
            "lesson-1",
            "新题暂时没有生成成功。当前题目证据还在，可以先把执行顺序和结果去向拆开。",
        )
    ]
    assert mw._curriculum_view.retry_failures == [
        ("lesson-1", "模型连接中断，当前答案和错题证据已经保留。")
    ]
    assert controller._pending_model_retry_key == "lesson-1#0"


def test_invalid_model_repair_falls_back_to_local_evidence_checkpoint(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: True)
    original = Exercise(
        type="describe_state",
        intro="执行后变量里是什么？",
        code='name = "小明"\nage = 25',
        expected_output='name 是 "小明"，age 是 25',
        explanation=(
            '先执行 name = "小明"，再执行 age = 25，'
            "所以两个变量分别保留对应的值。"
        ),
        concept_refs=["变量", "赋值"],
        user_answer="两个变量最后都没有值",
        grade="wrong",
    )
    detail = LessonDetail(exercises=[original])
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="变量状态",
                concept_refs=["变量", "赋值"],
            )
        ],
        details={"lesson-1": detail},
    )
    mw._current_lesson_id = "lesson-1"
    refreshed: list[str] = []
    mw._curriculum_view.refresh_lesson = refreshed.append
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    controller.on_retry_err("lesson-1#0", "LLM 没出合法 JSON")

    assert len(detail.exercises) == 2
    repair = detail.exercises[1]
    assert repair.type == "mcq"
    assert repair.checkpoint_role == "repair"
    assert repair.repair_for == 0
    assert repair.concept_refs == ["变量", "赋值"]
    assert repair.expected_output in {"A", "B"}
    assert len(repair.options) == 2
    assert any('name 是 "小明"，age 是 25' in option for option in repair.options)
    assert any("两个变量最后都没有值" in option for option in repair.options)
    assert controller._pending_model_retry_key is None
    assert refreshed == ["lesson-1"]
    assert mw._curriculum_view.retry_failures == []


def test_retry_authentication_error_waits_for_model_revalidation() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    controller.on_retry_err(
        "lesson-1#0",
        "API Key 无效，或当前账号没有使用该模型的权限。",
        "authentication",
    )

    assert controller._retry_count["lesson-1"] == 0
    assert controller._pending_model_retry_key == "lesson-1#0"
    assert mw._curriculum_view.retry_failures == []
    assert mw._curriculum_view.model_required == [
        (
            "lesson-1",
            "当前答案和错题证据已经保存。重新验证 API Key 或更换模型后，"
            "debrief 会自动继续生成修复题。",
        )
    ]
    assert mw._curriculum_view.model_required_options == [
        {
            "title": "API Key 需要重新验证",
            "action_text": "重新验证 API Key",
            "progress_text": "等待 API Key",
        }
    ]
    assert mw._status_label.text == "修复题待生成 · 等待重新验证 API Key"


def test_retry_timeout_error_preserves_specific_recovery_reason() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    controller.on_retry_err(
        "lesson-1#0",
        "模型响应超时，自动重试后仍未完成。",
        "timeout",
    )

    assert mw._curriculum_view.retry_failures == [
        (
            "lesson-1",
            "模型没有在规定时间内完成修复题，当前答案和错题证据已经保留。",
        )
    ]


def test_retry_error_rolls_back_persisted_support_and_resumes_after_model_setup(
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = tmp_path / "project"
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(mw._project_root),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口", part=1)],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(grade="wrong", user_answer="B")],
            )
        },
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="repairing",
        support_level=1,
        checkpoint_index=1,
        micro_goal="换一个更小的例子再试",
    )
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    try:
        controller.on_retry_err("lesson-1#0", "模型响应超时")

        state = db.get_learning_node_state(project_id, "lesson-1")
        assert state is not None
        assert state["state"] == "repairing"
        assert state["support_level"] == 0
        assert controller._pending_model_retry_key == "lesson-1#0"

        resumed: list[str] = []
        controller._maybe_kick_retry = resumed.append
        controller.resume_after_model_setup()
        assert resumed == ["lesson-1#0"]
        assert controller._pending_model_retry_key is None
    finally:
        db.close()


def test_retry_repair_without_credentials_opens_model_recovery() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    controller = CurriculumController(mw)

    controller.retry_repair_exercise("lesson-1#0")

    assert controller._pending_model_retry_key == "lesson-1#0"
    assert mw._curriculum_view.model_required == [
        (
            "lesson-1",
            "错题证据已经保存。选择复盘模型后，debrief 会自动重新生成修复题。",
        )
    ]
    assert mw._status_label.text == "修复题待生成 · 等待选择复盘模型"


def test_grade_transport_error_is_retryable_and_not_recorded_as_wrong() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    states: list[tuple[str, str, dict]] = []
    controller._persist_game_state = lambda lesson, state, **kwargs: states.append(
        (lesson, state, kwargs)
    )
    controller.on_grade_err("lesson-1#0", "timeout")

    assert mw._curriculum_view.applied == []
    assert states == [
        (
            "lesson-1#0",
            "predicting",
            {"support_level": 0, "checkpoint_index": 1},
        )
    ]
    assert mw._curriculum_view.grade_failures == [
        (
            "lesson-1#0",
            "判分暂未完成：timeout。当前答案已经保留，可以重新判分。",
        )
    ]


def test_grade_authentication_error_preserves_answer_for_model_revalidation() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(user_answer="入口先读取项目")],
            )
        },
    )
    controller = CurriculumController(mw)

    controller.on_grade_err(
        "lesson-1#0",
        "API Key 无效，或当前账号没有使用该模型的权限。",
        "authentication",
    )

    assert controller._pending_model_submission == (
        "lesson-1#0",
        "入口先读取项目",
    )
    assert controller._pending_model_retry_key is None
    assert controller._pending_model_lesson_id == "lesson-1"
    assert mw._curriculum_view.grade_failures == []
    assert mw._curriculum_view.model_required == [
        (
            "lesson-1",
            "当前答案已经保存。重新验证 API Key 或更换模型后，"
            "debrief 会自动继续判分。",
        )
    ]
    assert mw._curriculum_view.model_required_options == [
        {
            "title": "API Key 需要重新验证",
            "action_text": "重新验证 API Key",
            "progress_text": "等待 API Key",
        }
    ]
    assert mw._status_label.text == "当前答案已保存 · 等待重新验证 API Key"


def test_grade_transport_error_remains_retryable_after_restart(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(user_answer="B")],
            )
        },
    )
    first = _DummyMainWindow(home_widget=None)
    first._db = db
    first._project_id = project_id
    first._curriculum = curriculum
    controller = CurriculumController(first)

    controller.on_grade_err("lesson-1#0", "模型响应超时")

    run = db.get_learning_quest_run(project_id, "lesson-1")
    assert run is not None and run["beat"] == "grading_interrupted"
    assert run["checkpoint_index"] == 1

    restarted = _DummyMainWindow(home_widget=None)
    restarted._db = db
    restarted._project_id = project_id
    restarted._curriculum = curriculum
    restarted_controller = CurriculumController(restarted)
    restarted_controller.kick_lesson_detail = lambda *args, **kwargs: None
    restarted_controller.prefetch_ahead = lambda *args, **kwargs: None

    restarted_controller.on_lesson_open_requested("lesson-1")

    state = db.get_learning_node_state(project_id, "lesson-1")
    resumed_run = db.get_learning_quest_run(project_id, "lesson-1")
    assert state is not None and state["state"] == "predicting"
    assert resumed_run is not None and resumed_run["beat"] == "grading_interrupted"
    assert restarted._curriculum_view.grade_failures == [
        (
            "lesson-1#0",
            "上次判分因应用退出而中断。答案已经保留，请重新判分。",
        )
    ]
    assert curriculum.details["lesson-1"].exercises[0].user_answer == "B"
    db.close()


def _kill_child_after_ready(
    script: str,
    *,
    args: list[str],
    ready_path: Path,
) -> int:
    import os
    import subprocess
    import sys

    env = os.environ.copy()
    src_path = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        item
        for item in (src_path, env.get("PYTHONPATH", ""))
        if item
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, *args],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if ready_path.is_file():
            break
        if process.poll() is not None:
            raise AssertionError(
                f"crash fixture exited before checkpoint: {process.returncode}"
            )
        time.sleep(0.02)
    else:
        process.kill()
        process.wait(timeout=5)
        raise AssertionError("crash fixture never reached the durable checkpoint")
    project_id = int(ready_path.read_text(encoding="utf-8"))
    process.kill()
    process.wait(timeout=5)
    assert process.returncode != 0
    return project_id


def test_force_kill_after_answer_cache_recovers_missing_grading_intent(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB

    data_dir = tmp_path / "data"
    db_path = tmp_path / "debrief.sqlite3"
    project_path = tmp_path / "project"
    project_path.mkdir()
    ready_path = tmp_path / "answer-ready"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    script = """
import sys
import time
from pathlib import Path
from debrief.data.db import DB
from debrief.engine.curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    save_curriculum,
)

db_path, project_path, ready_path = map(Path, sys.argv[1:4])
db = DB(db_path)
project_id = db.upsert_project(str(project_path), "project")
curriculum = Curriculum(
    project_id=project_id,
    project_path=str(project_path),
    generated_at="2026-07-27T22:00:00",
    skeleton=[LessonSpec(id="lesson-1", title="异步入口", status="current")],
    details={
        "lesson-1": LessonDetail(
            exercises=[Exercise(user_answer="入口先读取配置")]
        )
    },
)
assert save_curriculum(curriculum)
ready_path.write_text(str(project_id), encoding="utf-8")
time.sleep(60)
"""
    project_id = _kill_child_after_ready(
        script,
        args=[str(db_path), str(project_path), str(ready_path)],
        ready_path=ready_path,
    )

    db = DB(db_path)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project_path
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.show_curriculum()

        assert mw._current_lesson_id == "lesson-1"
        assert mw._curriculum_view.grade_failures == [
            (
                "lesson-1#0",
                "上次判分因应用退出而中断。答案已经保留，请重新判分。",
            )
        ]
        assert (
            mw._curriculum.details["lesson-1"].exercises[0].user_answer
            == "入口先读取配置"
        )
        assert db.list_learning_events() == []
        assert db.get_learning_progress()["total_xp"] == 0
        state = db.get_learning_node_state(project_id, "lesson-1")
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert state is not None and state["state"] == "predicting"
        assert run is not None and run["beat"] == "grading_interrupted"
    finally:
        db.close()


def test_persisted_answer_is_not_recovered_while_grade_callback_is_pending() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-27T22:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口", status="current")],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(user_answer="入口先读取配置")]
            )
        },
    )
    mw._grade_workers["lesson-1#0"] = SimpleNamespace(
        _debrief_request_pending=True,
        isRunning=lambda: False,
    )
    controller = CurriculumController(mw)

    assert controller._find_persisted_ungraded_submission() is None


def test_force_kill_after_grade_commit_repairs_derivatives_without_duplicate_xp(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB

    data_dir = tmp_path / "data"
    db_path = tmp_path / "debrief.sqlite3"
    project_path = tmp_path / "project"
    project_path.mkdir()
    ready_path = tmp_path / "grade-ready"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    script = """
import sys
import time
from pathlib import Path
from debrief.data.db import DB
from debrief.engine import learning_progress
from debrief.engine.curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    save_curriculum,
)

db_path, project_path, ready_path = map(Path, sys.argv[1:4])
db = DB(db_path)
project_id = db.upsert_project(str(project_path), "project")
graded_at = "2026-07-27T22:05:00+08:00"
curriculum = Curriculum(
    project_id=project_id,
    project_path=str(project_path),
    generated_at="2026-07-27T22:00:00",
    skeleton=[
        LessonSpec(
            id="lesson-1",
            title="异步入口",
            status="current",
            concept_refs=["异步任务"],
        )
    ],
    details={
        "lesson-1": LessonDetail(
            exercises=[
                Exercise(
                    user_answer="入口先读取配置",
                    grade="correct",
                    feedback="证据成立",
                    graded_at=graded_at,
                    concept_refs=["异步任务"],
                )
            ]
        )
    },
)
assert save_curriculum(curriculum)
learning_progress.record_grade(
    db,
    project_id=project_id,
    lesson_key="lesson-1#0",
    grade="correct",
    occurred_at=graded_at,
)
ready_path.write_text(str(project_id), encoding="utf-8")
time.sleep(60)
"""
    project_id = _kill_child_after_ready(
        script,
        args=[str(db_path), str(project_path), str(ready_path)],
        ready_path=ready_path,
    )

    db = DB(db_path)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project_path
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.show_curriculum()
        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 1
        assert db.get_learning_progress()["total_xp"] == 10
        assert db.get_mastery_level("异步任务") == 1
        state = db.get_learning_node_state(project_id, "lesson-1")
        run = db.get_learning_quest_run(project_id, "lesson-1")
        assert state is not None and state["state"] == "verified"
        assert run is not None and run["beat"] == "checkpoint_clear"
        assert run["correct_chain"] == 1
    finally:
        db.close()

    reopened = DB(db_path)
    try:
        assert len(reopened.list_learning_events()) == 1
        assert reopened.get_learning_progress()["total_xp"] == 10
        assert reopened.get_mastery_level("异步任务") == 1
    finally:
        reopened.close()


def test_force_kill_after_review_grade_repairs_atomic_derivatives(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB

    data_dir = tmp_path / "data"
    db_path = tmp_path / "debrief.sqlite3"
    project_path = tmp_path / "project"
    project_path.mkdir()
    ready_path = tmp_path / "review-grade-ready"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    script = """
import sys
import time
from pathlib import Path
from debrief.data.db import DB
from debrief.engine import learning_progress
from debrief.engine.curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    save_curriculum,
)

db_path, project_path, ready_path = map(Path, sys.argv[1:4])
db = DB(db_path)
project_id = db.upsert_project(str(project_path), "project")
graded_at = "2026-07-31T09:00:00+08:00"
curriculum = Curriculum(
    project_id=project_id,
    project_path=str(project_path),
    generated_at="2026-07-31T08:00:00",
    skeleton=[
        LessonSpec(
            id="lesson-1",
            title="异步复习",
            status="completed",
            concept_refs=["await"],
        )
    ],
    details={
        "lesson-1": LessonDetail(
            exercises=[
                Exercise(
                    type="explain",
                    user_answer="await 会把控制权交还事件循环",
                    grade="correct",
                    feedback="记忆仍然有效",
                    graded_at=graded_at,
                    checkpoint_role="review",
                    review=True,
                    concept_refs=["await"],
                )
            ]
        )
    },
)
db.upsert_user_concept_v3("await", 2, source_project_id=project_id)
db.upsert_learning_node_state(
    project_id=project_id,
    lesson_id="lesson-1",
    part=1,
    state="review_due",
    micro_goal="确认记忆仍然有效",
)
assert save_curriculum(curriculum)
learning_progress.record_grade(
    db,
    project_id=project_id,
    lesson_key="lesson-1#0",
    grade="correct",
    occurred_at=graded_at,
)
ready_path.write_text(str(project_id), encoding="utf-8")
time.sleep(60)
"""
    project_id = _kill_child_after_ready(
        script,
        args=[str(db_path), str(project_path), str(ready_path)],
        ready_path=ready_path,
    )

    db = DB(db_path)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project_path
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.show_curriculum()
        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 1
        assert db.get_learning_progress()["total_xp"] == 10
        assert db.get_mastery_level("await") == 3
        state = db.get_learning_node_state(project_id, "lesson-1")
        assert state is not None and state["state"] == "archived"

        controller._reconcile_cached_grade_progress()

        assert len(db.list_learning_events()) == 1
        assert db.get_learning_progress()["total_xp"] == 10
        assert db.get_mastery_level("await") == 3
    finally:
        db.close()


def test_force_kill_after_lesson_commit_repairs_course_cache_without_duplicate_xp(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import load_curriculum

    data_dir = tmp_path / "data"
    db_path = tmp_path / "debrief.sqlite3"
    project_path = tmp_path / "project"
    project_path.mkdir()
    ready_path = tmp_path / "lesson-ready"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    script = """
import sys
import time
from pathlib import Path
from debrief.data.db import DB
from debrief.engine import learning_progress
from debrief.engine.curriculum_planner import (
    Curriculum,
    Exercise,
    LessonDetail,
    LessonSpec,
    save_curriculum,
)

db_path, project_path, ready_path = map(Path, sys.argv[1:4])
db = DB(db_path)
project_id = db.upsert_project(str(project_path), "project")
curriculum = Curriculum(
    project_id=project_id,
    project_path=str(project_path),
    generated_at="2026-07-27T22:00:00",
    skeleton=[
        LessonSpec(
            id="lesson-1",
            title="异步入口",
            status="current",
            concept_refs=["异步任务"],
        )
    ],
    details={
        "lesson-1": LessonDetail(
            exercises=[
                Exercise(
                    user_answer="入口先读取配置",
                    grade="correct",
                    feedback="证据成立",
                    graded_at="2026-07-27T22:05:00+08:00",
                    concept_refs=["异步任务"],
                    runtime_status="passed",
                )
            ]
        )
    },
)
assert save_curriculum(curriculum)
with db.write_transaction():
    learning_progress.record_lesson_completed(
        db,
        project_id=project_id,
        lesson_id="lesson-1",
    )
    db.upsert_learning_node_state(
        project_id=project_id,
        lesson_id="lesson-1",
        part=1,
        state="archived",
        micro_goal="归档这条路径",
    )
ready_path.write_text(str(project_id), encoding="utf-8")
time.sleep(60)
"""
    project_id = _kill_child_after_ready(
        script,
        args=[str(db_path), str(project_path), str(ready_path)],
        ready_path=ready_path,
    )

    cached = load_curriculum(
        project_id,
        expected_project_path=str(project_path),
    )
    assert cached is not None
    assert cached.skeleton[0].status == "current"

    db = DB(db_path)
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._project_root = project_path
    mw._curriculum = cached
    controller = CurriculumController(mw)
    try:
        assert controller._reconcile_durable_lesson_completions()
        assert mw._curriculum.skeleton[0].status == "completed"
        assert db.get_learning_progress()["total_xp"] == 30
        assert len(db.list_learning_events()) == 1

        assert not controller._reconcile_durable_lesson_completions()
        assert db.get_learning_progress()["total_xp"] == 30
        assert len(db.list_learning_events()) == 1
    finally:
        db.close()

    reopened = load_curriculum(
        project_id,
        expected_project_path=str(project_path),
    )
    assert reopened is not None
    assert reopened.skeleton[0].status == "completed"


def test_lesson_generation_error_can_resume_after_changing_model() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)

    controller.on_lesson_detail_err(
        "lesson-1",
        "401 invalid API key",
        "authentication",
    )

    assert controller._pending_model_lesson_id == "lesson-1"
    assert mw._curriculum_view.lesson_errors == [("lesson-1", "401 invalid API key")]
    assert mw._curriculum_view.lesson_error_options == [
        {"model_setup_required": True}
    ]
    assert mw._status_label.text == "课程节点生成中断 · 当前位置已保留，请重试"


def test_transient_lesson_error_does_not_mark_model_setup_required() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)

    controller.on_lesson_detail_err(
        "lesson-1",
        "模型连接暂时不可用",
        "connection",
    )

    assert mw._curriculum_view.lesson_error_options == [
        {"model_setup_required": False}
    ]


def test_successful_lesson_retry_clears_stale_model_resume_target() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import LessonDetail

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller._pending_model_lesson_id = "lesson-1"

    controller.on_lesson_detail_ok("lesson-1", LessonDetail(content_md="ready"))

    assert controller._pending_model_lesson_id is None
    assert mw._curriculum_view.shown_lessons == ["lesson-1"]


def test_prefetch_is_serial_while_current_lesson_is_generating() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class RunningWorker:
        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
    )
    current = RunningWorker()
    current._user_facing = True
    mw._lesson_workers = {"lesson-1": current}
    controller = CurriculumController(mw)
    started: list[tuple[str, bool]] = []
    controller.kick_lesson_detail = lambda lesson_id, *, prefetch: started.append(
        (lesson_id, prefetch)
    )

    controller.prefetch_ahead("lesson-1", count=1)

    assert started == []


def test_prefetch_counts_a_scheduled_qthread_before_is_running() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class ScheduledWorker:
        _debrief_request_pending = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return False

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
    )
    mw._lesson_workers = {"lesson-1": ScheduledWorker()}
    controller = CurriculumController(mw)
    started: list[tuple[str, bool]] = []
    controller.kick_lesson_detail = lambda lesson_id, *, prefetch: started.append(
        (lesson_id, prefetch)
    )

    controller.prefetch_ahead("lesson-1", count=1)

    assert started == []


def test_uncached_lesson_does_not_prefetch_during_qthread_start_race(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    created: list[str] = []

    class Signal:
        def connect(self, _slot) -> None:
            return None

    class StartingWorker:
        progress = Signal()
        finished_ok = Signal()
        finished_err = Signal()

        def __init__(self, _router, _curriculum, lesson_id, _profile) -> None:
            self.lesson_id = lesson_id
            created.append(lesson_id)

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            # Mirrors the short interval after QThread.start() returns but
            # before Qt reports the worker as running.
            return False

        def start(self) -> None:
            return None

    mw = _DummyMainWindow(home_widget=None)
    mw._project_id = 1
    mw._project_root = Path("/tmp/project")
    mw._chat_ctrl = SimpleNamespace(build_user_profile=lambda: {})
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
    )
    monkeypatch.setattr("debrief.app.workers.LessonDetailWorker", StartingWorker)

    CurriculumController(mw).on_lesson_open_requested("lesson-1")

    assert created == ["lesson-1"]
    assert set(mw._lesson_workers) == {"lesson-1"}


def test_failed_prefetch_is_not_repeated_until_user_opens_lesson(monkeypatch, tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
        prefetch_suppressed=["lesson-2"],
    )
    controller = CurriculumController(mw)
    started: list[tuple[str, bool]] = []
    controller.kick_lesson_detail = lambda lesson_id, *, prefetch: started.append(
        (lesson_id, prefetch)
    )

    controller.prefetch_ahead("lesson-1", count=1)
    assert started == []

    controller._set_prefetch_suppressed("lesson-2", False)
    controller.prefetch_ahead("lesson-1", count=1)

    assert started == [("lesson-2", True)]
    restored = curriculum_planner.load_curriculum(1)
    assert restored is not None
    assert restored.prefetch_suppressed == []


def test_background_prefetch_failure_is_persistently_suppressed(monkeypatch, tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class RunningPrefetch:
        _user_facing = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=2,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-2", title="下一关")],
    )
    mw._lesson_workers = {"lesson-2": RunningPrefetch()}
    controller = CurriculumController(mw)

    controller.on_lesson_detail_err("lesson-2", "quality failure")

    assert mw._curriculum.prefetch_suppressed == ["lesson-2"]
    restored = curriculum_planner.load_curriculum(2)
    assert restored is not None
    assert restored.prefetch_suppressed == ["lesson-2"]
    assert mw._curriculum_view.lesson_errors == []
    assert mw._curriculum_view.cleared_lesson_progress == ["lesson-2"]
    assert mw._status_label.text == "后台暂未准备「下一关」· 不影响当前关卡"


def test_completed_prefetch_does_not_chain_through_later_lessons() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, LessonDetail, LessonSpec

    class SettledPrefetch:
        _user_facing = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return False

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=6,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="预取一关"),
            LessonSpec(id="lesson-3", title="不应连锁预取"),
        ],
    )
    mw._lesson_workers = {"lesson-2": SettledPrefetch()}
    controller = CurriculumController(mw)
    chained: list[tuple[str, int]] = []
    controller.prefetch_ahead = lambda lesson_id, count=1: chained.append(
        (lesson_id, count)
    )

    controller.on_lesson_detail_ok("lesson-2", LessonDetail(content_md="ready"))

    assert chained == []


def test_project_worker_result_is_discarded_after_project_epoch_changes(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController

    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._project_id = 1
    mw._project_root = first
    controller = CurriculumController(mw)

    class _Worker:
        pass

    worker = _Worker()
    controller._stamp_project_worker(worker)
    delivered: list[str] = []

    mw._project_epoch = 5
    mw._project_id = 2
    mw._project_root = second
    controller._dispatch_project_worker(worker, delivered.append, "stale")

    assert delivered == []


def test_project_worker_result_is_discarded_after_model_epoch_changes(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._model_epoch = 2
    mw._project_id = 1
    mw._project_root = project
    controller = CurriculumController(mw)

    class _Worker:
        pass

    worker = _Worker()
    controller._stamp_project_worker(worker)
    delivered: list[str] = []

    mw._model_epoch = 3
    controller._dispatch_project_worker(worker, delivered.append, "stale")

    assert delivered == []


def test_local_progress_result_survives_model_epoch_change(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._model_epoch = 2
    mw._project_id = 1
    mw._project_root = project
    controller = CurriculumController(mw)

    class _Worker:
        pass

    worker = _Worker()
    worker._debrief_progress_key = "lesson-1#0:correct"
    controller._stamp_project_worker(worker)
    controller._progress_workers[worker._debrief_progress_key] = worker
    delivered: list[str] = []

    mw._model_epoch = 3
    controller._dispatch_grade_progress_worker(
        worker,
        delivered.append,
        "saved",
    )

    assert delivered == ["saved"]
    assert controller._progress_workers == {}


def test_local_progress_result_is_discarded_after_project_change(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController

    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._model_epoch = 2
    mw._project_id = 1
    mw._project_root = first
    controller = CurriculumController(mw)

    class _Worker:
        pass

    worker = _Worker()
    worker._debrief_progress_key = "lesson-1#0:correct"
    controller._stamp_project_worker(worker)
    controller._progress_workers[worker._debrief_progress_key] = worker
    delivered: list[str] = []

    mw._project_epoch = 5
    mw._project_id = 2
    mw._project_root = second
    controller._dispatch_grade_progress_worker(
        worker,
        delivered.append,
        "stale",
    )

    assert delivered == []
    assert controller._progress_workers == {}


def test_project_worker_result_is_discarded_after_curriculum_epoch_changes(
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._model_epoch = 2
    mw._project_id = 1
    mw._project_root = project
    controller = CurriculumController(mw)

    class _Worker:
        pass

    worker = _Worker()
    controller._stamp_project_worker(worker)
    delivered: list[str] = []

    controller._curriculum_epoch += 1
    controller._dispatch_project_worker(worker, delivered.append, "stale")

    assert delivered == []


def test_delayed_progress_retry_is_discarded_after_route_regeneration(
    monkeypatch,
    tmp_path,
) -> None:
    from PySide6.QtCore import QTimer

    from debrief.app.curriculum_controller import CurriculumController

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    mw._project_epoch = 4
    mw._project_id = 1
    mw._project_root = project
    controller = CurriculumController(mw)
    callbacks: list[object] = []
    started: list[tuple] = []
    monkeypatch.setattr(
        QTimer,
        "singleShot",
        lambda _delay, callback: callbacks.append(callback),
    )
    controller._start_grade_progress_worker = (
        lambda *args, **kwargs: started.append((args, kwargs)) or True
    )

    controller._schedule_grade_progress_retry(
        "lesson-1#0",
        "correct",
        "ok",
        occurred_at="2026-07-23T18:00:00",
        attempt=0,
    )
    controller._curriculum_epoch += 1
    callbacks[0]()

    assert started == []


def test_regenerate_curriculum_retires_inflight_lesson_and_preserves_current_route(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        cache_backup_path,
        cache_path,
        load_curriculum,
        save_curriculum,
    )

    class _RunningWorker:
        def __init__(self) -> None:
            self.stop_requested = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            self.stop_requested = True

    project = tmp_path / "project"
    project.mkdir()
    mw = _DummyMainWindow(home_widget=None)
    db = DB(tmp_path / "debrief.sqlite3")
    mw._db = db
    mw._project_id = db.upsert_project(str(project), project.name)
    mw._project_root = project
    mw._project_epoch = 1
    mw._model_epoch = 1
    mw._retired_project_workers = []
    worker = _RunningWorker()
    mw._lesson_workers = {"lesson-1": worker}
    curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="旧路线")],
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="archived",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        beat="lesson_complete",
    )
    mw._curriculum = curriculum
    save_curriculum(curriculum)
    controller = CurriculumController(mw)
    controller._runtime_project_tokens["lesson-1#0"] = (
        "old-run",
        controller._current_project_token(),
        controller._curriculum_epoch,
        (None, None),
    )
    controller._runtime_evidence_snapshots["lesson-1#0"] = (
        "old-run",
        ("passed", "4", "", 0, 8, "2026-07-30T12:00:00.000000"),
    )
    started: list[bool] = []
    controller.kick_off_skeleton_worker = lambda: started.append(True)

    controller.regenerate_curriculum()

    assert worker.stop_requested is True
    assert worker in mw._retired_project_workers
    assert mw._lesson_workers == {}
    assert controller._runtime_project_tokens == {}
    assert controller._runtime_evidence_snapshots == {}
    assert mw._curriculum is curriculum
    assert started == [True]
    assert len(db.list_learning_node_states(mw._project_id)) == 1
    assert len(db.list_learning_quest_runs(mw._project_id)) == 1
    assert cache_path(mw._project_id).exists()
    assert cache_backup_path(mw._project_id).exists()
    assert load_curriculum(
        mw._project_id,
        expected_project_path=project,
    ).skeleton[0].title == "旧路线"
    assert controller._regeneration_fallback_curriculum is curriculum
    assert controller._pending_source_refresh_lessons[0]["id"] == "lesson-1"
    assert mw._curriculum_view.preserved_regenerations == 1

    replacement = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-24T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="旧路线")],
    )
    controller.on_skeleton_ok(replacement)

    assert mw._curriculum is replacement
    assert mw._status_label.text == (
        "课程已重新编排 · 学习进度和历史记录已保留"
    )
    db.close()


def test_regenerate_without_credentials_preserves_existing_model_course(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        LessonSpec,
        load_curriculum,
        save_curriculum,
    )

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(project), project.name)
    mw._project_root = project
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        outline_source="model",
        skeleton=[LessonSpec(id="lesson-1", title="模型生成的原课程")],
    )
    mw._curriculum = curriculum
    assert save_curriculum(curriculum)
    controller = CurriculumController(mw)

    controller.regenerate_curriculum()

    restored = load_curriculum(
        mw._project_id,
        expected_project_path=project,
    )
    assert restored is not None
    assert restored.outline_source == "model"
    assert restored.skeleton[0].title == "模型生成的原课程"
    assert mw._curriculum is curriculum
    assert controller._regeneration_fallback_curriculum is curriculum
    assert controller._pending_model_skeleton is True
    assert mw._curriculum_view.preserved_regeneration_failures == [
        ("重新编排需要先连接复盘模型。", True)
    ]
    assert mw._status_label.text == (
        "重新编排需要先连接复盘模型 · 原课程和学习进度已保留"
    )
    db.close()


def test_regenerate_waits_for_inflight_progress_write_before_starting_replacement(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    events: list[str] = []

    class _ProgressWorker:
        def __init__(self) -> None:
            self.running = True
            self.stop_requested = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self.running

        def request_stop(self) -> None:
            self.stop_requested = True

        def wait(self, timeout_ms: int) -> bool:
            assert timeout_ms == 5000
            events.append("progress_write_finished")
            self.running = False
            return True

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(project), project.name)
    mw._project_root = project
    mw._project_epoch = 1
    mw._model_epoch = 1
    mw._retired_project_workers = []
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="旧路线")],
    )
    controller = CurriculumController(mw)
    progress = _ProgressWorker()
    controller._progress_workers["lesson-1:correct"] = progress
    controller.kick_off_skeleton_worker = lambda: events.append("new_route_started")

    controller.regenerate_curriculum()

    assert progress.stop_requested is True
    assert events == [
        "progress_write_finished",
        "new_route_started",
    ]
    assert mw._curriculum.skeleton[0].title == "旧路线"
    db.close()


def test_failed_route_regeneration_restores_existing_course_instead_of_error_page(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(project), project.name)
    mw._project_root = project
    mw._project_epoch = 1
    mw._model_epoch = 1
    curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="仍可继续的课程")],
    )
    mw._curriculum = curriculum
    controller = CurriculumController(mw)
    controller._regeneration_fallback_curriculum = curriculum

    controller.on_skeleton_err("模型响应超时")

    assert mw._curriculum is curriculum
    assert mw._curriculum_view.course_errors == []
    assert mw._curriculum_view.preserved_regeneration_failures == [
        (
            "复盘路线生成失败: 模型响应超时\n"
            "当前项目证据已经保留，重新生成即可从这里继续。",
            False,
        )
    ]
    assert "原课程和学习进度已保留" in mw._status_label.text
    db.close()


def test_regenerate_keeps_current_route_when_progress_write_does_not_stop(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class _StuckProgressWorker:
        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            pass

        def wait(self, timeout_ms: int) -> bool:
            assert timeout_ms == 5000
            return False

    project = tmp_path / "project"
    project.mkdir()
    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(project), project.name)
    mw._project_root = project
    mw._project_epoch = 1
    mw._model_epoch = 1
    mw._retired_project_workers = []
    curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(project),
        generated_at="2026-07-23T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="当前路线")],
    )
    mw._curriculum = curriculum
    controller = CurriculumController(mw)
    controller._progress_workers["lesson-1:correct"] = _StuckProgressWorker()
    started: list[bool] = []
    controller.kick_off_skeleton_worker = lambda: started.append(True)

    controller.regenerate_curriculum()

    assert mw._curriculum is curriculum
    assert started == []
    assert mw._status_label.text == (
        "当前学习记录仍在保存 · 保存完成后再重新编排路线"
    )
    db.close()


def test_current_lesson_failure_cancels_background_prefetch(monkeypatch, tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    class RunningWorker:
        def __init__(self, *, user_facing: bool) -> None:
            self._user_facing = user_facing
            self.stop_requested = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            self.stop_requested = True

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=3,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
    )
    current = RunningWorker(user_facing=True)
    prefetch = RunningWorker(user_facing=False)
    mw._lesson_workers = {
        "lesson-1": current,
        "lesson-2": prefetch,
    }
    controller = CurriculumController(mw)

    controller.on_lesson_detail_err("lesson-1", "timeout")

    assert not current.stop_requested
    assert prefetch.stop_requested
    assert mw._curriculum.prefetch_suppressed == ["lesson-1"]
    restored = curriculum_planner.load_curriculum(3)
    assert restored is not None
    assert restored.prefetch_suppressed == ["lesson-1"]
    assert mw._curriculum_view.lesson_errors == [("lesson-1", "timeout")]


def test_explicit_lesson_retry_clears_user_facing_failure_suppression(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=4,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="当前关卡")],
        prefetch_suppressed=["lesson-1"],
    )
    mw._chat_ctrl = type(
        "ChatControllerStub",
        (),
        {"build_user_profile": lambda self: {}},
    )()
    controller = CurriculumController(mw)
    started: list[tuple[str, bool]] = []

    class Worker:
        def __init__(self, *_args, **_kwargs) -> None:
            self._running = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self._running

        def start(self) -> None:
            self._running = True

        class Signal:
            def connect(self, _slot) -> None:
                return None

        progress = Signal()
        finished_ok = Signal()
        finished_err = Signal()

    monkeypatch.setattr("debrief.app.workers.LessonDetailWorker", Worker)
    controller.prefetch_ahead = lambda *args, **kwargs: None

    controller.on_lesson_open_requested("lesson-1")
    started.append(("lesson-1", mw._lesson_workers["lesson-1"]._user_facing))

    assert started == [("lesson-1", True)]
    assert mw._curriculum.prefetch_suppressed == []
    restored = curriculum_planner.load_curriculum(4)
    assert restored is not None
    assert restored.prefetch_suppressed == []


def test_answer_submission_cancels_speculative_lesson_prefetch(monkeypatch) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    class RunningPrefetch:
        _user_facing = False

        def __init__(self) -> None:
            self.stop_requested = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return True

        def request_stop(self) -> None:
            self.stop_requested = True

    class GradeWorker:
        class Signal:
            def connect(self, _slot) -> None:
                return None

        progress = Signal()
        finished_ok = Signal()
        finished_err = Signal()

        def __init__(self, *_args, **_kwargs) -> None:
            self.started = False

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self.started

        def start(self) -> None:
            self.started = True

    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(code="print(42)")
    mw._curriculum = Curriculum(
        project_id=5,
        project_path="/tmp/project",
        generated_at="2026-07-20T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="当前关卡"),
            LessonSpec(id="lesson-2", title="下一关"),
        ],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    prefetch = RunningPrefetch()
    mw._lesson_workers = {"lesson-2": prefetch}
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    monkeypatch.setattr("debrief.app.workers.GradeWorker", GradeWorker)
    controller = CurriculumController(mw)

    controller.on_exercise_submitted("lesson-1#0", "42")

    assert prefetch.stop_requested
    assert mw._grade_workers["lesson-1#0"].started


def test_scheduled_grade_worker_blocks_duplicate_submission(monkeypatch) -> None:
    from debrief.app import workers
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    class _Signal:
        def __init__(self) -> None:
            self._slot = None

        def connect(self, slot) -> None:
            self._slot = slot

        def emit(self, *args) -> None:
            assert self._slot is not None
            self._slot(*args)

    class ScheduledGradeWorker:
        instances = []

        def __init__(self, _router, lesson_key, _exercise, answer) -> None:
            self.lesson_key = lesson_key
            self.answer = answer
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.instances.append(self)

        def isRunning(self) -> bool:  # noqa: N802 - models Qt's start race
            return False

        def isFinished(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return False

        def start(self) -> None:
            return None

    monkeypatch.setattr(workers, "GradeWorker", ScheduledGradeWorker)
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _curriculum: None)
    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(code="print(42)")
    mw._curriculum = Curriculum(
        project_id=5,
        project_path="/tmp/project",
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="当前关卡")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    controller = CurriculumController(mw)

    controller.on_exercise_submitted("lesson-1#0", "first answer")
    controller.on_exercise_submitted("lesson-1#0", "second answer")

    assert len(ScheduledGradeWorker.instances) == 1
    assert ScheduledGradeWorker.instances[0].answer == "first answer"
    assert exercise.user_answer == "first answer"
    assert mw._grade_workers["lesson-1#0"] is ScheduledGradeWorker.instances[0]

    ScheduledGradeWorker.instances[0].finished_err.emit("lesson-1#0", "timeout")
    controller.on_exercise_submitted("lesson-1#0", "third answer")

    assert len(ScheduledGradeWorker.instances) == 2
    assert ScheduledGradeWorker.instances[1].answer == "third answer"
    assert exercise.user_answer == "third answer"


def test_interrupted_grade_restores_answer_as_retryable(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-16T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(user_answer="B")],
            )
        },
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="validating",
        checkpoint_index=1,
        micro_goal="正在验证答案",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        beat="validating",
        checkpoint_index=1,
    )
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.on_lesson_open_requested("lesson-1")

        state = db.get_learning_node_state(mw._project_id, "lesson-1")
        run = db.get_learning_quest_run(mw._project_id, "lesson-1")
        assert state is not None and state["state"] == "predicting"
        assert run is not None and run["beat"] == "grading_interrupted"
        assert mw._curriculum_view.grade_failures == [
            (
                "lesson-1#0",
                "上次判分因应用退出而中断。答案已经保留，请重新判分。",
            )
        ]
    finally:
        db.close()


def test_waiting_model_grade_without_cached_answer_requires_reentry(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise()])},
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="observing",
        checkpoint_index=1,
        micro_goal="等待模型判分",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        beat="waiting_model_grade",
        checkpoint_index=1,
    )
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.on_lesson_open_requested("lesson-1")

        state = db.get_learning_node_state(mw._project_id, "lesson-1")
        run = db.get_learning_quest_run(mw._project_id, "lesson-1")
        assert state is not None and state["state"] == "observing"
        assert state["checkpoint_index"] == 1
        assert run is not None and run["beat"] == "lesson_opened"
        assert run["checkpoint_index"] == 1
        assert mw._curriculum_view.grade_failures == [
            (
                "lesson-1#0",
                "上次待判答案未能从旧课程缓存恢复。"
                "请在当前检查点重新作答。",
            )
        ]

        mw._curriculum_view.grade_failures.clear()
        controller.on_lesson_open_requested("lesson-1")
        assert mw._curriculum_view.grade_failures == []
    finally:
        db.close()


def test_uncached_interrupted_grade_waits_for_detail_before_restoring_checkpoint(
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-26T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="异步入口")],
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="observing",
        checkpoint_index=0,
        micro_goal="等待模型判分",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        beat="waiting_model_grade",
        checkpoint_index=1,
    )
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.on_lesson_open_requested("lesson-1")

        assert mw._curriculum_view.grade_failures == []

        controller.on_lesson_detail_ok(
            "lesson-1",
            LessonDetail(exercises=[Exercise()]),
        )

        assert mw._curriculum_view.shown_lessons == ["lesson-1"]
        assert mw._curriculum_view.grade_failures == [
            (
                "lesson-1#0",
                "上次待判答案未能从旧课程缓存恢复。"
                "请在当前检查点重新作答。",
            )
        ]
        state = db.get_learning_node_state(mw._project_id, "lesson-1")
        run = db.get_learning_quest_run(mw._project_id, "lesson-1")
        assert state is not None and state["state"] == "observing"
        assert state["checkpoint_index"] == 1
        assert run is not None and run["beat"] == "lesson_opened"
        assert run["checkpoint_index"] == 1
    finally:
        db.close()


def test_pending_repair_is_resumed_but_existing_unanswered_repair_is_not_duplicated() -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="等待点")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="wrong")])},
    )
    controller = CurriculumController(mw)
    resumed: list[str] = []
    controller._maybe_kick_retry = resumed.append

    controller._resume_pending_repair("lesson-1")
    assert resumed == ["lesson-1#0"]

    mw._curriculum.details["lesson-1"].exercises.append(Exercise(repair_for=0))
    resumed.clear()
    controller._resume_pending_repair("lesson-1")
    assert resumed == []


def test_opening_archived_lesson_does_not_rewrite_observing_state(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口", status="completed")],
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="archived",
        micro_goal="保持这条记忆",
    )
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller.on_lesson_open_requested("lesson-1")
        row = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert row is not None and row["state"] == "archived"
    finally:
        db.close()


def test_due_concept_marks_matching_route_for_review(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-11T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="异步入口",
            status="completed",
            concept_refs=["异步任务"],
        )],
    )
    try:
        db.upsert_user_concept_v3("异步任务", 1, source_project_id=mw._project_id)
        db.schedule_concept_review(
            mw._project_id,
            "异步任务",
            1,
            practiced_at="2026-07-01T00:00:00",
        )

        CurriculumController(mw)._sync_game_states()

        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None
        assert node["state"] == "review_due"
        assert node["micro_goal"] == "确认记忆仍然有效"
        assert mw._curriculum_view.game_states[0]["state"] == "review_due"
    finally:
        db.close()


def test_due_review_never_unlocks_unfinished_later_lesson(tmp_path) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-11T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="入口", status="current"),
            LessonSpec(
                id="lesson-2",
                title="异步调用",
                status="pending",
                concept_refs=["异步任务"],
            ),
            LessonSpec(id="lesson-3", title="验证", status="pending"),
        ],
    )
    try:
        db.upsert_user_concept_v3("异步任务", 1, source_project_id=mw._project_id)
        db.schedule_concept_review(
            mw._project_id,
            "异步任务",
            1,
            practiced_at="2026-07-01T00:00:00",
        )
        db.upsert_learning_node_state(
            project_id=mw._project_id,
            lesson_id="lesson-2",
            part=1,
            state="review_due",
        )

        CurriculumController(mw)._sync_game_states()

        states = {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        }
        assert states == {
            "lesson-1": "available",
            "lesson-2": "locked-risk",
            "lesson-3": "locked-risk",
        }
    finally:
        db.close()


def test_sync_game_states_prunes_obsolete_route_without_losing_learning_history(
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.engine.learning_progress import record_grade

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-24T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="入口", status="current"),
            LessonSpec(id="lesson-2", title="验证", status="pending"),
        ],
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="local-1",
        part=1,
        state="archived",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="local-1",
        beat="lesson_complete",
    )
    record_grade(
        db,
        project_id=mw._project_id,
        lesson_key="local-1#0",
        grade="correct",
        occurred_at="2026-07-24T09:00:00",
    )
    try:
        CurriculumController(mw)._sync_game_states()

        assert {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        } == {
            "lesson-1": "available",
            "lesson-2": "locked-risk",
        }
        assert db.list_learning_quest_runs(mw._project_id) == []
        assert db.get_learning_progress()["total_xp"] == 10
        assert db.list_learning_events()[0]["lesson_id"] == "local-1#0"
        assert {
            row["lesson_id"] for row in mw._curriculum_view.game_states
        } == {"lesson-1", "lesson-2"}
    finally:
        db.close()


def test_sync_game_states_rolls_back_partial_route_and_keeps_visible_state(
    monkeypatch,
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(
        str(tmp_path / "project"),
        "project",
    )
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-31T10:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="入口", status="current"),
            LessonSpec(id="lesson-2", title="验证", status="pending"),
        ],
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-stale",
        part=1,
        state="archived",
    )
    db.upsert_learning_quest_run(
        project_id=mw._project_id,
        lesson_id="lesson-stale",
        beat="lesson_complete",
    )
    visible_before = [{"lesson_id": "previous-route", "state": "available"}]
    mw._curriculum_view.game_states = visible_before
    original_upsert = db.upsert_learning_node_state
    attempts = 0

    def fail_second_route_write(**kwargs) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise OSError("simulated route sync interruption")
        original_upsert(**kwargs)

    monkeypatch.setattr(
        db,
        "upsert_learning_node_state",
        fail_second_route_write,
    )
    try:
        CurriculumController(mw)._sync_game_states()

        assert attempts == 2
        assert {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        } == {"lesson-stale": "archived"}
        assert [
            row["lesson_id"]
            for row in db.list_learning_quest_runs(mw._project_id)
        ] == ["lesson-stale"]
        assert mw._curriculum_view.game_states is visible_before
        assert mw._curriculum_view.daily_quests == []
        assert mw._status_label.text == (
            "课程路线状态同步失败 · 已保留上次完整进度，"
            "重新打开课程即可重试"
        )
    finally:
        db.close()


def test_due_review_waits_for_missing_detail_then_retries_storage_failure(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    source = Exercise(
        intro="trace 会拿到什么？",
        code="trace = await agent.read_history(project)",
        expected_output="历史记录",
        grade="correct",
    )
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-31T00:00:00",
        skeleton=[
            LessonSpec(
                id="lesson-1",
                title="等待历史读取",
                status="completed",
                concept_refs=["异步任务"],
            )
        ],
        details={},
    )
    db.upsert_learning_node_state(
        project_id=mw._project_id,
        lesson_id="lesson-1",
        part=1,
        state="review_due",
        support_level=0,
        checkpoint_index=0,
        micro_goal="完成间隔复习",
    )
    save_attempts = 0

    def save_review(_curriculum) -> bool:
        nonlocal save_attempts
        save_attempts += 1
        return save_attempts > 1

    monkeypatch.setattr(
        curriculum_planner,
        "save_curriculum",
        save_review,
    )
    controller = CurriculumController(mw)
    opened: list[str] = []
    controller.kick_lesson_detail = (
        lambda lesson_id, **_kwargs: opened.append(lesson_id)
    )
    controller.prefetch_ahead = lambda *_args, **_kwargs: None

    try:
        controller.on_lesson_open_requested("lesson-1")

        assert opened == ["lesson-1"]
        assert save_attempts == 0
        mw._curriculum.details["lesson-1"] = LessonDetail(exercises=[source])
        opened.clear()

        controller.on_lesson_open_requested("lesson-1")

        exercises = mw._curriculum.details["lesson-1"].exercises
        assert exercises == [source]
        assert opened == []
        assert mw._status_label.text == "复习检查点未保存 · 本次复习尚未开始"
        assert mw._curriculum_view.retry_capped == [
            (
                "lesson-1",
                "复习检查点没有安全写入磁盘，尚未开始本次复习。"
                "请检查磁盘空间或应用数据目录权限后重新进入课程。",
            )
        ]

        controller.on_lesson_open_requested("lesson-1")

        exercises = mw._curriculum.details["lesson-1"].exercises
        assert len(exercises) == 2
        assert exercises[1].review
        assert exercises[1].checkpoint_role == "review"
        assert opened == ["lesson-1"]
        assert save_attempts == 2
    finally:
        db.close()


def test_due_lesson_creates_persisted_review_checkpoint_and_completes_it(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="等待历史读取",
            status="completed",
            concept_refs=["异步任务"],
        )],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            intro="trace 会拿到什么？",
            code="trace = await agent.read_history(project)",
            expected_output="历史记录",
            grade="correct",
        )])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    db.upsert_user_concept_v3("异步任务", 2, source_project_id=mw._project_id)
    db.schedule_concept_review(
        mw._project_id,
        "异步任务",
        2,
        practiced_at="2026-07-01T00:00:00",
    )
    controller = CurriculumController(mw)
    controller.kick_lesson_detail = lambda *args, **kwargs: None
    controller.prefetch_ahead = lambda *args, **kwargs: None
    try:
        controller._sync_game_states()
        controller.on_lesson_open_requested("lesson-1")
        controller._ensure_review_exercise("lesson-1")

        exercises = mw._curriculum.details["lesson-1"].exercises
        assert len(exercises) == 2
        assert exercises[1].review
        assert exercises[1].checkpoint_role == "review"
        assert exercises[1].grade == ""
        assert db.get_learning_node_state(mw._project_id, "lesson-1")["state"] == "review_due"
        assert [event for event, _message in mw._curriculum_view.learning_events] == ["review_due"]

        restored = curriculum_planner.load_curriculum(mw._project_id)
        assert restored is not None
        assert restored.details["lesson-1"].exercises[1].review
        assert restored.details["lesson-1"].exercises[1].checkpoint_role == "review"
        assert restored.details["lesson-1"].exercises[1].user_answer == ""

        controller.on_grade_ok("lesson-1#1", "correct", "记忆仍然有效")

        assert db.get_mastery_level("异步任务") == 3
        assert db.get_due_reviews(mw._project_id, "2099-01-01T00:00:00") == []
        node = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert node is not None and node["state"] == "archived"
        assert mw._curriculum_view.review_completions == ["lesson-1#1"]
    finally:
        db.close()


def test_review_advances_only_the_review_checkpoint_concepts(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-22T00:00:00",
        skeleton=[LessonSpec(
            id="lesson-1",
            title="异步任务复习",
            status="completed",
            concept_refs=["await", "event_loop"],
        )],
        details={"lesson-1": LessonDetail(exercises=[
            Exercise(concept_refs=["await"], grade="correct"),
            Exercise(
                checkpoint_role="review",
                concept_refs=["await"],
                review=True,
            ),
        ])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    for concept in ("await", "event_loop"):
        db.upsert_user_concept_v3(concept, 2, source_project_id=mw._project_id)
        db.schedule_concept_review(
            mw._project_id,
            concept,
            2,
            practiced_at="2026-07-01T00:00:00",
        )
    try:
        CurriculumController(mw).on_grade_ok(
            "lesson-1#1",
            "correct",
            "等待点仍然记得",
        )

        assert db.get_mastery_level("await") == 3
        assert db.get_mastery_level("event_loop") == 2
        due = db.get_due_reviews(mw._project_id, "2099-01-01T00:00:00")
        assert [row["concept_name"] for row in due] == ["event_loop"]
    finally:
        db.close()


def test_submitted_answer_is_cached_before_grade_worker_finishes(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app import workers
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    class _Signal:
        def connect(self, _callback) -> None:
            pass

    class _PendingGradeWorker:
        def __init__(self, *args, **kwargs) -> None:
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def start(self) -> None:
            pass

    monkeypatch.setattr(workers, "GradeWorker", _PendingGradeWorker)
    mw = _DummyMainWindow(home_widget=None)
    mw._router = object()
    mw._grade_workers = {}
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise()])},
    )

    CurriculumController(mw).on_exercise_submitted("lesson-1#0", "先等待，再接住结果")

    restored = curriculum_planner.load_curriculum(7)
    assert restored is not None
    assert restored.details["lesson-1"].exercises[0].user_answer == "先等待，再接住结果"


def test_unsubmitted_draft_is_cached_without_advancing_course(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-30T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise()])},
    )

    CurriculumController(mw).on_exercise_draft_changed(
        "lesson-1#0",
        "先找到程序入口",
    )

    restored = curriculum_planner.load_curriculum(7)
    assert restored is not None
    exercise = restored.details["lesson-1"].exercises[0]
    assert exercise.draft_answer == "先找到程序入口"
    assert exercise.user_answer == ""
    assert mw._grade_workers == {}
    assert mw._curriculum_view.learning_events == []


def test_unsubmitted_draft_save_failure_does_not_claim_recovery(
    monkeypatch,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    save_results = iter((False, True))
    save_calls = []

    def save_curriculum(_value) -> bool:
        save_calls.append(_value)
        return next(save_results)

    monkeypatch.setattr(curriculum_planner, "save_curriculum", save_curriculum)
    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise()
    mw._curriculum = Curriculum(
        project_id=7,
        project_path="/tmp/project",
        generated_at="2026-07-30T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )

    controller = CurriculumController(mw)
    controller.on_exercise_draft_changed(
        "lesson-1#0",
        "尚未提交的答案",
    )

    assert exercise.draft_answer == ""
    assert exercise.user_answer == ""
    assert mw._status_label.text == "草稿未保存 · 当前输入仍在页面中，请检查磁盘空间"
    assert mw._grade_workers == {}

    controller.on_exercise_draft_changed(
        "lesson-1#0",
        "尚未提交的答案",
    )

    assert len(save_calls) == 2
    assert exercise.draft_answer == "尚未提交的答案"


def test_submit_does_not_start_grading_when_answer_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app import workers
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    started: list[bool] = []

    class _UnexpectedGradeWorker:
        def __init__(self, *args, **kwargs) -> None:
            started.append(True)

    monkeypatch.setattr(workers, "GradeWorker", _UnexpectedGradeWorker)
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise()
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )

    controller = CurriculumController(mw)
    controller.on_exercise_submitted("lesson-1#0", "先等待，再接住结果")

    assert exercise.user_answer == ""
    assert exercise.draft_answer == "先等待，再接住结果"
    assert started == []
    assert mw._grade_workers == {}
    assert mw._curriculum_view.learning_events == []
    assert mw._curriculum_view.grade_failures == [
        (
            "lesson-1#0",
            "当前答案仍在输入框，但没有安全写入磁盘，暂不继续判分。"
            "请检查磁盘空间或应用数据目录权限后重新提交。",
        )
    ]
    assert mw._status_label.text == "答案未保存 · 当前关卡未推进"


def test_submit_without_model_does_not_claim_saved_when_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    mw = _DummyMainWindow(home_widget=None)
    mw._cfg["api_key"] = ""
    mw._router.config.api_key = ""
    exercise = Exercise()
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    controller = CurriculumController(mw)

    controller.on_exercise_submitted("lesson-1#0", "我的答案")

    assert exercise.user_answer == ""
    assert exercise.draft_answer == "我的答案"
    assert controller._pending_model_submission is None
    assert mw._curriculum_view.model_required == []
    assert mw._curriculum_view.grade_failures
    assert mw._status_label.text == "答案未保存 · 当前关卡未推进"


def test_grade_result_does_not_advance_when_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    mw = _DummyMainWindow(home_widget=None)
    exercise = Exercise(user_answer="我的答案")
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    progress: list[tuple] = []
    controller._record_grade_progress = lambda *args, **kwargs: progress.append(args)

    controller.on_grade_ok("lesson-1#0", "correct", "判断正确")

    assert exercise.grade == ""
    assert exercise.feedback == ""
    assert exercise.graded_at == ""
    assert mw._curriculum_view.applied == []
    assert progress == []
    assert mw._curriculum_view.grade_failures == [
        (
            "lesson-1#0",
            "模型已经返回结果，但判分记录没有安全写入磁盘，"
            "本次不会计入进度。请检查磁盘空间或应用数据目录权限后重新判分。",
        )
    ]
    assert mw._status_label.text == "判分结果未保存 · 学习进度未推进"


def test_grade_result_receipt_recovers_exact_answer_without_model_call(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import (
        CurriculumController,
        _grade_answer_sha256,
        _grade_exercise_sha256,
    )
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: True)
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    exercise = Exercise(
        type="predict_output",
        intro="这段代码输出什么？",
        code="print(42)",
        expected_output="42",
        user_answer="42",
        runtime_status="passed",
    )
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-1#0",
        exercise_sha256=_grade_exercise_sha256(exercise),
        answer_sha256=_grade_answer_sha256("42"),
        grade="correct",
        feedback="判断正确",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    progress: list[tuple] = []
    controller._record_grade_progress = (
        lambda *args, **kwargs: progress.append((args, kwargs))
    )

    controller._reconcile_grade_result_receipts()

    assert exercise.grade == "correct"
    assert exercise.feedback == "判断正确"
    assert mw._curriculum_view.applied == [
        ("lesson-1#0", "correct", "判断正确")
    ]
    assert progress[0][1]["interactive"] is False
    assert progress[0][1]["recovered"] is True
    assert db.get_grade_result_receipt(project_id, "lesson-1#0") is None
    db.close()


def test_grade_result_receipt_is_rejected_when_answer_changed(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import (
        CurriculumController,
        _grade_answer_sha256,
        _grade_exercise_sha256,
    )
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    exercise = Exercise(
        code="print(42)",
        expected_output="42",
        user_answer="43",
    )
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-1#0",
        exercise_sha256=_grade_exercise_sha256(exercise),
        answer_sha256=_grade_answer_sha256("42"),
        grade="correct",
        feedback="旧答案正确",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    controller = CurriculumController(mw)

    controller._reconcile_grade_result_receipts()

    assert exercise.grade == ""
    assert mw._curriculum_view.applied == []
    assert db.get_grade_result_receipt(project_id, "lesson-1#0") is None
    db.close()


def test_grade_result_receipt_is_rejected_when_exercise_changed(
    tmp_path,
) -> None:
    from debrief.app.curriculum_controller import (
        CurriculumController,
        _grade_answer_sha256,
        _grade_exercise_sha256,
    )
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    old_exercise = Exercise(code="print(41)", expected_output="41")
    current_exercise = Exercise(
        code="print(42)",
        expected_output="42",
        user_answer="42",
    )
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-1#0",
        exercise_sha256=_grade_exercise_sha256(old_exercise),
        answer_sha256=_grade_answer_sha256("42"),
        grade="correct",
        feedback="旧题结果",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[current_exercise])},
    )

    CurriculumController(mw)._reconcile_grade_result_receipts()

    assert current_exercise.grade == ""
    assert db.get_grade_result_receipt(project_id, "lesson-1#0") is None
    db.close()


def test_stale_project_grade_waits_in_receipt_then_recovers_in_original_project(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import (
        CurriculumController,
        _grade_answer_sha256,
        _grade_exercise_sha256,
    )
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: True)
    db = DB(tmp_path / "debrief.sqlite3")
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_project = db.upsert_project(str(first_root), "first")
    second_project = db.upsert_project(str(second_root), "second")
    exercise = Exercise(
        code="print(42)",
        expected_output="42",
        user_answer="42",
        runtime_status="passed",
    )
    first_curriculum = Curriculum(
        project_id=first_project,
        project_path=str(first_root),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = first_project
    mw._project_root = first_root
    mw._curriculum = first_curriculum
    controller = CurriculumController(mw)
    worker = SimpleNamespace()
    controller._stamp_project_worker(worker)
    db.upsert_grade_result_receipt(
        project_id=first_project,
        lesson_key="lesson-1#0",
        exercise_sha256=_grade_exercise_sha256(exercise),
        answer_sha256=_grade_answer_sha256("42"),
        grade="correct",
        feedback="判断正确",
    )

    mw._project_epoch = 1
    mw._project_id = second_project
    mw._project_root = second_root
    mw._curriculum = None
    controller.reset_project_context()
    controller._dispatch_grade_success(
        worker,
        "lesson-1#0",
        "correct",
        "判断正确",
    )

    assert mw._curriculum_view.applied == []
    assert db.get_grade_result_receipt(first_project, "lesson-1#0") is not None

    mw._project_epoch = 2
    mw._project_id = first_project
    mw._project_root = first_root
    mw._curriculum = first_curriculum
    mw._curriculum_view.curriculum = first_curriculum
    controller.reset_project_context()
    controller._record_grade_progress = lambda *_args, **_kwargs: None
    controller._reconcile_grade_result_receipts()

    assert exercise.grade == "correct"
    assert mw._curriculum_view.applied == [
        ("lesson-1#0", "correct", "判断正确")
    ]
    assert db.get_grade_result_receipt(first_project, "lesson-1#0") is None
    db.close()


def test_grade_result_receipt_remains_when_curriculum_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import (
        CurriculumController,
        _grade_answer_sha256,
        _grade_exercise_sha256,
    )
    from debrief.data.db import DB
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    db = DB(tmp_path / "debrief.sqlite3")
    project_id = db.upsert_project(str(tmp_path / "project"), "project")
    exercise = Exercise(code="print(42)", user_answer="42")
    db.upsert_grade_result_receipt(
        project_id=project_id,
        lesson_key="lesson-1#0",
        exercise_sha256=_grade_exercise_sha256(exercise),
        answer_sha256=_grade_answer_sha256("42"),
        grade="correct",
        feedback="判断正确",
    )
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = project_id
    mw._curriculum = Curriculum(
        project_id=project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-29T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[exercise])},
    )
    controller = CurriculumController(mw)

    controller._reconcile_grade_result_receipts()

    assert exercise.grade == ""
    assert db.get_grade_result_receipt(project_id, "lesson-1#0") is not None
    assert mw._curriculum_view.grade_failures
    db.close()


def test_generated_lesson_is_not_published_when_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    mw = _DummyMainWindow(home_widget=None)
    previous = LessonDetail(content_md="旧课程")
    recovery = [{
        "source_index": 0,
        "exercise": {
            "checkpoint_role": "understanding",
            "user_answer": "先找入口",
        },
    }]
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": previous},
        recovery_activity={"lesson-1": recovery},
    )
    controller = CurriculumController(mw)

    controller.on_lesson_detail_ok(
        "lesson-1",
        LessonDetail(
            content_md="新课程",
            exercises=[Exercise(checkpoint_role="understanding")],
        ),
    )

    assert mw._curriculum.details["lesson-1"] is previous
    assert mw._curriculum.recovery_activity["lesson-1"] == recovery
    assert mw._curriculum_view.shown_lessons == []
    assert len(mw._curriculum_view.lesson_errors) == 1
    assert "没有安全写入磁盘" in mw._curriculum_view.lesson_errors[0][1]


def test_generated_repair_is_rolled_back_when_cache_write_fails(
    monkeypatch, tmp_path,
) -> None:
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine import curriculum_planner
    from debrief.engine.curriculum_planner import (
        Curriculum,
        Exercise,
        LessonDetail,
        LessonSpec,
    )

    monkeypatch.setattr(curriculum_planner, "save_curriculum", lambda _value: False)
    mw = _DummyMainWindow(home_widget=None)
    original = Exercise(
        grade="wrong",
        checkpoint_role="understanding",
        concept_refs=["await"],
    )
    detail = LessonDetail(exercises=[original])
    mw._curriculum = Curriculum(
        project_id=7,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-25T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": detail},
    )
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = 1

    controller.on_retry_ok(
        "lesson-1#0",
        Exercise(type="predict_output", intro="修复题"),
    )

    assert detail.exercises == [original]
    assert controller._retry_count["lesson-1"] == 0
    assert controller._pending_model_retry_key == "lesson-1#0"
    assert mw._curriculum_view.retry_failures == [(
        "lesson-1",
        "修复题已经生成，但没有安全写入磁盘。"
        "当前答案和错题证据仍然保留，可以重试。",
    )]
    assert mw._status_label.text == "修复题未保存 · 当前错题证据已保留"


def test_retry_continues_after_support_level_reaches_cap(monkeypatch) -> None:
    from debrief.app import workers
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    levels: list[int] = []

    class _Signal:
        def connect(self, _callback) -> None:
            pass

    class _RetryWorker:
        def __init__(self, *args, retry_level: int, **kwargs) -> None:
            levels.append(retry_level)
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()

        def isRunning(self) -> bool:  # noqa: N802
            return True

        def start(self) -> None:
            pass

    monkeypatch.setattr(workers, "ExerciseRetryWorker", _RetryWorker)
    mw = _DummyMainWindow(home_widget=None)
    mw._router = object()
    mw._curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="入口")],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="wrong")])},
    )
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = controller._MAX_SUPPORT_LEVEL

    controller._maybe_kick_retry("lesson-1#0")

    assert levels == [controller._MAX_SUPPORT_LEVEL]
    assert controller._retry_count["lesson-1"] == controller._MAX_SUPPORT_LEVEL
    assert mw._curriculum_view.retry_capped == []


def test_max_support_repair_surfaces_evidence_decomposition_after_new_question(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    mw = _DummyMainWindow(home_widget=None)
    mw._curriculum = Curriculum(
        project_id=1,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-16T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="等待点", concept_refs=["await"])],
        details={"lesson-1": LessonDetail(exercises=[Exercise(
            grade="wrong",
            concept_refs=["await"],
        )])},
    )
    controller = CurriculumController(mw)
    controller._retry_count["lesson-1"] = controller._MAX_SUPPORT_LEVEL

    controller.on_retry_ok(
        "lesson-1#0",
        Exercise(
            type="predict_output",
            intro="只观察等待点",
            code="result = await task",
            expected_output="任务结果",
            hint="先找 await 右侧",
            explanation="先等待 task，再把返回值交给 result，所以结果来自 task。",
        ),
    )

    assert len(mw._curriculum.details["lesson-1"].exercises) == 2
    assert mw._curriculum.details["lesson-1"].exercises[1].checkpoint_role == "repair"
    assert mw._curriculum.details["lesson-1"].exercises[1].concept_refs == ["await"]
    assert mw._curriculum_view.retry_capped == [
        (
            "lesson-1",
            "这道题已经缩到一个代码行为。先把证据拆成“哪一行先发生、"
            "结果去了哪里”，再回到当前微练习；已有进度不会丢。",
        )
    ]


def test_course_quests_persist_ordered_unlocks(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="入口", part=1, status="current"),
            LessonSpec(id="lesson-2", title="调用", part=1, status="pending"),
            LessonSpec(id="lesson-3", title="验证", part=2, status="pending"),
        ],
        details={"lesson-1": LessonDetail(exercises=[Exercise(grade="correct")])},
    )
    try:
        controller = CurriculumController(mw)
        controller._sync_game_states()
        states = {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        }
        assert states == {
            "lesson-1": "available",
            "lesson-2": "locked-risk",
            "lesson-3": "locked-risk",
        }

        mw._curriculum.skeleton[0].status = "completed"
        controller.on_lesson_completed("lesson-1")
        states = {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        }
        assert states == {
            "lesson-1": "archived",
            "lesson-2": "available",
            "lesson-3": "locked-risk",
        }
    finally:
        db.close()


def test_learning_signal_reacts_to_wrong_answer() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)
    controller._show_learning_event("answer_wrong", support_level=1)

    assert mw._curriculum_view.learning_events == [
        ("answer_wrong", "答案与证据有分叉。找到第一个不一致点，问题就会缩小。")
    ]


def test_learning_signal_shrinks_task_after_repeated_miss() -> None:
    from debrief.app.curriculum_controller import CurriculumController

    mw = _DummyMainWindow(home_widget=None)
    controller = CurriculumController(mw)

    controller._show_learning_event("answer_wrong", support_level=2)
    assert mw._curriculum_view.learning_events == [
        ("answer_wrong", "先别重做整题。只看当前证据与答案第一次分叉的位置。")
    ]


def test_curriculum_controller_uses_replay_assist_copy() -> None:
    source = (
        Path(__file__).resolve().parents[1]
        / "src/debrief/app/curriculum_controller.py"
    ).read_text(encoding="utf-8")

    assert "执行顺序和结果去向拆开" in source
    assert "可以让 AI" not in source
    assert "讲清楚思路" not in source
    assert "直接讲解这道题" not in source


def test_beginner_journey_repairs_a_miss_then_unlocks_only_the_next_quest(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from debrief.app.curriculum_controller import CurriculumController
    from debrief.app import workers
    from debrief.data.db import DB
    from debrief.engine.curriculum_planner import Curriculum, Exercise, LessonDetail, LessonSpec

    class _Signal:
        def __init__(self) -> None:
            self.callback = None

        def connect(self, callback) -> None:
            self.callback = callback

        def emit(self, *args) -> None:
            assert self.callback is not None
            self.callback(*args)

    class _GradeWorker:
        outcomes = [
            ("wrong", "你把创建任务当成已经拿到结果。回到 await 这一行再看一次。"),
            ("correct", "这次你准确找到了等待对象和结果去向。"),
        ]

        def __init__(self, router, lesson_key, exercise, user_answer) -> None:
            self.lesson_key = lesson_key
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()

        def isRunning(self) -> bool:  # noqa: N802
            return False

        def start(self) -> None:
            grade, feedback = self.outcomes.pop(0)
            self.finished_ok.emit(self.lesson_key, grade, feedback)

    class _RetryWorker:
        def __init__(self, router, lesson_key, curriculum, lesson_id, *args, **kwargs) -> None:
            self.lesson_key = lesson_key
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()

        def isRunning(self) -> bool:  # noqa: N802
            return False

        def start(self) -> None:
            repair = Exercise(
                type="mcq",
                intro="哪一项准确描述 await 的作用？",
                expected_output="B",
                hint="只判断当前任务会不会继续。",
                explanation="await 等待结果；结果回来后，当前任务从下一步继续。",
                options=["A. 删除任务", "B. 等待结果", "C. 关闭程序", "D. 重命名变量"],
            )
            self.finished_ok.emit(self.lesson_key, repair)

    monkeypatch.setattr(workers, "GradeWorker", _GradeWorker)
    monkeypatch.setattr(workers, "ExerciseRetryWorker", _RetryWorker)

    db = DB(tmp_path / "debrief.sqlite3")
    mw = _DummyMainWindow(home_widget=None)
    mw._db = db
    mw._project_id = db.upsert_project(str(tmp_path / "project"), "project")
    mw._router = object()
    mw._grade_workers = {}
    mw._curriculum = Curriculum(
        project_id=mw._project_id,
        project_path=str(tmp_path / "project"),
        generated_at="2026-07-12T00:00:00",
        skeleton=[
            LessonSpec(id="lesson-1", title="等待历史读取", part=1, status="current", concept_refs=["await"]),
            LessonSpec(id="lesson-2", title="接住返回结果", part=1, concept_refs=["赋值"]),
            LessonSpec(id="lesson-3", title="把结果交给路线", part=2, concept_refs=["return"]),
        ],
        details={
            "lesson-1": LessonDetail(
                exercises=[Exercise(
                    type="predict_output",
                    intro="trace 最后会保存什么？",
                    code="trace = await agent.read_history(project)",
                    expected_output="read_history 返回的历史",
                    hint="看等号左侧",
                    explanation="await 先等结果，再把它交给 trace。",
                )]
            )
        },
    )
    mw._curriculum_view.curriculum = mw._curriculum
    controller = CurriculumController(mw)
    try:
        controller._sync_game_states()
        controller._show_learning_event("lesson_opened")
        controller.on_exercise_submitted("lesson-1#0", "任务已经创建")

        exercises = mw._curriculum.details["lesson-1"].exercises
        assert [exercise.grade for exercise in exercises] == ["wrong", ""]
        assert exercises[1].repair_for == 0
        repairing = db.get_learning_node_state(mw._project_id, "lesson-1")
        assert repairing is not None and repairing["state"] == "repairing"

        controller.on_exercise_submitted("lesson-1#1", "B")
        assert [exercise.grade for exercise in exercises] == ["wrong", "correct"]
        mw._curriculum.skeleton[0].status = "completed"
        controller.on_lesson_completed("lesson-1")

        states = {
            row["lesson_id"]: row["state"]
            for row in db.list_learning_node_states(mw._project_id)
        }
        assert states == {
            "lesson-1": "archived",
            "lesson-2": "available",
            "lesson-3": "locked-risk",
        }
        assert mw._total_xp == 45
        assert [event for event, _ in mw._curriculum_view.learning_events] == [
            "lesson_opened",
            "answer_submitted",
            "answer_wrong",
            "answer_submitted",
            "repair_completed",
        ]
        assert _GradeWorker.outcomes == []
    finally:
        db.close()
