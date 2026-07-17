def test_quest_celebration_uses_one_shot_knowledge_route(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.quest_celebration import QuestCelebrationOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1200, 760)
    host.show()
    overlay = QuestCelebrationOverlay(host)
    overlay.show_celebration(2)
    app.processEvents()

    try:
        assert overlay.isVisible()
        assert overlay._part == 2
        assert overlay._animation.state().name == "Running"
        assert overlay.uses_one_shot_motion()
        assert not overlay.uses_continuous_motion()
        assert overlay.uses_knowledge_route_celebration()
        overlay._animation.setCurrentTime(overlay._animation.duration())
        app.processEvents()
        assert not overlay.isVisible()

        overlay.show_celebration(4, course_complete=True)
        assert overlay.isVisible()
        assert overlay._course_complete
        assert overlay.accessibleDescription().startswith("整套课程已完成")
    finally:
        overlay.dismiss()
        host.close()


def test_quest_celebration_reduce_motion_is_static(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.quest_celebration import QuestCelebrationOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    overlay = QuestCelebrationOverlay(host)
    overlay.show_celebration(1)
    try:
        assert overlay.get_progress() == 1.0
        assert overlay._animation.state() == QAbstractAnimation.State.Stopped
        assert overlay._reduced_motion_timer.isActive()
    finally:
        overlay.dismiss()
        host.close()


def test_part_completion_opens_animated_quest_overlay(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(ConfigManager(tmp_path / "config.json"), DB(tmp_path / "debrief.sqlite3"))
    window.resize(1200, 760)
    window.show()
    app.processEvents()
    try:
        window._curriculum_view.part_completed.emit(2)
        app.processEvents()
        overlay = window._quest_celebration
        assert overlay.isVisible()
        assert overlay._part == 2
        early_frame = overlay.grab().toImage()
        overlay.set_progress(0.65)
        action_frame = overlay.grab().toImage()
        assert early_frame != action_frame
    finally:
        window._quest_celebration.dismiss()
        window.close()
