from __future__ import annotations


def test_stepper_bar_checkpoint_states(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.lesson_page import _StepperBar

    app = QApplication.instance() or QApplication([])
    stepper = _StepperBar()
    stepper.show()
    app.processEvents()

    try:
        assert stepper.accessibleName() == "课程复盘检查点"
        assert stepper._caption.text() == "当前检查点: 理解讲解与项目证据"

        stepper.set_step(1)
        assert stepper._current == 1
        assert stepper._caption.text() == "当前检查点: 用练习验证概念"
        assert theme.STATUS_MASTERED in stepper._connectors[0].styleSheet()

        stepper.set_step(2)
        assert stepper._current == 2
        assert stepper._caption.text() == "当前检查点: 归档这一课的知识路径"
    finally:
        stepper.close()


def test_lesson_page_stepper_advances_with_answer(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Exercise, LessonDetail, LessonSpec
    from debrief.ui.lesson_page import LessonPage

    app = QApplication.instance() or QApplication([])
    page = LessonPage()
    spec = LessonSpec(
        id="lesson-1",
        title="理解项目入口",
        part=2,
        concept_refs=["main", "import"],
        status="current",
    )
    detail = LessonDetail(
        content_md="## 看讲解\n\n把项目入口和调用路径连起来。",
        exercises=[
            Exercise(
                intro="入口函数是什么？",
                code="main()",
                expected_output="main",
            )
        ],
    )
    page.show_lesson(spec, detail)
    page.show()
    app.processEvents()

    try:
        assert page._stepper is not None
        assert page._stepper._current == 0

        page._on_user_submit("lesson-1", 0, "main")
        assert page._stepper._current == 1

        page.apply_grade_indexed(0, "correct", "答对了", "main", "入口已确认")
        assert page._stepper._current == 2
        assert page._stepper._caption.text() == "当前检查点: 归档这一课的知识路径"
    finally:
        page.close()
