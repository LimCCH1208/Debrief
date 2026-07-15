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
        overlay._animation.setCurrentTime(overlay._animation.duration())
        app.processEvents()
        assert overlay.isVisible()

        overlay.show_celebration("rowan", 3)
        assert overlay._teacher_id == "rowan"
        assert overlay.accessibleDescription().startswith("Part 3 已完成")

        overlay.show_celebration("mira", 4, course_complete=True)
        assert overlay._course_complete
        assert overlay.accessibleDescription().startswith("整套课程已完成")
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
        assert overlay.get_progress() == 1.0
        assert overlay._animation.state() == QAbstractAnimation.State.Stopped
    finally:
        overlay.dismiss()
        host.close()


def test_teacher_portraits_are_real_alpha_cutouts() -> None:
    from PIL import Image

    from debrief.engine.teacher_profiles import teacher_asset_path

    for teacher_id in ("mira", "rowan"):
        image = Image.open(teacher_asset_path(teacher_id)).convert("RGBA")
        alpha = image.getchannel("A")
        assert alpha.getextrema() == (0, 255)
        assert all(
            alpha.getpixel(point) == 0
            for point in (
                (0, 0),
                (image.width - 1, 0),
                (0, image.height - 1),
                (image.width - 1, image.height - 1),
            )
        )


def test_part_completion_signal_opens_animated_teacher_overlay(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "0")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui.main_window import MainWindow

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    app = QApplication.instance() or QApplication([])
    window = MainWindow(
        ConfigManager(tmp_path / "config.json"),
        DB(tmp_path / "debrief.sqlite3"),
    )
    window.resize(1200, 760)
    window.show()
    app.processEvents()
    try:
        window._curriculum_view.part_completed.emit(2)
        app.processEvents()
        overlay = window._teacher_celebration
        assert overlay.isVisible()
        assert overlay._part == 2
        assert overlay._animation.state().name == "Running"
        overlay.set_progress(0.15)
        early_frame = overlay.grab().toImage()
        overlay.set_progress(0.55)
        action_frame = overlay.grab().toImage()
        assert early_frame != action_frame
    finally:
        window._teacher_celebration.dismiss()
        window.close()
