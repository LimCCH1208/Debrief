def test_teacher_celebration_uses_distinct_one_shot_actions(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.teacher_celebration import TeacherCelebrationOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1200, 760)
    host.show()
    overlay = TeacherCelebrationOverlay(host)
    overlay.show_celebration("mira", 2)
    app.processEvents()

    try:
        assert overlay.isVisible()
        assert overlay._teacher_id == "mira"
        assert overlay._part == 2
        assert not overlay._portrait.isNull()
        assert overlay._animation.state().name == "Running"
        assert overlay.uses_one_shot_motion()
        assert not overlay.uses_continuous_motion()

        overlay.show_celebration("rowan", 3)
        assert overlay._teacher_id == "rowan"
        assert overlay.accessibleDescription().startswith("Part 3 已完成")

        overlay.show_celebration("mira", 4, course_complete=True)
        assert overlay._course_complete
        assert overlay.accessibleDescription().startswith("整条复盘路线已完成")
    finally:
        overlay.dismiss()
        host.close()


def test_teacher_celebration_reduce_motion_is_static(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QAbstractAnimation
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.teacher_celebration import TeacherCelebrationOverlay

    app = QApplication.instance() or QApplication([])
    host = QWidget()
    overlay = TeacherCelebrationOverlay(host)
    overlay.show_celebration("mira", 1)

    try:
        assert overlay.get_progress() == 0.52
        assert overlay._animation.state() == QAbstractAnimation.State.Stopped
    finally:
        overlay.dismiss()
        host.close()
