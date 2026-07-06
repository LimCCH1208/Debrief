from __future__ import annotations


def test_project_intake_signal_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.project_intake_signal import ProjectIntakeSignal

    app = QApplication.instance() or QApplication([])
    signal = ProjectIntakeSignal(compact=True, active=True)
    signal.show()
    app.processEvents()

    try:
        assert signal.accessibleName() == "项目拖入接入坞"
        assert signal.accessibleDescription() == "项目文件夹接入后会依次进入本地代码、证据索引和复盘路径"
        assert not signal._timer.isActive()
        signal.set_active(False)
        assert signal.accessibleDescription() == "项目接入坞静止: 本地代码 -> 证据索引 -> 复盘路径"
    finally:
        signal.hide()


def test_drop_zone_uses_project_intake_signal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _PixelLabel
    from debrief.ui.drop_zone import DropZone
    from debrief.ui.project_intake_signal import ProjectIntakeSignal

    app = QApplication.instance() or QApplication([])
    zone = DropZone()
    zone.resize(900, 620)
    zone.show()
    app.processEvents()

    try:
        signal = zone.findChild(ProjectIntakeSignal)
        assert signal is not None
        assert signal.accessibleName() == "项目拖入接入坞"
        assert signal.accessibleDescription() == "项目文件夹接入后会依次进入本地代码、证据索引和复盘路径"
        assert zone.accessibleName() == "项目接入空状态"
        assert "证据索引" in zone.accessibleDescription()
        pixel_labels = {label.text() for label in zone.findChildren(_PixelLabel)}
        assert "LOCAL PROJECT / INTAKE" in pixel_labels
        assert "DRAG FOLDER TO START" in pixel_labels
        assert not signal._timer.isActive()
    finally:
        zone.close()
