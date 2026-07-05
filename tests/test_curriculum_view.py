from __future__ import annotations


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


def test_curriculum_sidebar_uses_repair_row_cards(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.curriculum_view import CurriculumView, _LessonListItem

    app = QApplication.instance() or QApplication([])
    view = CurriculumView()
    view._curriculum = _sample_curriculum()
    view._refresh_sidebar()
    view.show()
    app.processEvents()

    try:
        assert view._progress.format() == "1/3 已读"
        assert set(view._lesson_cards) == {"l1", "l2", "l3"}
        current_card = view._lesson_cards["l2"]
        assert current_card._status_label.text() == "当前"
        assert "3 概念" in current_card._meta_label.text()
        assert "1 证据" in current_card._meta_label.text()

        lesson_items = [
            view._sidebar.item(i)
            for i in range(view._sidebar.count())
            if isinstance(view._sidebar.item(i), _LessonListItem)
        ]
        assert len(lesson_items) == 3
        assert all(view._sidebar.itemWidget(item) is not None for item in lesson_items)
    finally:
        view.close()


def test_curriculum_sidebar_card_opens_lesson(monkeypatch) -> None:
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
        view._lesson_cards["l2"].clicked.emit("l2")
        app.processEvents()

        assert opened == ["l2"]
        assert view._active_lesson_id == "l2"
        assert view._lesson_cards["l2"]._active
        assert not view._lesson_cards["l1"]._active
    finally:
        view.close()
