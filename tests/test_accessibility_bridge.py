def test_custom_pages_expose_native_document_interfaces(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication

    from debrief.ui.accessibility_bridge import install_accessible_document_factory
    from debrief.ui.calendar_panel import CalendarPanel
    from debrief.ui.knowledge_tree_view import KnowledgeTreeView

    app = QApplication.instance() or QApplication([])
    install_accessible_document_factory()
    widgets = (KnowledgeTreeView(), CalendarPanel())
    try:
        for widget in widgets:
            interface = QAccessible.queryAccessibleInterface(widget)
            assert interface is not None
            assert interface.role() == QAccessible.Role.Document
            assert interface.text(QAccessible.Text.Name) == widget.accessibleName()
    finally:
        for widget in widgets:
            widget.close()


def test_evidence_sections_expose_only_the_selected_ax_chapter(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.accessibility_bridge import install_accessible_document_factory
    from debrief.ui.main_window import _EvidenceScrollContent

    app = QApplication.instance() or QApplication([])
    install_accessible_document_factory()
    content = _EvidenceScrollContent()
    primary = QWidget(content)
    practice = QWidget(content)
    concepts = QWidget(content)
    content.bind_accessible_sections(primary, practice, concepts)
    interface = QAccessible.queryAccessibleInterface(content)

    try:
        assert interface is not None
        assert interface.role() == QAccessible.Role.Section
        assert interface.childCount() == 1
        assert interface.child(0).object() is primary

        content.set_accessible_active_tool("practice")
        assert interface.childCount() == 1
        assert interface.child(0).object() is practice
        assert interface.indexOfChild(interface.child(0)) == 0

        content.set_accessible_active_tool("concepts")
        assert interface.childCount() == 1
        assert interface.child(0).object() is concepts

        content.set_accessible_active_tool("review")
        assert interface.childCount() == 1
        assert interface.child(0).object() is primary
    finally:
        content.close()


def test_curriculum_sections_follow_the_visible_course_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication

    from debrief.engine.curriculum_planner import Curriculum, LessonSpec
    from debrief.engine.gameful_learning import QuestBeat
    from debrief.ui.accessibility_bridge import install_accessible_document_factory
    from debrief.ui.curriculum_view import CurriculumView

    app = QApplication.instance() or QApplication([])
    install_accessible_document_factory()
    view = CurriculumView()
    view.resize(1100, 720)
    view.set_curriculum(
        Curriculum(
            project_id=1,
            project_path="/tmp/accessible-course",
            generated_at="2026-07-21T00:00:00",
            skeleton=[
                LessonSpec(id="l1", title="找到程序入口", part=1, status="current"),
                LessonSpec(id="l2", title="验证调用顺序", part=1, status="pending"),
            ],
            details={},
        )
    )
    view.set_game_states([
        {"lesson_id": "l1", "state": "available"},
        {"lesson_id": "l2", "state": "locked-risk"},
    ])
    view.show()
    app.processEvents()
    interface = QAccessible.queryAccessibleInterface(view)

    try:
        assert interface is not None
        assert interface.role() == QAccessible.Role.Section
        map_sections = view.accessible_sections()
        assert view._sidebar not in map_sections
        assert view._lesson_page not in map_sections
        assert view._quest_map._launch_dock._start_button in map_sections
        assert interface.childCount() == len(map_sections)
        assert interface.child(1).object() is view._quest_map._launch_dock._start_button

        view._open_lesson("l1", play_story=False)
        app.processEvents()
        lesson_sections = view.accessible_sections()
        assert view._sidebar in lesson_sections
        assert view._lesson_page in lesson_sections
        assert view._quest_map._launch_dock._start_button not in lesson_sections
        assert interface.childCount() == len(lesson_sections)
        assert interface.child(1).object() is view._map_btn
        assert interface.child(2).object() is view._sidebar

        view._beat_overlay.play(
            QuestBeat(
                "story_intro",
                "MISSION 01 / 02",
                "找到程序入口",
                "先读证据，再完成最小实验。",
                "focus",
                1200,
            )
        )
        view._beat_overlay._animation.setCurrentTime(
            view._beat_overlay._animation.duration()
        )
        app.processEvents()
        assert view.accessible_sections() == (view._beat_overlay,)
        assert interface.childCount() == 1
        assert interface.child(0).object() is view._beat_overlay
        overlay_interface = interface.child(0)
        assert overlay_interface.childCount() == 1
        assert overlay_interface.child(0).object() is view._beat_overlay._continue_button

        view._beat_overlay.dismiss()
        view.show_lesson_error("l1", "模型连接暂时不可用")
        app.processEvents()
        repair = view._lesson_error_route
        assert repair is not None
        lesson_sections = view.accessible_sections()
        assert view._map_btn in lesson_sections
        assert view._sidebar in lesson_sections
        assert repair in lesson_sections
        assert repair._retry_btn not in lesson_sections
        assert repair._model_btn not in lesson_sections
        assert interface.childCount() == len(lesson_sections)

        repair_interface = QAccessible.queryAccessibleInterface(repair)
        assert repair_interface is not None
        repair_children = {
            child.object()
            for index in range(repair_interface.childCount())
            if (child := repair_interface.child(index)) is not None
        }
        assert repair._retry_btn in repair_children
        assert repair._model_btn in repair_children
    finally:
        view.close()
