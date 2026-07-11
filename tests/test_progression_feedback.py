def test_checkpoint_state_is_stable_between_boundaries() -> None:
    from debrief.engine.learning_progress import checkpoint_state

    assert checkpoint_state(0)["index"] == 1
    assert checkpoint_state(35)["progress"] == 0.35
    assert checkpoint_state(135)["index"] == 2
    assert checkpoint_state(135)["current_xp"] == 35


def test_learning_checkpoint_feedback_uses_one_shot_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.progression_feedback import LearningCheckpointFeedback

    app = QApplication.instance() or QApplication([])
    widget = LearningCheckpointFeedback()
    widget.set_award(
        {
            "teacher_id": "rowan",
            "event_type": "exercise_repaired",
            "xp": 15,
            "progress": {"total_xp": 135, "current_streak": 3},
        }
    )
    try:
        assert widget.uses_one_shot_progress_animation()
        assert not widget.uses_continuous_animation()
        assert widget._display_progress == 0.35
        assert widget.accessibleDescription() == (
            "Rowan，修复完成，获得 15 XP，连续学习 3 天，总计 135 XP"
        )
    finally:
        widget.close()
        app.processEvents()


def test_lesson_page_mounts_checkpoint_after_graded_exercise(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage
    from debrief.ui.progression_feedback import LearningCheckpointFeedback

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    page.show_lesson(
        LessonSpec(id="lesson-1", title="等待点", part=2),
        LessonDetail(
            content_md="等待结果后继续。",
            exercises=[Exercise(code="print(1)", expected_output="1")],
        ),
    )
    page.show_progress_award(
        0,
        {
            "teacher_id": "mira",
            "event_type": "exercise_correct",
            "xp": 10,
            "progress": {"total_xp": 40, "current_streak": 2},
        },
    )
    try:
        panel = page._progression_feedback_widgets[0]
        assert isinstance(panel, LearningCheckpointFeedback)
        assert page._v.indexOf(panel) == page._v.indexOf(page._exercise_widgets[0]) + 1
        assert "Mira，验证通过" in panel.accessibleDescription()
    finally:
        page.close()
        app.processEvents()


def test_checkpoint_turns_repeated_miss_into_one_small_next_step(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.progression_feedback import LearningCheckpointFeedback

    app = QApplication.instance() or QApplication([])
    widget = LearningCheckpointFeedback()
    widget.set_award(
        {
            "teacher_id": "rowan",
            "event_type": "exercise_wrong",
            "xp": 0,
            "support_level": 2,
            "progress": {"total_xp": 40, "current_streak": 2},
        }
    )
    try:
        assert widget._event_title() == "练习已自动拆小"
        assert "练习已自动拆小" in widget.accessibleDescription()
        assert widget._support_level == 2
    finally:
        widget.close()
        app.processEvents()
