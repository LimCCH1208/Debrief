from __future__ import annotations

from pathlib import Path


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
        assert signal.accessibleName() == "项目拖入接入源场"
        assert signal.accessibleDescription() == "项目文件夹接入后会依次进入本地代码、AI 开发痕迹、证据索引和复盘路径"
        assert not signal.uses_source_ports()
        assert not signal.uses_intake_spatial_field()
        assert not signal.uses_source_calibration_gate()
        assert not signal.uses_black_field_lumen()
        assert not signal.uses_twinkling_star_specks()
        assert not signal.uses_rotating_wire_geometry()
        assert signal.uses_quiet_project_intake_runway()
        assert signal.uses_minimal_project_intake_symbols()
        assert signal.uses_compact_status_intake_bar()
        assert signal.uses_contextual_visual_language()
        assert signal.animation_refresh_interval_ms() >= 96
        assert signal.uses_restrained_status_path()
        assert signal.uses_open_compact_route()
        assert not signal._timer.isActive()
        signal.set_active(False)
        assert signal.accessibleDescription() == "项目接入源场静止: 本地代码 -> AI 痕迹 -> 证据索引 -> 复盘路径"
    finally:
        signal.hide()


def test_project_intake_signal_can_share_a_parent_animation_clock(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.project_intake_signal import ProjectIntakeSignal

    app = QApplication.instance() or QApplication([])
    signal = ProjectIntakeSignal(compact=True, active=True, auto_animate=False)
    signal.show()
    app.processEvents()

    try:
        assert not signal._timer.isActive()
        signal.set_animation_phase(0.42)
        assert signal._phase == 0.42
        assert signal._timer.objectName() == "ProjectIntakeSignalTimer"
    finally:
        signal.close()


def test_project_intake_signal_hover_exposes_ai_trace_port(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui.project_intake_signal import ProjectIntakeSignal

    app = QApplication.instance() or QApplication([])
    signal = ProjectIntakeSignal(compact=True, active=True)
    signal.resize(720, 92)
    signal.show()
    app.processEvents()

    try:
        signal.set_animation_phase(0.32)
        signal.grab()
        assert 1 in signal._node_hitboxes
        hover_pos = signal._node_hitboxes[1].center()
        hover_event = QMouseEvent(
            QEvent.Type.MouseMove,
            hover_pos,
            hover_pos,
            hover_pos,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        signal.mouseMoveEvent(hover_event)
        app.processEvents()
        assert signal._hover_index == 1
        assert "AI痕迹接入点" in signal.toolTip()
    finally:
        signal.hide()


def test_drop_zone_uses_project_intake_signal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication, QLabel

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
        assert not signal._show_copy
        assert not zone.uses_source_ports()
        assert not zone.uses_black_field_coordinates()
        assert not zone.uses_black_field_lumen()
        assert not zone.uses_micro_spark_field()
        assert not zone.uses_twinkling_star_specks()
        assert not zone.uses_rotating_wire_geometry()
        assert not zone.uses_intake_spatial_field()
        assert not zone.uses_source_calibration_gate()
        assert not zone.uses_intake_signal_lumen()
        assert zone.uses_quiet_project_intake_runway()
        assert zone.uses_system_chinese_title()
        assert zone.uses_pixel_protocol_labels()
        assert not signal.uses_source_ports()
        assert not signal.uses_intake_spatial_field()
        assert not signal.uses_source_calibration_gate()
        assert not signal.uses_black_field_lumen()
        assert not signal.uses_twinkling_star_specks()
        assert not signal.uses_rotating_wire_geometry()
        assert signal.uses_quiet_project_intake_runway()
        assert signal.uses_minimal_project_intake_symbols()
        assert signal.uses_open_compact_route()
        assert signal.accessibleName() == "项目拖入接入源场"
        assert signal.accessibleDescription() == "项目文件夹接入后会依次进入本地代码、AI 开发痕迹、证据索引和复盘路径"
        assert zone.accessibleName() == "项目接入空状态"
        assert "证据索引" in zone.accessibleDescription()
        pixel_labels = {label.text() for label in zone.findChildren(_PixelLabel)}
        assert "LOCAL PROJECT / INTAKE" in pixel_labels
        assert "DRAG FOLDER TO START" in pixel_labels
        labels = {label.text() for label in zone.findChildren(QLabel)}
        assert "把 AI 开发记忆接成复盘路线" in labels
        assert any("读取代码证据与 AI 开发痕迹" in label for label in labels)
        assert not signal._timer.isActive()
    finally:
        zone.close()


def test_project_intake_source_ports_do_not_use_old_round_glow_language() -> None:
    repo = Path(__file__).resolve().parents[1]
    sources = [
        repo / "src/debrief/ui/project_intake_signal.py",
        repo / "src/debrief/ui/drop_zone.py",
    ]
    combined = "\n".join(path.read_text(encoding="utf-8") for path in sources)

    assert "drawEllipse" not in combined
    assert "drawArc" not in combined
    assert "drawRoundedRect" not in combined
    assert "QRadialGradient" not in combined
    assert "glow" not in combined
    assert "orbit" not in combined
    assert "轨道" not in combined
    assert "source_field" in combined
    assert "uses_black_field_coordinates" in combined
    assert "uses_micro_spark_field" in combined
    assert "uses_twinkling_star_specks" in combined
    assert "uses_rotating_wire_geometry" in combined
    assert "uses_intake_spatial_field" in combined
    assert "uses_source_calibration_gate" in combined
    assert "uses_black_field_lumen" in combined
    assert "uses_intake_signal_lumen" in combined
    assert "uses_quiet_project_intake_runway" in combined
    assert "uses_minimal_project_intake_symbols" in combined
    assert "uses_compact_status_intake_bar" in combined
    assert "uses_contextual_visual_language" in combined
    assert "uses_restrained_status_path" in combined
    assert "uses_open_compact_route" in combined
    assert "PROJECT INTAKE" not in combined
    assert "LOCAL CODE" not in combined
    assert "AI TRACE" not in combined
    assert "REVIEW ROUTE" not in combined
    assert "paint_black_field_lumen" in combined
    assert "paint_twinkling_star_specks" in combined
    assert "paint_rotating_wire_geometry" in combined
    assert "_paint_compact_status_path" in combined
    assert "_paint_micro_spark_field" not in combined
    assert "_paint_rotating_wire_geometry" not in combined
    assert "_paint_intake_spatial_field" in combined
    assert "prism" not in combined.lower()
    assert "_paint_source_calibration_gate" in combined
    assert "_paint_wire_prism" not in combined
    assert "material" not in combined
    assert "Material" not in combined
    assert "border-radius" not in combined
    assert "_paint_product_surface" not in combined
