from __future__ import annotations

from pathlib import Path


def _sample_curriculum():
    from debrief.engine.curriculum_planner import CodeRef, Curriculum, LessonSpec

    return Curriculum(
        project_id=7,
        project_path="/tmp/demo-project",
        generated_at="2026-07-06T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="变量和赋值",
                part=1,
                concept_refs=["variable", "assignment"],
                estimated_minutes=6,
                status="completed",
            ),
            LessonSpec(
                id="l2",
                title="从项目入口理解调用路径",
                part=2,
                concept_refs=["main", "call graph", "import"],
                user_code_refs=[CodeRef(file="src/app.py", lines=[12])],
                estimated_minutes=9,
                status="current",
            ),
            LessonSpec(
                id="l3",
                title="综合复盘",
                part=4,
                concept_refs=["review"],
                estimated_minutes=5,
                status="pending",
            ),
        ],
        details={},
    )


def test_course_project_path_elides_in_the_middle_and_restores_on_resize(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _PathElideLabel

    app = QApplication.instance() or QApplication([])
    full_path = (
        "/Users/a1-6/Documents/AI-Agent-Migration/2026-06-24/"
        "agent-snapshots/hermes-agent-src"
    )
    label = _PathElideLabel(full_path)
    try:
        label.resize(250, 24)
        label.show()
        app.processEvents()

        assert "…" in label.text()
        assert label.text().startswith("/Users/")
        assert label.text().endswith("hermes-agent-src")
        assert label.fullText() == full_path
        assert label.toolTip() == full_path
        assert label.accessibleDescription() == full_path

        label.resize(1200, 24)
        app.processEvents()
        assert label.text() == full_path

        label.setText("/tmp/demo-project")
        label.resize(250, 24)
        app.processEvents()
        assert label.text() == "/tmp/demo-project"
    finally:
        label.close()


def test_curriculum_explains_when_a_new_model_needs_to_be_applied(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(_sample_curriculum())
    view.show_model_route_changed("GPT-5 Mini")
    app.processEvents()

    try:
        assert view._regen_btn.text() == "应用新模型"
        assert view._regen_btn.accessibleName() == "应用 GPT-5 Mini 重新编排课程"
        assert "当前课程保持不变" in view._learning_cue._message
        assert view._learning_cue._expression == "calm"
        assert view._learning_cue.accessibleDescription().startswith("已保存;")
        assert view._pending_model_route_name == "GPT-5 Mini"

        view.show_generating()
        app.processEvents()
        assert view._regen_btn.text() == "重新编排路线"
        assert not view._regen_btn.isEnabled()
        assert view._applying_model_route_name == "GPT-5 Mini"
        assert "正在用 GPT-5 Mini" in view._learning_cue._message

        view.set_curriculum(_sample_curriculum())
        app.processEvents()
        assert view._applying_model_route_name == ""
        assert "GPT-5 Mini 已完成课程编排" in view._learning_cue._message
        assert view._learning_cue._expression == "synced"
        assert view._learning_cue.accessibleDescription().startswith("已同步;")
        assert view._regen_btn.accessibleDescription() == "重新读取项目证据并生成完整课程地图"
    finally:
        view.close()


def test_model_setup_resume_does_not_open_a_lesson_from_the_old_project(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(_sample_curriculum())
    opened: list[str] = []
    monkeypatch.setattr(view, "_open_lesson", opened.append)
    try:
        view.resume_lesson_after_model_setup("l2")
        view.reset_project_context()
        app.processEvents()

        assert opened == []
    finally:
        view.close()


def test_course_map_exposes_unmapped_learning_activity_as_read_only_history(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QTextBrowser

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.recovery_activity = {
        "unmapped:old-entry": [
            {
                "source_lesson_title": "旧版程序入口",
                "exercise": {
                    "intro": "入口函数先做什么？",
                    "code": "def main():\n    return '<ready>'",
                    "user_answer": "先读取 <main>\n再进入调用链",
                    "grade": "partial",
                    "feedback": "还需要解释调用顺序。",
                },
            }
        ],
        "l2": [
            {
                "source_lesson_title": "仍可映射的关卡",
                "exercise": {"user_answer": "这条记录会自动恢复"},
            }
        ],
    }
    view = CurriculumView()
    view.set_curriculum(curriculum)
    app.processEvents()

    try:
        archive = view._quest_map._recovery_archive
        assert not archive.isHidden()
        assert archive._open_button.text() == "查看 1 条"
        assert "未强行并入新关卡" in archive._body.text()
        assert "旧版程序入口" in archive._archive_html()
        assert "入口函数先做什么？" in archive._archive_html()
        assert "def main():\n    return &#x27;&lt;ready&gt;&#x27;" in archive._archive_html()
        assert "先读取 &lt;main&gt;\n再进入调用链" in archive._archive_html()
        assert "white-space:pre-wrap" in archive._archive_html()
        assert "仍可映射的关卡" not in archive._archive_html()
        assert "1 条旧作答未映射" in archive.accessibleDescription()
        assert archive._open_button.focusPolicy().name == "StrongFocus"

        opened: list[QDialog] = []
        monkeypatch.setattr(QDialog, "exec", lambda dialog: opened.append(dialog) or 0)
        archive._open_archive()
        dialog = opened[0]
        browser = dialog.findChild(QTextBrowser)
        assert browser is not None
        assert browser.accessibleName() == "课程刷新前的作答详情"
        assert "}}" not in dialog.styleSheet()
        dialog_title = next(
            label
            for label in dialog.findChildren(QLabel)
            if label.text() == "课程刷新前的学习记录"
        )
        assert "#F3F1EA" in dialog_title.styleSheet()
        dialog.close()
    finally:
        view.close()


def test_curriculum_requires_exercise_evidence_before_archive(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="看懂调用路径。",
        exercises=[Exercise(grade="wrong")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    blocked: list[str] = []
    view._lesson_page.show_retry_capped = blocked.append
    completed: list[str] = []
    view.lesson_completed.connect(completed.append)

    view._on_lesson_completed("l2")

    assert completed == []
    assert curriculum.skeleton[1].status == "current"
    assert blocked == ["还差 1 个检查点。验证完成后，才会解锁下一关。"]
    view.close()
    app.processEvents()


def test_course_map_is_shown_before_current_lesson_and_locked_quest_cannot_start(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    view = CurriculumView()
    opened: list[str] = []
    view.lesson_open_requested.connect(opened.append)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "micro_goal": "保持这条记忆"},
        {"lesson_id": "l2", "state": "available", "micro_goal": "开始这条路径"},
        {"lesson_id": "l3", "state": "locked-risk", "micro_goal": "完成前一关后解锁"},
    ])

    assert opened == []
    assert view._active_lesson_id is None
    assert view._body_stack.currentIndex() == 0
    assert view._map_btn.isHidden()
    assert set(view._quest_map._nodes) == {"l1", "l2", "l3"}
    locked = view._quest_map._nodes["l3"]
    assert locked._state == "locked-risk"
    assert not locked.isEnabled()
    assert locked.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert locked.cursor().shape() == Qt.CursorShape.ArrowCursor
    assert "完成前一关后解锁" in locked.toolTip()
    assert "已锁定" in locked.accessibleName()
    assert "完成前一关后解锁" in locked.accessibleDescription()
    locked.click()
    assert opened == []
    locked_row = view._lesson_rows["l3"]
    locked_item = view._lesson_items["l3"]
    assert not locked_row.isEnabled()
    assert locked_row.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert locked_row.cursor().shape() == Qt.CursorShape.ArrowCursor
    assert "完成前一关后解锁" in locked_row.toolTip()
    assert "已锁定" in locked_row.accessibleName()
    assert not bool(locked_item.flags() & Qt.ItemFlag.ItemIsEnabled)
    assert not bool(locked_item.flags() & Qt.ItemFlag.ItemIsSelectable)
    current_body = view._body_stack.currentWidget()
    current_lesson = view._active_lesson_id
    locked_row.clicked.emit("l3")
    assert opened == []
    assert view._active_lesson_id == current_lesson
    assert view._body_stack.currentWidget() is current_body
    view._open_lesson("l3")
    assert "前一关完成后解锁" in view._learning_cue._message
    assert view._active_lesson_id == current_lesson
    assert view._body_stack.currentWidget() is current_body

    locked.set_game_state("available")
    assert locked.isEnabled()
    assert locked.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert locked.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert "已锁定" not in locked.accessibleName()
    locked_row.set_game_state("available")
    locked_item.set_game_state("available")
    assert locked_row.isEnabled()
    assert locked_row.focusPolicy() == Qt.FocusPolicy.StrongFocus
    assert bool(locked_item.flags() & Qt.ItemFlag.ItemIsEnabled)
    assert bool(locked_item.flags() & Qt.ItemFlag.ItemIsSelectable)

    view._open_lesson("l2")
    assert opened == ["l2"]
    assert view._body_stack.currentIndex() == 1
    view._map_btn.click()
    assert view._body_stack.currentWidget() is view._map_scroll
    assert view._active_lesson_id is None
    assert view._map_btn.isHidden()
    view.close()
    app.processEvents()


def test_onboarding_completion_restores_visible_course_map(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView
    from debrief.ui.onboarding_overlay import OnboardingOverlay

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1100, 720)
    view.show()
    view.set_curriculum(_sample_curriculum())
    app.processEvents()
    overlay = next(
        item for item in view.findChildren(OnboardingOverlay) if item.isVisible()
    )
    view._body_stack.setCurrentIndex(1)
    view._body_stack.hide()

    overlay._finish()
    QTest.qWait(80)

    try:
        assert view._body_stack.isVisible()
        assert view._body_stack.currentWidget() is view._map_scroll
        assert view._quest_map.isVisible()
        assert all(node.isVisible() for node in view._quest_map._nodes.values())
    finally:
        view.close()
        app.processEvents()


def test_project_reset_clears_previous_course_position(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1100, 720)
    view.show()
    first = _sample_curriculum()
    view.set_curriculum(first)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "observing"},
    ])
    view._show_course_brief()
    view._open_lesson("l2")
    app.processEvents()
    assert view._beat_overlay.isVisible()

    view.hide()
    view.reset_project_context()
    view.show()
    app.processEvents()
    assert view._beat_overlay.isHidden()
    second = Curriculum(
        project_id=8,
        project_path="/tmp/fresh-project",
        generated_at="2026-07-23T00:00:00",
        skeleton=[
            LessonSpec(
                id="l1",
                title="找到新项目入口",
                part=1,
                concept_refs=["entry"],
                estimated_minutes=5,
                status="current",
            ),
            LessonSpec(
                id="l2",
                title="理解新项目状态",
                part=1,
                concept_refs=["state"],
                estimated_minutes=5,
                status="pending",
            ),
        ],
        details={},
    )
    view.set_curriculum(second)
    view.set_game_states([
        {"lesson_id": "l1", "state": "available"},
        {"lesson_id": "l2", "state": "locked-risk"},
    ])
    view._show_course_brief()
    app.processEvents()

    try:
        brief = view._lesson_page._empty_path_field._quest
        assert view._active_lesson_id is None
        assert view._body_stack.currentWidget() is view._map_scroll
        assert brief.lesson_id == "l1"
        assert brief.position == 1
        assert brief.title == "找到新项目入口"
        assert view._game_states["l1"]["state"] == "available"
    finally:
        view.close()


def test_course_map_uses_compact_state_bound_route(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import (
        CurriculumView,
        _COURSE_ACCENT,
        _quest_chapter_palette,
    )

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1280, 820)
    view.set_curriculum(_sample_curriculum())
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.show()
    app.processEvents()

    try:
        assert view._quest_map.uses_gameplay_contrast_layer()
        assert _COURSE_ACCENT == "#A6AAA3"
        assert _quest_chapter_palette(1) == ("#9CAAA8", "#29312F", "#B7AA84")
        assert view._quest_map.uses_event_bound_world_state()
        assert view._quest_map.uses_low_power_chapter_fields()
        assert view._quest_map.uses_backend_unlock_reveal()
        assert view._quest_map.uses_one_shot_unlock_animation()
        assert not view._quest_map.uses_continuous_unlock_animation()
        assert view._quest_map._launch_dock.uses_single_next_action()
        assert view._quest_map._launch_dock.uses_persisted_quest_brief()
        assert view._quest_map._daily_pulse.uses_backend_daily_progress()
        assert view._quest_map._daily_pulse.uses_one_shot_completion_animation()
        assert not view._quest_map._daily_pulse.uses_continuous_animation()
        assert view._quest_map.minimumWidth() >= 860
        assert view._quest_map._launch_dock.height() == 144
        assert view._quest_map._launch_dock._meta.wordWrap()
        assert view._quest_map._launch_dock._meta.minimumHeight() == 28
        assert "\n核心概念  " in view._quest_map._launch_dock._meta.text()
        available = view._quest_map._nodes["l2"]
        locked = view._quest_map._nodes["l3"]
        assert available.uses_chapter_world_palette()
        assert available.uses_state_bound_beacon()
        assert available.width() > 430 and available.height() == 132
        assert available.x() == locked.x() == 54
        assert locked.y() - available.y() == 144
        assert available.anchor().y() == available.y() + 66
        assert view._quest_map._launch_dock.x() > available.geometry().right()
        assert view._quest_map._daily_pulse.x() == view._quest_map._launch_dock.x()
        assert available.isEnabled()
        assert not locked.isEnabled()
        action_style = view._quest_map._launch_dock._start_button.styleSheet()
        assert "background-color: rgba(17,20,19,246)" in action_style
        assert "rgba(156,170,168,72)" in action_style
        assert "#2563EB" not in action_style
        assert "rgba(140,183,210,92)" not in action_style
        assert "rgba(140,183,210,34)" not in action_style
        action_icon = view._quest_map._launch_dock._start_button.icon().pixmap(14, 14)
        action_icon_image = action_icon.toImage()
        visible_pixels = [
            action_icon_image.pixelColor(x, y)
            for y in range(action_icon.height())
            for x in range(action_icon.width())
            if action_icon_image.pixelColor(x, y).alpha() > 0
        ]
        assert visible_pixels
        assert max(pixel.lightness() for pixel in visible_pixels) >= 180
    finally:
        view.close()


def test_lesson_workspace_reclaims_vertical_space_without_changing_course_map(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(content_md="## 0. 从这里开始\n\n先看证据。")
    view = CurriculumView()
    view.resize(1280, 820)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.show()
    app.processEvents()

    try:
        map_header_height = view._top_wrap.height()
        assert view.uses_compact_lesson_chrome()
        assert view._command_wrap.isVisible()
        assert not view._learning_cue.is_compact()
        assert map_header_height >= 160

        view.show_lesson("l2")
        app.processEvents()

        assert view._body_stack.currentIndex() == 1
        assert view._map_btn.isVisible()
        assert not view._command_wrap.isVisible()
        assert view._learning_cue.is_compact()
        assert view._top_wrap.height() == 72
        assert view._sidebar.minimumWidth() == 370
        assert view._splitter.sizes()[0] <= 400
        assert view._body_stack.height() >= 700

        view.show_course_map()
        app.processEvents()

        assert view._body_stack.currentWidget() is view._map_scroll
        assert view._command_wrap.isVisible()
        assert not view._learning_cue.is_compact()
        assert view._top_wrap.height() >= map_header_height
    finally:
        view.close()


def test_reopening_completed_lesson_uses_archived_action_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l1"] = LessonDetail(
        content_md="## 已学内容\n\n回看这一关的项目证据。",
        exercises=[Exercise(grade="correct")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.show_lesson("l1")
    app.processEvents()

    try:
        assert view._lesson_page._action_dock is not None
        assert view._lesson_page._action_dock._next_btn.text() == "已归档"
        assert not view._lesson_page._action_dock._next_btn.isEnabled()
        assert "下一节点已经解锁" in view._lesson_page._action_dock._detail.text()
    finally:
        view.close()


def test_course_map_reveals_only_an_explicit_unlocked_quest(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(_sample_curriculum())
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])

    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Stopped
    assert view._quest_map.reveal_quest("l2")
    app.processEvents()
    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Running
    assert "第 2 关" in view._quest_map.accessibleDescription()
    view._quest_map._reveal_animation.stop()
    assert not view._quest_map.reveal_quest("l3")
    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Stopped
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    assert view._quest_map.reveal_quest("l2")
    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Stopped
    view.close()


def test_completion_waits_for_settlement_then_opens_next_lesson(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(exercises=[Exercise(grade="correct")])
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    opened_lessons: list[str] = []
    view.lesson_open_requested.connect(opened_lessons.append)

    def unlock_next(_lesson_id: str) -> None:
        view.set_game_states([
            {"lesson_id": "l1", "state": "archived"},
            {"lesson_id": "l2", "state": "archived"},
            {"lesson_id": "l3", "state": "available"},
        ])

    view.lesson_completed.connect(unlock_next)
    view._on_lesson_completed("l2")

    assert view._pending_unlock_lesson_id == "l3"
    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Stopped
    view._beat_overlay._animation.stop()
    view._on_beat_dismissed()
    app.processEvents()
    assert view._pending_unlock_lesson_id == ""
    assert view._body_stack.currentIndex() == 1
    assert view._active_lesson_id == "l3"
    assert opened_lessons == ["l3"]
    assert not view._beat_overlay.isHidden()
    assert view._beat_overlay._beat.kind == "story_intro"
    assert view._beat_overlay._continue_button.text() == "进入关卡"
    view.close()


def test_resume_after_teaching_skips_replayed_story_and_opens_checkpoint(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="## 课程讲解\n对象会保存初始化状态。",
        exercises=[Exercise(type="describe_state", intro="对象保存了什么？")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "beat": "lesson_complete"},
        {"lesson_id": "l2", "state": "observing", "beat": "checkpoint_ready"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.update_game_state(
        "l2",
        {
            "lesson_id": "l2",
            "state": "observing",
            "checkpoint_index": 0,
        },
    )
    assert view._game_states["l2"]["beat"] == "checkpoint_ready"
    played = []
    monkeypatch.setattr(view._beat_overlay, "play", played.append)

    view.resume_course_lesson("l2")
    app.processEvents()

    assert played == []
    assert view._lesson_page._teaching_complete
    assert view._lesson_page._teaching_gate is not None
    assert not view._lesson_page._teaching_gate.isVisibleTo(
        view._lesson_page._content
    )
    assert view._lesson_page._exercise_widgets[0].isVisibleTo(
        view._lesson_page._content
    )

    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "beat": "lesson_complete"},
        {"lesson_id": "l2", "state": "review_due", "beat": "lesson_complete"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view._open_lesson("l2")
    assert len(played) == 1
    assert played[0].kind == "story_intro"
    view.close()


def test_entered_lesson_skips_replayed_story_without_unlocking_checkpoint(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="## 课程讲解\n对象会保存初始化状态。",
        exercises=[Exercise(type="describe_state", intro="对象保存了什么？")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "beat": "lesson_complete"},
        {"lesson_id": "l2", "state": "observing", "beat": "lesson_opened"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    played = []
    monkeypatch.setattr(view._beat_overlay, "play", played.append)

    view.resume_course_lesson("l2")
    app.processEvents()

    assert played == []
    assert not view._lesson_page._teaching_complete
    assert view._lesson_page._teaching_gate is not None
    view.close()


def test_dismissing_first_lesson_story_emits_entered_position(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(_sample_curriculum())
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "beat": "lesson_complete"},
        {"lesson_id": "l2", "state": "observing"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    entered: list[str] = []
    view.lesson_story_entered.connect(entered.append)
    view.resize(1280, 820)
    view.show()
    app.processEvents()

    view._open_lesson("l2")
    view._beat_overlay.dismiss()
    app.processEvents()

    assert entered == ["l2"]
    view.close()


def test_hiding_course_stops_transient_motion_and_settles_saved_completion(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(exercises=[Exercise(grade="correct")])
    view = CurriculumView()
    view.resize(1280, 820)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.lesson_completed.connect(
        lambda _lesson_id: view.set_game_states([
            {"lesson_id": "l1", "state": "archived"},
            {"lesson_id": "l2", "state": "archived"},
            {"lesson_id": "l3", "state": "available"},
        ])
    )
    view.show()
    app.processEvents()

    view._on_lesson_completed("l2")
    app.processEvents()
    assert view._pending_map_return
    assert view._beat_overlay._animation.state() == QAbstractAnimation.State.Running

    view.hide()
    app.processEvents()

    assert not view._pending_map_return
    assert view._pending_unlock_lesson_id == ""
    assert view._body_stack.currentWidget() is view._map_scroll
    assert not view._beat_overlay.isVisible()
    assert not view._beat_overlay._auto_dismiss_timer.isActive()
    assert view._beat_overlay._animation.state() == QAbstractAnimation.State.Stopped
    assert view._quest_map._reveal_animation.state() == QAbstractAnimation.State.Stopped
    assert (
        view._quest_map._daily_pulse._animation.state()
        == QAbstractAnimation.State.Stopped
    )
    assert view._learning_cue._animation.state() == QAbstractAnimation.State.Stopped
    view.close()


def test_completion_persistence_rejection_keeps_lesson_open(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(exercises=[Exercise(grade="correct")])
    view = CurriculumView()
    view.set_curriculum(curriculum)
    blocked: list[str] = []
    view._lesson_page.show_retry_capped = blocked.append
    view.lesson_completed.connect(
        lambda lesson_id: view.reject_lesson_completion(
            lesson_id,
            "学习记录保存失败，当前关卡尚未归档。请重试完成本关。",
        )
    )

    view._on_lesson_completed("l2")
    app.processEvents()

    assert curriculum.skeleton[1].status != "completed"
    assert view._pending_map_return is False
    assert view._pending_unlock_lesson_id == ""
    assert not view._beat_overlay.isVisible()
    assert blocked == ["学习记录保存失败，当前关卡尚未归档。请重试完成本关。"]
    view.close()


def test_daily_quest_pulse_responds_only_to_real_progress(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _DailyQuestPulse

    app = QApplication.instance() or QApplication([])
    pulse = _DailyQuestPulse()
    pulse.show()
    pulse.set_progress({"completed": 0, "target": 1, "done": False, "current_streak": 0})
    assert pulse._animation.state() == QAbstractAnimation.State.Stopped
    assert pulse._title.text() == "今天只推进一个检查点"

    pulse.set_progress(
        {"completed": 1, "target": 1, "done": True, "current_streak": 3},
        animate=True,
    )
    app.processEvents()

    assert pulse._animation.state() == QAbstractAnimation.State.Running
    assert pulse._title.text() == "今日路线已点亮"
    assert pulse._count.text() == "1/1"
    assert pulse._streak.text() == "连续 3 天"
    assert "真实验证" in pulse.accessibleDescription()
    pulse._animation.stop()
    pulse.set_progress(
        {"completed": 1, "target": 1, "done": True, "current_streak": 3},
        animate=False,
    )
    assert pulse._animation.state() == QAbstractAnimation.State.Stopped
    pulse.close()


def test_local_course_map_explains_model_boundary(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.outline_source = "local"
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "available", "micro_goal": "开始这条路径"},
        {"lesson_id": "l2", "state": "locked-risk", "micro_goal": "完成前一关后解锁"},
        {"lesson_id": "l3", "state": "locked-risk", "micro_goal": "完成前一关后解锁"},
    ])
    view.show_course_map()

    try:
        body = view._lesson_page._empty_path_field._body.text()
        assert "本地项目索引" in body
        assert "3 关完整路线" in body
        assert "连接复盘模型后" in body
    finally:
        view.close()
        app.processEvents()


def test_course_map_brief_starts_the_persisted_current_quest(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    view = CurriculumView()
    opened: list[str] = []
    view.lesson_open_requested.connect(opened.append)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "micro_goal": "保持这条记忆"},
        {
            "lesson_id": "l2",
            "state": "repairing",
            "support_level": 2,
            "micro_goal": "范围已经缩小",
        },
        {"lesson_id": "l3", "state": "locked-risk", "micro_goal": "完成前一关后解锁"},
    ])
    view.show_course_map()

    brief = view._lesson_page._empty_path_field
    assert brief._title.text() == "从项目入口理解调用路径"
    assert brief._status_node.text() == "当前关卡 2/3"
    assert brief._goal.text() == "当前任务  范围已经缩小"
    assert brief._start_button.text() == "继续第 2 关"
    assert brief._brief_values == {
        "位置": "第 2 / 3 关",
        "项目证据": "1 处",
        "核心概念": "main / call graph / import",
        "预计": "9 分钟",
    }
    assert "核心概念: main / call graph / import" in brief.accessibleDescription()

    launch = view._quest_map._launch_dock
    assert not launch.isHidden()
    assert launch._eyebrow.text() == "下一关  2/3"
    assert launch._title.text() == "从项目入口理解调用路径"
    assert launch._goal.text() == "这一关只完成一件事：范围已经缩小"
    assert launch._start_button.text() == "继续第 2 关"
    assert "1 处证据" in launch._meta.text()
    assert "范围已经缩小" in launch.accessibleDescription()
    assert view._handoff_rail._next_step == "继续第 2 关"

    launch._start_button.click()
    assert opened == ["l2"]
    assert view._active_lesson_id == "l2"
    view.close()
    app.processEvents()


def test_uncached_current_quest_opens_model_setup_from_the_course_map(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    view = CurriculumView()
    opened: list[str] = []
    setup_requested: list[str] = []
    view.lesson_open_requested.connect(opened.append)
    view.lesson_model_setup_requested.connect(setup_requested.append)
    view.set_model_ready(True)
    view.set_model_readiness_provider(lambda: False)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived", "micro_goal": "保持这条记忆"},
        {"lesson_id": "l2", "state": "available", "micro_goal": "开始这条路径"},
        {"lesson_id": "l3", "state": "locked-risk", "micro_goal": "完成前一关后解锁"},
    ])
    view.show_course_map()

    launch = view._quest_map._launch_dock
    assert launch._start_button.text() == "选择复盘模型"
    assert launch._start_button.width() == 196
    assert "选择复盘模型后会自动回到这一关" in launch.accessibleDescription()
    assert view._handoff_rail._next_step == "选择复盘模型"

    launch._start_button.click()
    app.processEvents()

    assert opened == []
    assert setup_requested == ["l2"]
    assert view.needs_model_setup()
    assert view._body_stack.currentWidget() is view._map_scroll
    assert view._active_lesson_id is None
    assert not view._beat_overlay.isVisible()
    view.close()
    app.processEvents()


def test_uncached_current_quest_identifies_api_key_recovery_on_course_map(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    class _RecoveryConfig:
        @staticmethod
        def api_key_recovery_message() -> str:
            return "模型路线和课程进度已保留，请重新验证 API Key。"

    app = QApplication.instance() or QApplication([])
    view = CurriculumView(config=_RecoveryConfig())
    setup_requested: list[str] = []
    view.lesson_model_setup_requested.connect(setup_requested.append)
    view.set_model_readiness_provider(lambda: False)
    view.set_curriculum(_sample_curriculum())
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.show_course_map()

    launch = view._quest_map._launch_dock
    assert launch._start_button.text() == "验证 API Key"
    assert view._handoff_rail._next_step == "验证 API Key"
    assert "API Key 验证后会自动回到这一关" in launch.accessibleDescription()
    assert "模型路线和课程进度已保留" in launch.accessibleDescription()
    assert "选择复盘模型" not in launch.accessibleDescription()

    launch._start_button.click()
    app.processEvents()

    assert setup_requested == ["l2"]
    assert "API Key 验证后" in view._learning_cue._message
    assert "模型路线和课程进度已保留" in view._learning_cue._message
    view.close()
    app.processEvents()


def test_cached_current_quest_remains_available_without_model(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(content_md="已缓存课程内容。")
    view = CurriculumView()
    opened: list[str] = []
    recovery: list[bool] = []
    view.lesson_open_requested.connect(opened.append)
    view.model_setup_requested.connect(lambda: recovery.append(True))
    view.set_model_ready(False)
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "archived"},
        {"lesson_id": "l2", "state": "available"},
        {"lesson_id": "l3", "state": "locked-risk"},
    ])
    view.show_course_map()

    launch = view._quest_map._launch_dock
    assert launch._start_button.text() == "开始第 2 关"
    launch._start_button.click()
    app.processEvents()

    assert opened == ["l2"]
    assert recovery == []
    view.close()
    app.processEvents()


def test_course_map_labels_due_review_as_review_not_next_quest(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": "l1", "state": "review_due"},
        {"lesson_id": "l2", "state": "archived"},
        {"lesson_id": "l3", "state": "archived"},
    ])
    view.show_course_map()

    launch = view._quest_map._launch_dock
    assert launch._eyebrow.text() == "待复习  1/3"
    assert launch._goal.text().startswith("本次只确认一件事：")
    assert launch._start_button.text() == "复习第 1 关"
    assert "到期复习" in launch.accessibleDescription()
    assert view._handoff_rail._next_step == "复习第 1 关"
    assert "下一步 复习第 1 关" in view._handoff_rail.accessibleDescription()
    assert "下一步: 复习第 1 关" in view._handoff_rail.toolTip()
    view.close()
    app.processEvents()


def test_completed_course_handoff_does_not_claim_there_is_a_next_quest(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    for spec in curriculum.skeleton:
        spec.status = "completed"
    view = CurriculumView()
    results_requested: list[bool] = []
    view.course_results_requested.connect(lambda: results_requested.append(True))
    view.set_curriculum(curriculum)
    view.set_game_states([
        {"lesson_id": spec.id, "state": "archived"}
        for spec in curriculum.skeleton
    ])
    view.show_course_map()

    try:
        assert view._handoff_rail._next_step == "课程完成"
        assert "下一步 课程完成" in view._handoff_rail.accessibleDescription()
        assert "下一步: 课程完成" in view._handoff_rail.toolTip()
        launch = view._quest_map._launch_dock
        assert not launch.isHidden()
        assert launch._eyebrow.text() == "本轮完成"
        assert launch._title.text() == "3 关已经归档"
        assert launch._start_button.text() == "查看复盘轨迹"
        assert "复习到期后" in launch._meta.text()
        assert "下一条项目路线" in launch._meta.text()
        assert "3 关已经归档" in launch.accessibleDescription()

        launch._start_button.click()
        app.processEvents()
        assert results_requested == [True]
    finally:
        view.close()
        app.processEvents()


def test_course_map_never_exposes_internal_entry_point_key(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    lesson = LessonSpec(
        id="entry",
        title="程序从哪里开始运行",
        concept_refs=["entry_point"],
        status="current",
    )
    view = CurriculumView()
    view.set_curriculum(Curriculum(
        project_id=1,
        project_path="/tmp/internal-concept-label",
        generated_at="2026-07-24T00:00:00",
        skeleton=[lesson],
    ))
    view.set_game_states([{"lesson_id": "entry", "state": "available"}])
    view.show_course_map()

    launch = view._quest_map._launch_dock
    assert "项目启动入口" in launch._meta.text()
    assert "entry_point" not in launch._meta.text()
    assert "项目启动入口" in launch.accessibleDescription()
    assert "entry_point" not in launch.accessibleDescription()

    node = view._quest_map._nodes["entry"]
    assert "entry_point" not in node.toolTip()
    route_row = view._lesson_rows["entry"]
    assert "项目启动入口" in route_row.toolTip()
    assert "entry_point" not in route_row.toolTip()

    view.close()
    app.processEvents()


def test_curriculum_allows_archive_after_repair_chain_succeeds(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="看懂调用路径。",
        exercises=[
            Exercise(grade="wrong"),
            Exercise(grade="correct", repair_for=0),
        ],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    completed: list[str] = []
    view.lesson_completed.connect(completed.append)

    view._on_lesson_completed("l2")

    assert completed == ["l2"]
    assert curriculum.skeleton[1].status == "completed"
    view.close()
    app.processEvents()


def test_curriculum_does_not_treat_unlinked_wrong_answers_as_repaired(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="看懂调用路径。",
        exercises=[
            Exercise(grade="wrong"),
            Exercise(grade="partial"),
            Exercise(grade="correct"),
        ],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    completed: list[str] = []
    view.lesson_completed.connect(completed.append)

    view._on_lesson_completed("l2")

    assert completed == []
    view.close()
    app.processEvents()


def test_curriculum_requires_transfer_gate_for_role_aware_lesson(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="看懂调用路径。",
        exercises=[
            Exercise(grade="correct", checkpoint_role="understanding"),
            Exercise(grade="correct", checkpoint_role="practice"),
        ],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    blocked: list[str] = []
    view._lesson_page.show_retry_capped = blocked.append
    completed: list[str] = []
    view.lesson_completed.connect(completed.append)

    view._on_lesson_completed("l2")

    assert completed == []
    assert curriculum.skeleton[1].status == "current"
    assert blocked == [
        "当前关卡缺少迁移检查。请重新生成当前关卡；已有答案会保留。"
    ]
    view.close()
    app.processEvents()


def test_late_grade_updates_source_lesson_without_touching_current_lesson(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="理解项目入口。",
        exercises=[Exercise(intro="入口先做什么？", expected_output="读取配置")],
    )
    curriculum.details["l3"] = LessonDetail(
        content_md="综合迁移。",
        exercises=[Exercise(intro="迁移题", expected_output="保持当前状态")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    view._open_lesson("l2", play_story=False)
    view._open_lesson("l3", play_story=False)
    app.processEvents()

    try:
        assert view._lesson_page._current_detail is curriculum.details["l3"]

        view.apply_grade("l2#0", "correct", "入口判断正确")
        app.processEvents()

        assert curriculum.details["l2"].exercises[0].grade == "correct"
        assert curriculum.details["l2"].exercises[0].feedback == "入口判断正确"
        assert curriculum.details["l3"].exercises[0].grade == ""
        assert curriculum.details["l3"].exercises[0].feedback == ""
        assert view._lesson_page._current_detail is curriculum.details["l3"]
    finally:
        view.close()
        app.processEvents()


def test_curriculum_emits_part_completion_once_after_last_lesson(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(exercises=[Exercise(grade="correct")])
    curriculum.details["l3"] = LessonDetail(exercises=[Exercise(grade="correct")])
    view = CurriculumView()
    view.set_curriculum(curriculum)
    completed_parts: list[int] = []
    completed_lessons: list[str] = []
    view.part_completed.connect(completed_parts.append)
    view.lesson_completed.connect(completed_lessons.append)

    view._on_lesson_completed("l2")
    view._on_lesson_completed("l3")
    view._on_lesson_completed("l3")

    assert completed_parts == [2, 4]
    assert completed_lessons == ["l2", "l3"]
    view.close()
    app.processEvents()


def test_curriculum_sidebar_uses_repair_route_rows(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.curriculum_view import (
        CurriculumView,
        _CurriculumRegenerateCommandButton,
        _LessonListItem,
        _LessonNodeGlyph,
        _LessonPartHeader,
        _LessonProgressRail,
        _LessonRouteRow,
    )

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view._refresh_sidebar()
    view.show()
    app.processEvents()

    try:
        assert view._progress.format() == "1/3 关"
        assert view._progress.state_code() == ""
        assert isinstance(view._progress, _LessonProgressRail)
        assert view._progress.value() == 1
        assert view._progress.maximum() == 3
        assert view._progress.uses_source_ports()
        assert view._progress.uses_segment_endpoint_language()
        assert not view._progress.uses_graphite_progress_bow()
        assert not view._progress.uses_breathing_progress_signal()
        assert not view._progress.uses_progress_waypoint_lattice()
        assert not view._progress.uses_curriculum_progress_aperture()
        assert not view._progress.uses_twinkling_star_specks()
        assert not view._progress.uses_rotating_wire_geometry()
        view._progress.set_visual_phase(0.41)
        assert round(view._progress._phase, 2) == 0.41
        assert 190 <= view._progress.minimumWidth() <= 200
        assert isinstance(view._regen_btn, _CurriculumRegenerateCommandButton)
        assert view._regen_btn.accessibleName() == "重新编排路线"
        assert view._regen_btn.uses_source_ports()
        assert "refresh-cw" not in view._regen_btn.styleSheet()
        assert "border: 1px solid" not in view._regen_btn.styleSheet()
        assert "QProgressBar::chunk" not in view._progress.styleSheet()
        assert view._progress.accessibleDescription() == "课程闯关进度: 1 / 3 关完成"
        assert set(view._lesson_rows) == {"l1", "l2", "l3"}
        assert view._lesson_cards is view._lesson_rows
        assert not view.uses_curriculum_route_plane()
        assert view.uses_curriculum_black_field()
        assert view.uses_black_field_lumen()
        assert view.uses_low_power_motion_accents()
        assert not view.uses_twinkling_star_specks()
        assert not view.uses_rotating_wire_geometry()
        assert view.uses_quiet_curriculum_command_rows()
        assert view.uses_quiet_generation_workspace()
        assert view.uses_calm_task_console()
        current_row = view._lesson_rows["l2"]
        assert isinstance(current_row, _LessonRouteRow)
        assert current_row.objectName() == "LessonRouteRow"
        assert current_row._status_label.text() == "可开始"
        assert current_row._goal_label.text() == "下一步  开始这条路径"
        assert not current_row.uses_route_command_scan()
        assert not current_row.uses_lesson_waypoint_lane()
        assert current_row.uses_expanded_lesson_route_surface()
        assert not current_row.uses_twinkling_star_specks()
        assert not current_row.uses_rotating_wire_geometry()
        assert current_row.uses_quiet_lesson_command_rows()
        current_row.set_visual_phase(0.36)
        assert round(current_row._phase, 2) == 0.36
        assert isinstance(current_row._node, _LessonNodeGlyph)
        assert current_row._node.width() >= 54
        assert current_row._node.accessibleName() == "复盘节点 02"
        assert current_row._node.uses_source_port()
        assert current_row._node.uses_lesson_signature_glyph()
        assert current_row._node.uses_pixel_status_marker()
        assert not current_row._node.uses_lesson_route_scanner()
        current_row.set_progress("正在生成关卡", "等待流式输出")
        assert current_row._progress_label.isVisible()
        assert current_row._status_label.text() == "生成中"
        view.clear_lesson_progress("l2")
        assert not current_row._progress_label.isVisible()
        assert current_row._status_label.text() == "可开始"
        assert not current_row._node.uses_twinkling_star_specks()
        assert not current_row._node.uses_rotating_wire_geometry()
        assert not current_row.uses_pixel_title_language()
        assert current_row._title.property("debriefInterfaceTitle") is True
        assert current_row._node._signature_code == "RTE"
        assert view._lesson_rows["l1"]._node._signature_code == "VAR"
        assert "复盘节点状态" in current_row._node.accessibleDescription()
        assert "概念签名 路径" in current_row._node.accessibleDescription()
        assert "像素状态标记" in current_row._node.accessibleDescription()
        assert "第 2 部分" in current_row._meta_label.text()
        assert "3 个概念" in current_row._meta_label.text()
        assert "1 处证据" in current_row._meta_label.text()
        assert current_row._meta_label.text() == (
            "第 2 部分 · 9 分钟\n3 个概念 · 1 处证据"
        )
        assert current_row._meta_label.minimumHeight() == 30
        assert "font-size: 12px" in current_row._meta_label.styleSheet()
        assert "font-size: 12px" in current_row._progress_label.styleSheet()
        assert "font-size: 12px" in current_row._goal_label.styleSheet()
        assert "font-size: 12px" in current_row._status_label.styleSheet()
        assert "1 处证据" in current_row.accessibleDescription()
        assert current_row._status_code.isHidden()
        part_headers = [
            view._sidebar.itemWidget(view._sidebar.item(i))
            for i in range(view._sidebar.count())
            if isinstance(view._sidebar.itemWidget(view._sidebar.item(i)), _LessonPartHeader)
        ]
        assert part_headers
        assert part_headers[0].accessibleName() == "课程第 1 部分"

        lesson_items = [
            view._sidebar.item(i)
            for i in range(view._sidebar.count())
            if isinstance(view._sidebar.item(i), _LessonListItem)
        ]
        assert len(lesson_items) == 3
        assert all(item.sizeHint().height() == 170 for item in lesson_items)
        assert all(item.sizeHint().height() >= 154 for item in lesson_items)
        assert all(view._sidebar.itemWidget(item) is not None for item in lesson_items)
        assert lesson_items[1].data(Qt.ItemDataRole.AccessibleTextRole) == (
            "第 2 关: 从项目入口理解调用路径"
        )
        assert "可开始" in lesson_items[1].data(
            Qt.ItemDataRole.AccessibleDescriptionRole
        )
        assert "1 处证据" in lesson_items[1].data(
            Qt.ItemDataRole.AccessibleDescriptionRole
        )
        assert view._sidebar.minimumWidth() == 370
        assert theme.WORKSPACE_BG in view._sidebar.styleSheet()
        assert "rgba(255,255,255,14)" in view._sidebar.styleSheet()
        assert "width: 4px" in view._sidebar.styleSheet()
        assert "rgba(214,232,238,18)" in view._sidebar.styleSheet()
    finally:
        view.close()


def test_setting_same_curriculum_twice_keeps_rendered_route_widgets(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="理解入口", status="current")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    first_row = view._lesson_rows["lesson-1"]
    first_page_widget = view._lesson_page._empty_path_field

    view.set_curriculum(curriculum)

    try:
        assert view._lesson_rows["lesson-1"] is first_row
        assert view._lesson_page._empty_path_field is first_page_widget
    finally:
        view.close()


def test_setting_identical_game_states_does_not_rebuild_course_brief(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(Curriculum(
        project_id=1,
        project_path="/tmp/project",
        generated_at="2026-07-13T00:00:00",
        skeleton=[LessonSpec(id="lesson-1", title="理解入口", status="current")],
    ))
    states = [{"lesson_id": "lesson-1", "state": "available", "micro_goal": "开始"}]
    view.set_game_states(states)
    first_page_widget = view._lesson_page._empty_path_field

    view.set_game_states(states)

    try:
        assert view._lesson_page._empty_path_field is first_page_widget
    finally:
        view.close()


def test_curriculum_route_reflects_persisted_game_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view.set_game_states([
        {
            "lesson_id": "l2",
            "state": "repairing",
            "support_level": 2,
            "micro_goal": "范围已经缩小",
        }
    ])
    view._refresh_sidebar()
    try:
        row = view._lesson_rows["l2"]
        assert row._status_label.text() == "修复中"
        assert row._status_code._text == "FIX"
        assert row._goal_label.text() == "下一步  范围已经缩小"
        assert "下一步 范围已经缩小" in row.accessibleDescription()
        item = view._lesson_items["l2"]
        assert item.data(Qt.ItemDataRole.AccessibleTextRole) == (
            "第 2 关: 从项目入口理解调用路径"
        )
        assert item.data(Qt.ItemDataRole.AccessibleDescriptionRole) == (
            "修复中; 下一步 范围已经缩小; 第 2 部分 · 9 分钟 · 3 个概念 · 1 处证据"
        )
    finally:
        view.close()


def test_learning_signal_uses_one_shot_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _LearningGuideCue

    app = QApplication.instance() or QApplication([])
    cue = _LearningGuideCue()
    cue.resize(700, 80)
    cue.show()
    cue.play_event("answer_wrong")
    try:
        assert cue._motion == "reframe"
        assert cue._expression == "curious"
        assert cue.uses_event_driven_motion()
        assert cue.uses_continuous_animation()
        assert cue.uses_shared_low_power_clock()
        assert cue.uses_expression_states()
        assert cue.shows_complete_dialogue()
        assert cue.sizePolicy().horizontalPolicy().name == "Expanding"
        assert cue.minimumHeight() == 124
        assert cue._animation.state().name == "Running"
        assert cue._animation.duration() == 1800
        assert "证据" in cue._message
        assert "找证据" in cue.accessibleDescription()
        assert cue.toolTip() == cue._message
        cue._progress = 0.5
        shift, lift, scale, angle = cue._motion_pose()
        assert abs(shift) >= 7.0
        assert lift < 0.0
        assert scale > 1.03
        assert abs(angle) >= 1.0
        cue._progress = 0.0
        cue.set_animation_phase(0.0)
        cue.update()
        app.processEvents()
        resting_frame = cue.grab().toImage()
        cue._progress = 0.5
        cue.set_animation_phase(0.25)
        cue.update()
        app.processEvents()
        action_frame = cue.grab().toImage()
        assert resting_frame != action_frame

        cue._progress = 1.0
        cue.set_animation_phase(0.25)
        app.processEvents()
        idle_high_frame = cue.grab().toImage()
        cue.set_animation_phase(0.75)
        app.processEvents()
        idle_low_frame = cue.grab().toImage()
        assert idle_high_frame != idle_low_frame
        cue._progress = 1.0
        cue.set_animation_phase(0.0)
        resting_pose = cue._motion_pose()
        cue.set_animation_phase(0.5)
        breathing_pose = cue._motion_pose()
        assert breathing_pose[1] <= resting_pose[1] - 2.0
        assert breathing_pose[2] >= resting_pose[2] + 0.02
    finally:
        cue.close()


def test_learning_signal_dialogue_fits_without_elision(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFontMetrics
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _LearningGuideCue

    app = QApplication.instance() or QApplication([])
    cue = _LearningGuideCue()
    cue.resize(700, 80)
    try:
        for event in (
            "lesson_opened", "answer_submitted", "answer_correct",
            "answer_wrong", "repair_completed", "part_completed",
        ):
            cue.play_event(event)
            font = cue.font()
            font.setPointSize(12)
            bounds = QFontMetrics(font).boundingRect(
                cue.dialogue_text_rect().toRect(),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                cue._message,
            )
            assert bounds.height() <= cue.dialogue_text_rect().height()
            assert "…" not in cue._message
    finally:
        cue.close()


def test_curriculum_sidebar_route_row_opens_lesson(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view._refresh_sidebar()
    opened: list[str] = []
    view.lesson_open_requested.connect(opened.append)
    view.show()
    app.processEvents()

    try:
        view._lesson_rows["l2"].clicked.emit("l2")
        app.processEvents()

        assert opened == ["l2"]
        assert view._active_lesson_id == "l2"
        assert view._lesson_rows["l2"]._active
        assert not view._lesson_rows["l1"]._active
    finally:
        view.close()


def test_curriculum_regenerate_command_emits(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _CurriculumRegenerateCommandButton

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    emitted: list[bool] = []
    view.regenerate_requested.connect(lambda: emitted.append(True))
    view.show_error("模型返回格式错误")
    view.show()
    app.processEvents()

    try:
        assert isinstance(view._regen_btn, _CurriculumRegenerateCommandButton)
        assert view._regen_btn.isEnabled()

        view._regen_btn.click()
        assert emitted == [True]
    finally:
        view.close()


def test_curriculum_route_recovery_command_is_local_and_explicit(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _SidebarStateField

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    emitted: list[bool] = []
    view.regenerate_requested.connect(lambda: emitted.append(True))
    view.show_route_recovery_pending(
        "课程地图已保存，等待恢复学习进度。",
    )
    view.show()
    app.processEvents()

    try:
        state = view._sidebar.itemWidget(view._sidebar.item(0))
        assert isinstance(state, _SidebarStateField)
        assert state.accessibleName() == "课程地图已保存"
        assert view._progress.state_code() == "ROUTE / RECOVER"
        assert view._progress.format() == "等待恢复"
        assert view._regen_btn.text() == "继续恢复课程"
        assert view._regen_btn.isEnabled()
        assert (
            view._regen_btn.accessibleDescription()
            == "只重试本地学习进度迁移，不重新调用复盘模型"
        )

        view._regen_btn.click()
        assert emitted == [True]
    finally:
        view.close()


def test_curriculum_regeneration_success_replaces_stale_progress_cue(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    original = _sample_curriculum()
    refreshed = _sample_curriculum()
    view.set_curriculum(original)
    view.show_regenerating_preserving_course()

    try:
        assert "正在重新编排课程" in view._learning_cue._message

        view.set_curriculum(refreshed)

        assert view._learning_cue._expression == "synced"
        assert view._learning_cue.accessibleDescription().startswith("已同步;")
        assert view._learning_cue._message == (
            "课程已重新编排，当前进度、已掌握概念和历史学习记录保持不变。"
        )
        assert view._regen_btn.text() == "重新编排路线"
        assert view._regen_btn.isEnabled()
    finally:
        view.close()


def test_curriculum_model_required_offers_direct_recovery(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    emitted: list[bool] = []
    view.model_setup_requested.connect(lambda: emitted.append(True))
    view.show_model_required("连接模型后继续生成课程。")
    view.show()
    app.processEvents()

    try:
        assert view.needs_model_setup()
        assert not view._timer.isActive()
        assert not view._regen_btn.isEnabled()
        assert view._progress.format() == "等待模型"
        assert view._progress.state_code() == "MODEL / WAIT"
        assert view._lesson_page._state_action_button is not None
        assert view._lesson_page._state_action_button.text() == "选择复盘模型"
        view._lesson_page._state_action_button.click()
        assert emitted == [True]
    finally:
        view.close()


def test_curriculum_model_failure_keeps_retry_and_model_recovery(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show_model_required("连接失败，修正模型后继续。", retry_enabled=True)
    view.show()
    app.processEvents()

    try:
        assert view.needs_model_setup()
        assert view._regen_btn.isEnabled()
        assert view._lesson_page._state_action_button.text() == "选择复盘模型"
    finally:
        view.close()


def test_uncached_lesson_model_recovery_keeps_course_map(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    curriculum = _sample_curriculum()
    view.set_curriculum(curriculum)
    original_rows = list(view._lesson_rows)
    emitted: list[bool] = []
    view.model_setup_requested.connect(lambda: emitted.append(True))

    view.show_lesson_model_required(curriculum.skeleton[0].id, "连接模型后继续当前关卡。")
    view.show()
    app.processEvents()

    try:
        assert list(view._lesson_rows) == original_rows
        assert view.needs_model_setup()
        assert not view._timer.isActive()
        assert view._progress.format() == "当前关卡等待模型"
        assert view._lesson_page._state_action_button is not None
        assert view._lesson_page._state_action_button.text() == "选择复盘模型"
        assert view._lesson_page._state_action_button.parent().accessibleName() == "当前关卡等待模型"
        assert view._learning_cue._expression == "calm"
        assert view._learning_cue._message == (
            "当前关卡和进度已保留。选择复盘模型后从这里继续。"
        )
        view._lesson_page._state_action_button.click()
        assert emitted == [True]

        curriculum.details[curriculum.skeleton[0].id] = LessonDetail(
            content_md="恢复后的课程内容。",
        )
        view.show_lesson(curriculum.skeleton[0].id)
        assert not view.needs_model_setup()
        assert view._progress.format() == "1/3 关"
        assert view._progress.state_code() == ""
    finally:
        view.close()


def test_uncached_lesson_key_recovery_uses_precise_action_copy(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    curriculum = _sample_curriculum()
    view.set_curriculum(curriculum)

    view.show_lesson_model_required(
        curriculum.skeleton[0].id,
        "模型和 API Base 已保留。重新验证 API Key 后会自动继续。",
        title="API Key 需要重新验证",
        action_text="重新验证 API Key",
        progress_text="等待 API Key",
    )
    view.show()
    app.processEvents()

    try:
        assert view.needs_model_setup()
        assert view._progress.format() == "等待 API Key"
        assert view._lesson_page._state_action_button is not None
        assert view._lesson_page._state_action_button.text() == "重新验证 API Key"
        assert view._lesson_page._state_action_button.width() >= 210
        assert (
            view._lesson_page._state_action_button.parent().accessibleName()
            == "API Key 需要重新验证"
        )
        assert view._learning_cue._message == (
            "当前关卡和进度已保留。重新验证 API Key 后从这里继续。"
        )
    finally:
        view.close()


def test_cached_lesson_key_recovery_keeps_teaching_content_visible(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    curriculum = _sample_curriculum()
    curriculum.details["l2"] = LessonDetail(
        content_md="## 先看证据\n入口函数决定程序从哪里开始。",
        exercises=[Exercise(user_answer="main")],
    )
    view = CurriculumView()
    view.set_curriculum(curriculum)
    recovery: list[bool] = []
    view.model_setup_requested.connect(lambda: recovery.append(True))

    view.show_lesson_model_required(
        "l2",
        "当前答案已经保存。重新验证 API Key 后会自动继续判分。",
        title="API Key 需要重新验证",
        action_text="重新验证 API Key",
        progress_text="等待 API Key",
    )
    view.show()
    app.processEvents()

    try:
        assert view.needs_model_setup()
        assert view._active_lesson_id == "l2"
        assert view._lesson_page._current_detail is curriculum.details["l2"]
        assert len(view._lesson_page._paragraph_widgets) == 1
        assert view._lesson_page._exercise_widgets[0]._answer_input.text() == "main"
        assert view._lesson_page._state_action_button is not None
        assert view._lesson_page._state_action_button.text() == "重新验证 API Key"
        assert (
            view._lesson_page._state_action_button.parent().accessibleName()
            == "API Key 需要重新验证"
        )
        assert view._progress.format() == "等待 API Key"
        view._lesson_page._state_action_button.click()
        assert recovery == [True]
    finally:
        view.close()


def test_lesson_generation_failure_offers_retry_and_model_recovery(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _LessonRepairRoute

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    curriculum = _sample_curriculum()
    view.set_curriculum(curriculum)
    retry: list[str] = []
    model: list[bool] = []
    view.lesson_open_requested.connect(retry.append)
    view.model_setup_requested.connect(lambda: model.append(True))

    view.apply_generation_progress({
        "task": "lesson_detail",
        "lesson_id": "l2",
        "title": "正在重新连接 DeepSeek",
        "message": "等待模型响应",
        "model": "deepseek/deepseek-v4-pro",
    })
    view.show_lesson_error(
        "l2",
        "401 invalid API key",
        model_setup_required=True,
    )
    view.show()
    app.processEvents()

    try:
        route = view._lesson_error_route
        assert isinstance(route, _LessonRepairRoute)
        assert view.needs_model_setup()
        assert view._body_stack.currentIndex() == 1
        assert view._active_lesson_id == "l2"
        assert route._status_node.text() == "生成未完成"
        assert route._title_label.text() == "当前节点暂未生成"
        assert "重新连接或更换模型" in route._guidance_label.text()
        assert route._retry_btn.text() == "重新生成当前节点"
        assert route._model_btn.text() == "更换复盘模型"
        assert route._retry_btn.minimumSize().width() >= 168
        assert route._retry_btn.minimumSize().height() >= 48
        assert route._model_btn.minimumSize() == route._retry_btn.minimumSize()
        row = view._lesson_rows["l2"]
        assert row._status_label.text() == "待重试"
        assert row._status_code.text() == "RE"
        assert row._progress_label.text() == "节点生成中断 · 当前位置已保留"
        assert "正在重新连接" not in row._progress_label.text()
        assert view._progress.format() == "当前关卡待重试"
        route._model_btn.click()
        route._retry_btn.click()
        assert row._status_label.text() == "生成中"
        assert row._progress_label.text() == "正在连接复盘模型 · 准备重新生成当前节点"
        assert retry == ["l2"]
        assert model == [True]
    finally:
        view.close()


def test_transient_lesson_failure_keeps_model_configuration_ready(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.set_curriculum(_sample_curriculum())

    view.show_lesson_error(
        "l2",
        "模型连接暂时不可用",
        model_setup_required=False,
    )
    view.show()
    app.processEvents()

    try:
        assert not view.needs_model_setup()
        assert view._progress.format() == "当前关卡待重试"
    finally:
        view.close()


def test_curriculum_sidebar_state_fields(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import (
        CurriculumView,
        _LiveModelQueueRail,
        _SidebarSignalStrip,
        _SidebarStateField,
    )

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show()
    app.processEvents()

    try:
        default_item = view._sidebar.item(0)
        default_state = view._sidebar.itemWidget(default_item)
        assert isinstance(default_state, _SidebarStateField)
        assert default_state.accessibleName() == "等待项目接入"
        assert isinstance(default_state._signal_strip, _SidebarSignalStrip)
        assert not default_state._signal_strip._active
        assert default_state._signal_strip.uses_shared_micro_scene_accents()
        assert default_state._signal_strip.uses_twinkling_star_specks()
        assert default_state._signal_strip.uses_rotating_wire_geometry()

        view.show_generating()
        generating_state = view._sidebar.itemWidget(view._sidebar.item(0))
        assert isinstance(generating_state, _SidebarStateField)
        assert generating_state.accessibleName() == "debrief 正在生成课程地图"
        assert generating_state._signal_strip._active
        assert generating_state._signal_strip.uses_shared_micro_scene_accents()
        assert generating_state.uses_quiet_generation_workspace()
        assert generating_state.uses_calm_task_console()
        assert generating_state.minimumHeight() >= 230
        assert isinstance(generating_state._live_queue, _LiveModelQueueRail)
        assert generating_state._live_queue.isVisible()
        assert generating_state._live_queue.uses_live_model_queue()
        assert generating_state._live_queue.uses_backend_progress_binding()
        assert generating_state._live_queue.uses_twinkling_star_specks()
        assert generating_state._live_queue.uses_rotating_wire_geometry()
        assert generating_state._live_queue.uses_quiet_generation_workspace()
        assert generating_state._live_queue.uses_calm_task_console()
        assert generating_state._live_queue.minimumHeight() >= 108

        view.show_refreshing_project_evidence()
        refreshing_state = view._sidebar.itemWidget(view._sidebar.item(0))
        assert isinstance(refreshing_state, _SidebarStateField)
        assert refreshing_state.accessibleName() == "正在更新项目证据"
        assert not refreshing_state._signal_strip._active
        assert not refreshing_state._live_queue.isVisible()
        assert view._progress.format() == "更新本地证据"
        assert (
            view._regen_btn.accessibleDescription()
            == "正在比对本地代码变化；不会调用复盘模型"
        )
        assert view._lesson_page._thinking_indicator is not None
        assert view._lesson_page._thinking_indicator._preset == "source_refresh"
        assert (
            view._lesson_page._thinking_indicator._title_label.text()
            == "debrief 正在更新项目证据"
        )
        assert "复盘模型" in view._lesson_page._thinking_indicator._subtitle_label.text()
        assert "不会" in view._lesson_page._thinking_indicator._subtitle_label.text()

        view.show_error("模型返回格式错误")
        error_state = view._sidebar.itemWidget(view._sidebar.item(0))
        assert isinstance(error_state, _SidebarStateField)
        assert error_state.accessibleName() == "复盘路线生成中断"
        assert not error_state._signal_strip._active
    finally:
        view.close()


def test_curriculum_generation_progress_updates_live_queue(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _LiveModelQueueRail, _SidebarStateField

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show_generating()
    view.show()
    app.processEvents()

    try:
        event = {
            "task": "skeleton",
            "title": "Claude Opus 4.6 正在返回复盘路线",
            "message": "已接收 1420 字符, 正在拼接 lesson JSON。",
            "model": "anthropic/claude-opus-4-6",
            "chars": 1420,
            "queue": [
                {"code": "01", "label": "扫描证据", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "接收路线", "state": "active"},
                {"code": "04", "label": "解析缓存", "state": "pending"},
            ],
        }
        view.apply_generation_progress(event)
        app.processEvents()

        state = view._sidebar.itemWidget(view._sidebar.item(0))
        assert isinstance(state, _SidebarStateField)
        assert state.accessibleName() == "Claude Opus 4.6 正在返回复盘路线"
        queue = state._live_queue
        assert isinstance(queue, _LiveModelQueueRail)
        assert queue._entries[2]["state"] == "active"
        assert state.uses_quiet_generation_workspace()
        assert state.uses_calm_task_console()
        assert queue.uses_quiet_generation_workspace()
        assert queue.uses_calm_task_console()
        assert "Claude Opus 4.6" in queue.accessibleDescription()
        assert queue.live_model_label() == "LIVE / CLAUDE OPUS 4.6"
        assert "DEEPSEEK" not in queue.live_model_label()
        assert "Claude Opus 4.6 正在返回复盘路线" in queue.accessibleDescription()
        assert "1420 字符" in queue.accessibleDescription()
    finally:
        view.close()


def test_live_model_queue_names_official_and_relay_models(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _LiveModelQueueRail

    app = QApplication.instance() or QApplication([])
    queue = _LiveModelQueueRail()
    try:
        for route, expected in (
            ("openai/gpt-5-mini", "LIVE / GPT-5 MINI"),
            ("gemini/gemini-3.5-flash", "LIVE / GEMINI 3.5 FLASH"),
            ("openai/custom-recap", "LIVE / CUSTOM-RECAP"),
            ("deepseek/deepseek-v4-pro", "LIVE / DEEPSEEK V4 PRO"),
        ):
            queue.apply_generation_progress({"model": route, "title": "生成课程"})
            assert queue.live_model_label() == expected
    finally:
        queue.close()


def test_curriculum_lesson_detail_progress_reaches_sidebar_row(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view._refresh_sidebar()
    view.show()
    app.processEvents()

    try:
        view.apply_generation_progress({
            "task": "lesson_detail",
            "lesson_id": "l3",
            "title": "DeepSeek 正在生成节点内容",
            "message": "已接收 1200 字符，正在拼接节点说明、证据引用和练习。",
            "model": "deepseek/deepseek-v4-pro",
        })
        app.processEvents()

        row = view._lesson_rows["l3"]
        assert row.uses_backend_progress_binding()
        assert not row._progress_label.isHidden()
        assert "DeepSeek 正在生成节点内容" in row._progress_label.text()
        assert row._status_label.text() == "生成中"
        assert row._status_code.text() == "DE"
        assert "已接收 1200 字符" in row.accessibleDescription()
    finally:
        view.close()


def test_curriculum_view_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show()
    app.processEvents()

    try:
        assert not view._timer.isActive()
        from debrief.ui import theme

        assert theme.WORKSPACE_BG in view._sidebar.styleSheet()
        assert "QSplitter::handle" in view._splitter.styleSheet()
    finally:
        view.close()


def test_curriculum_motion_starts_only_while_visible(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show_generating("正在接收真实模型进度")
    try:
        view.show()
        app.processEvents()
        assert view._timer.isActive()
        assert view._learning_cue._animation.state().name == "Running"
        assert view._learning_cue._motion == "observe"
        assert view._timer.interval() == 800
        state = view._sidebar_state_field
        assert state is not None
        assert not view._handoff_rail._timer.isActive()
        assert not state._signal_strip._timer.isActive()
        assert not state._live_queue._timer.isActive()
        phases = (
            view._phase,
            view._learning_cue._ambient_phase,
            view._handoff_rail._phase,
            state._signal_strip._phase,
            state._live_queue._phase,
        )
        QTest.qWait(900)
        app.processEvents()
        assert view._phase > phases[0]
        assert view._learning_cue._ambient_phase > phases[1]
        assert view._handoff_rail._phase > phases[2]
        assert state._signal_strip._phase > phases[3]
        assert state._live_queue._phase > phases[4]

        view.set_curriculum(_sample_curriculum())
        view.show_course_map()
        map_phase = view._quest_map._phase
        row_phase = view._lesson_rows["l2"]._phase
        view._advance_background()
        assert view._quest_map._phase > map_phase
        assert view._lesson_rows["l2"]._phase == row_phase

        view._body_stack.setCurrentIndex(1)
        map_phase = view._quest_map._phase
        row_phase = view._lesson_rows["l2"]._phase
        view._advance_background()
        assert view._quest_map._phase == map_phase
        assert view._lesson_rows["l2"]._phase > row_phase

        view.hide()
        app.processEvents()
        assert not view._timer.isActive()
    finally:
        view.close()


def test_project_handoff_rail_keeps_long_project_identity_readable(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import _ProjectHandoffRail

    app = QApplication.instance() or QApplication([])
    rail = _ProjectHandoffRail()
    rail.resize(340, 62)
    rail.set_paths(
        "/tmp/quant-New-project-2",
        "/tmp/previous-research-project",
    )
    rail.set_next_step("继续第 12 关")
    rail.show()
    app.processEvents()

    try:
        assert rail.sizePolicy().horizontalPolicy().name == "Expanding"
        assert "quant-New-project-2" in rail.accessibleDescription()
        assert "previous-research-project" in rail.toolTip()
        assert "继续第 12 关" in rail.accessibleDescription()
        display_name, value_width = rail._display_value(
            "quant-New-project-2",
            available_width=rail.width() - 1,
            active=True,
        )
        assert display_name == "quant-New-project-2"
        assert value_width >= 160
        next_step, next_step_width = rail._display_value(
            "继续第 12 关",
            available_width=rail.width() - 1,
            active=False,
        )
        assert next_step == "继续第 12 关"
        assert next_step_width >= 96
        assert rail.grab().size().width() == 340
    finally:
        rail.close()


def test_curriculum_sidebar_no_project_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _SidebarStateField

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.show_no_project()
    view.show()
    app.processEvents()

    try:
        item = view._sidebar.item(0)
        field = view._sidebar.itemWidget(item)
        assert isinstance(field, _SidebarStateField)
        assert field.accessibleName() == "还没有可复盘的项目"
        assert not view._lesson_rows
    finally:
        view.close()


def test_curriculum_lesson_error_uses_repair_route(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import (
        CurriculumView,
        _LessonRepairRoute,
        _LessonRepairSignal,
        _LessonRetryCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view._refresh_sidebar()
    opened: list[str] = []
    view.lesson_open_requested.connect(opened.append)
    view.show_lesson_error("l2", "模型返回格式错误")
    view.show()
    app.processEvents()

    try:
        route = view._lesson_error_route
        assert isinstance(route, _LessonRepairRoute)
        assert route.accessibleName() == "复盘节点恢复源线"
        assert view._body_stack.currentIndex() == 1
        assert view._active_lesson_id == "l2"
        assert route._status_node.text() == "生成未完成"
        assert route._status_node.accessibleName() == "复盘节点恢复状态源节点"
        assert route._status_node.property("debriefInterfaceTitle") is True
        assert route._title_label.property("debriefInterfaceTitle") is True
        assert isinstance(route._signal, _LessonRepairSignal)
        assert route._signal.accessibleName() == "复盘节点恢复源线"
        assert route._signal.uses_source_ports()
        assert not route._signal.uses_shared_micro_scene_accents()
        assert not route._signal.uses_twinkling_star_specks()
        assert not route._signal.uses_rotating_wire_geometry()
        assert isinstance(route._retry_btn, _LessonRetryCommandButton)
        assert route._retry_btn.accessibleName() == "重新生成当前节点"
        assert route._retry_btn.uses_source_ports()
        assert "PRIMARY_BTN_QSS" not in route._retry_btn.styleSheet()
        assert "white" not in route._retry_btn.styleSheet().lower()
        assert route._lesson_label.text() == "从项目入口理解调用路径"
        assert "模型返回格式错误" in route._reason_label.text()
        assert "没有通过质量检查" in route._guidance_label.text()
        assert "模型返回格式错误" in route.accessibleDescription()
        assert set(view._lesson_rows) == {"l1", "l2", "l3"}

        route._retry_btn.click()
        app.processEvents()

        assert opened == ["l2"]
    finally:
        view.close()


def test_lesson_failure_guidance_matches_the_actual_model_failure() -> None:
    from debrief.ui.curriculum_view import _lesson_failure_guidance

    assert "规定时间" in _lesson_failure_guidance("模型响应超时，自动重试后仍未完成。")
    assert "当前繁忙" in _lesson_failure_guidance("429 模型服务请求较多")
    assert "没有恢复连接" in _lesson_failure_guidance("503 模型连接暂时不可用")
    assert "质量检查" in _lesson_failure_guidance("模型返回 JSON 结构不完整")
    assert "学习位置" in _lesson_failure_guidance("未知错误")


def test_curriculum_view_source_ports_do_not_use_round_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/curriculum_view.py"
    ).read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "drawRoundedRect" not in source
    assert "addRoundedRect" not in source
    assert "radius=" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source
    assert "LessonRowCard" not in source
    assert "SidebarStateCard" not in source
    assert "_SidebarStateCard" not in source
    assert "state card" not in source
    assert "state cards" not in source
    assert "badge" not in source
    assert "Badge" not in source
    assert "badge_fill" not in source
    assert "border-radius" not in source
    assert "border-left" not in source
    assert "_paint_product_surface" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "product" not in source
    assert "Product" not in source
    assert "LessonIssue" not in source
    assert "_lesson_error_card" not in source
    assert "修复卡" not in source


def test_curriculum_view_does_not_expose_internal_route_jargon() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/curriculum_view.py"
    ).read_text(encoding="utf-8")

    for jargon in (
        "DEBRIEF / LEARNING SIGNAL",
        "REPLAY ROUTE",
        "NEXT MISSION",
        "DAILY SIGNAL",
        "PROJECT ROUTE",
        "SIGNAL FIELD",
    ):
        assert jargon not in source
    assert "lower_path" not in source
    assert "upper_path" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "QProgressBar" not in source
    assert "QProgressBar::chunk" not in source
    assert "uses_graphite_progress_bow" in source
    assert "uses_breathing_progress_signal" in source
    assert "uses_progress_waypoint_lattice" in source
    assert "_paint_progress_waypoint_lattice" in source
    assert "_lesson_signature" in source
    assert "uses_lesson_signature_glyph" in source
    assert "uses_lesson_route_scanner" in source
    assert "uses_lesson_waypoint_lane" in source
    assert "uses_expanded_lesson_route_surface" in source
    assert "_paint_lesson_waypoint_lane" in source
    assert "uses_route_command_scan" in source
    assert "_paint_route_scanner" in source
    assert "_paint_curriculum_route_plane" in source
    assert "uses_curriculum_route_plane" in source
    assert "_paint_curriculum_black_field" in source
    assert "uses_curriculum_black_field" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "_paint_curriculum_motion_accents" in source
    assert "uses_low_power_motion_accents" in source
    assert "uses_calm_task_console" in source
    assert "paint_micro_scene_accents" in source
    assert "uses_shared_micro_scene_accents" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "_paint_wire_prism" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "视图 → 我的 agent" not in source
    assert "底部 Debrief Route" not in source
    assert "底部「项目记忆」" in source
    assert "_paint_source_scan_spine" in source
    assert "uses_source_ports" in source
    assert "段落追问" not in source
    assert "证据追问" not in source
    assert "继续追问" not in source
    assert "REPAIR NODE" not in source
    assert "RECOVERY NODE" in source
    assert "课程节点修复源线" not in source
    assert "课程节点恢复源线" not in source
    assert "复盘节点恢复源线" in source
    assert "左侧修复路径" not in source
    assert "左侧复盘路径已保留" not in source
    assert "左侧复盘路线已保留" in source
    assert "课程 cockpit" not in source
    assert "AI 正在设计课程路径" not in source
    assert "沿着修复路径上课" not in source
    assert '("FIX",' not in source
    assert '("LESSON",' not in source
    assert "一次只推进一个检查点" in source
    assert "段落复盘提问" not in source


def test_quest_beat_waits_for_explicit_keyboard_continue(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    blocking_states: list[bool] = []
    overlay.blocking_changed.connect(blocking_states.append)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "story_intro", "MISSION 01 / 03", "找到异步入口",
            "先读证据，再完成最小实验。", "focus", 1800,
        ),
    )
    QTest.qWait(900)
    app.processEvents()

    assert overlay.isVisible()
    assert overlay._continue_button.isVisible()
    assert overlay._continue_button.text() == "进入关卡"
    assert overlay._continue_button.accessibleDescription() == (
        "找到异步入口。先读证据，再完成最小实验。"
    )
    assert overlay._continue_button.hasFocus()
    assert blocking_states == [True]

    QTest.keyClick(overlay._continue_button, Qt.Key.Key_Return)
    app.processEvents()
    assert not overlay.isVisible()
    assert blocking_states[-1] is False
    host.close()


def test_blocking_quest_beat_first_input_finishes_reveal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "story_intro", "MISSION 01 / 03", "找到异步入口",
            "先读证据，再完成最小实验。", "focus", 1800,
        ),
    )
    app.processEvents()

    assert overlay.isVisible()
    assert not overlay._continue_button.isVisible()

    QTest.mouseClick(
        overlay,
        Qt.MouseButton.LeftButton,
        pos=QPoint(overlay.width() - 24, overlay.height() - 24),
    )
    app.processEvents()

    assert overlay.isVisible()
    assert overlay._progress == 1.0
    assert overlay._continue_button.isVisible()
    assert overlay._continue_button.hasFocus()

    QTest.mouseClick(
        overlay,
        Qt.MouseButton.LeftButton,
        pos=QPoint(overlay.width() - 24, overlay.height() - 24),
    )
    app.processEvents()

    assert not overlay.isVisible()
    host.close()


def test_quest_beat_uses_plain_chinese_labels_and_neutral_graphite_field(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import (
        _QuestBeatOverlay,
        _quest_eyebrow_text,
        _quest_stage_label,
    )

    assert _quest_eyebrow_text("MISSION 02 / 05") == "第 2 / 5 关"
    assert _quest_eyebrow_text("MISSION COMPLETE") == "本关完成"
    assert _quest_stage_label("OBSERVE") == "观察"
    assert _quest_stage_label("NEXT ROUTE") == "下一关"

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "story_intro", "MISSION 02 / 05", "变量如何保存项目状态",
            "先读证据，再完成最小实验。", "bright", 1200,
        ),
    )
    app.processEvents()
    image = overlay.grab().toImage()
    backdrop = image.pixelColor(8, 8)

    assert max(backdrop.red(), backdrop.green(), backdrop.blue()) - min(
        backdrop.red(), backdrop.green(), backdrop.blue()
    ) <= 2
    host.close()


def test_blocking_quest_beat_first_frame_keeps_visible_content(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "story_intro", "MISSION 02 / 05", "验证恢复顺序",
            "先读证据，再完成最小实验。", "focus", 1800,
        ),
    )
    app.processEvents()
    image = overlay.grab().toImage()
    content_pixels = sum(
        1
        for y in range(12, image.height() - 12, 2)
        for x in range(12, image.width() - 12, 2)
        if image.pixelColor(x, y).lightness() >= 80
    )

    assert overlay._animation.startValue() == 0.0
    assert content_pixels >= 500
    host.close()


def test_blocking_quest_beat_publishes_native_accessibility_lifecycle(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    events: list[tuple[object, QAccessible.Event]] = []
    monkeypatch.setattr(
        QAccessible,
        "updateAccessibility",
        lambda event: events.append((event.object(), event.type())),
    )
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()

    overlay.play(
        QuestBeat(
            "story_intro", "MISSION 01 / 03", "找到程序入口",
            "先读证据，再完成最小实验。", "focus", 1800,
        ),
    )
    overlay._animation.setCurrentTime(overlay._animation.duration())
    app.processEvents()

    assert overlay.objectName() == "QuestBeatOverlay"
    assert overlay._continue_button.objectName() == "QuestBeatContinueButton"
    assert (overlay, QAccessible.Event.ObjectShow) in events
    assert (overlay, QAccessible.Event.ObjectReorder) in events
    assert (overlay._continue_button, QAccessible.Event.ObjectShow) in events
    assert (overlay._continue_button, QAccessible.Event.Focus) in events

    overlay.dismiss()
    app.processEvents()
    assert (overlay._continue_button, QAccessible.Event.ObjectHide) in events
    assert (overlay, QAccessible.Event.ObjectHide) in events
    host.close()


def test_blocking_quest_beat_isolates_background_course_content(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1100, 720)
    view.show()
    app.processEvents()

    view._beat_overlay.play(
        QuestBeat(
            "story_intro", "MISSION 01 / 03", "找到程序入口",
            "先读证据，再完成最小实验。", "focus", 1800,
        ),
    )
    view._beat_overlay._animation.setCurrentTime(view._beat_overlay._animation.duration())
    app.processEvents()

    assert view._top_wrap.isHidden()
    assert view._body_stack.isHidden()
    assert view._beat_overlay.isVisible()
    assert view._beat_overlay._continue_button.hasFocus()
    assert "进入关卡后" in view.accessibleDescription()

    view._beat_overlay.dismiss()
    app.processEvents()
    assert not view._top_wrap.isHidden()
    assert not view._body_stack.isHidden()
    assert view.accessibleDescription() == "浏览按项目证据生成的课程地图和当前学习关卡"
    view.close()
    view.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_transient_quest_feedback_keeps_course_content_available(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1100, 720)
    view.show()
    view.show_quest_feedback("correct")
    app.processEvents()

    assert not view._top_wrap.isHidden()
    assert not view._body_stack.isHidden()
    assert view._beat_overlay.uses_transient_feedback()
    view._beat_overlay.dismiss()
    view.close()
    view.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_repair_quest_feedback_waits_for_visible_repair_action(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view.resize(1100, 720)
    view.show()
    view.show_quest_feedback("wrong")
    view._beat_overlay._animation.setCurrentTime(
        view._beat_overlay._animation.duration()
    )
    app.processEvents()

    assert view._top_wrap.isHidden()
    assert view._body_stack.isHidden()
    assert view._beat_overlay.is_blocking_beat()
    assert view._beat_overlay._continue_button.isVisible()
    assert view._beat_overlay._continue_button.text() == "开始修复"
    assert view._beat_overlay._continue_button.hasFocus()

    view._beat_overlay.dismiss()
    app.processEvents()
    assert not view._top_wrap.isHidden()
    assert not view._body_stack.isHidden()
    view.close()
    view.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_checkpoint_beat_auto_dismisses_without_second_continue(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "checkpoint_clear", "EVIDENCE LOCKED", "这一点，你证实了",
            "项目证据和判断已经对齐。", "success", 1050,
        ),
    )
    QTest.qWait(520)
    app.processEvents()

    assert overlay.isVisible()
    assert overlay.uses_transient_feedback()
    assert overlay.uses_open_cinematic_field()
    assert overlay.uses_tone_bound_feedback_world()
    assert overlay.uses_compact_route_pulse()
    panel = overlay._panel_rect()
    assert panel.width() >= 1000 and panel.height() == 128
    image = overlay.grab().toImage()
    panel_edge = image.pixelColor(int(panel.left() + 3), int(panel.center().y()))
    assert max(panel_edge.red(), panel_edge.green(), panel_edge.blue()) < 40
    assert not overlay.is_blocking_beat()
    assert not overlay._continue_button.isVisible()
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    QTest.qWait(700)
    app.processEvents()
    assert not overlay.isVisible()
    host.close()


def test_lesson_complete_beat_keeps_explicit_next_quest_action(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "lesson_complete", "MISSION COMPLETE", "关卡完成",
            "证据已归档，下一关已经解锁。", "bright", 1200,
            ("app.py:L2", "异步等待 · 新场景迁移通过", "验证任务恢复顺序"),
            ("EVIDENCE", "MASTERY", "NEXT ROUTE"),
            "继续下一关",
        ),
    )
    QTest.qWait(820)
    app.processEvents()

    assert overlay.isVisible()
    assert overlay.is_blocking_beat()
    assert overlay.uses_sequential_settlement_reveal()
    overlay._set_progress(0.23)
    assert overlay.visible_settlement_stage_count() == 0
    overlay._set_progress(0.24)
    assert overlay.visible_settlement_stage_count() == 1
    overlay._set_progress(0.50)
    assert overlay.visible_settlement_stage_count() == 2
    overlay._set_progress(0.76)
    assert overlay.visible_settlement_stage_count() == 3
    assert overlay._continue_button.isVisible()
    assert overlay._continue_button.text() == "继续下一关"
    assert overlay.accessibleDescription().endswith(
        "代码证据：app.py:L2；掌握结果：异步等待 · 新场景迁移通过；下一关：验证任务恢复顺序"
    )
    assert "下一关：验证任务恢复顺序" in (
        overlay._continue_button.accessibleDescription()
    )
    overlay.dismiss()
    host.close()


def test_lesson_complete_beat_reduced_motion_opens_final_state_immediately(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.curriculum_view import _QuestBeatOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1100, 720)
    overlay = _QuestBeatOverlay(host)
    overlay.setGeometry(host.rect())
    host.show()
    overlay.play(
        QuestBeat(
            "lesson_complete", "MISSION COMPLETE", "关卡完成",
            "证据已归档，下一关已经解锁。", "bright", 1200,
            ("app.py:L2", "异步等待 · 新场景迁移通过", "验证任务恢复顺序"),
            ("EVIDENCE", "MASTERY", "NEXT ROUTE"),
            "继续下一关",
        ),
    )
    app.processEvents()

    assert overlay._animation.state() == QAbstractAnimation.State.Stopped
    assert overlay.visible_settlement_stage_count() == 3
    assert overlay._continue_button.isVisible()
    assert overlay._continue_button.text() == "继续下一关"
    overlay.dismiss()
    host.close()
