from __future__ import annotations

from pathlib import Path


def test_project_import_issue_dialog_exposes_recovery_path(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _PixelLabel
    from debrief.ui.import_issue_dialog import ProjectImportIssueDialog, _ImportInfoBand, _ImportReturnButton

    app = QApplication.instance() or QApplication([])
    dialog = ProjectImportIssueDialog(
        "这个文件夹暂时不能复盘",
        "目录里没找到可复盘的代码/文档文件",
        path_text="/tmp/empty-folder",
        failed_step=1,
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog.accessibleName() == "项目接入诊断"
        assert dialog._title.text() == "这个文件夹暂时不能复盘"
        assert dialog._title.property("debriefPixelTitle") is not True
        assert "代码/文档" in dialog._detail.text()
        assert dialog._path.text() == "/tmp/empty-folder"
        assert dialog._rail.accessibleName() == "项目接入诊断信号"
        assert not dialog._rail.uses_source_ports()
        assert dialog._rail.uses_linear_signal_nodes()
        assert not dialog._rail.uses_evidence_lattice()
        assert not dialog._rail.uses_motion_accents()
        assert "线性诊断" in dialog._rail.accessibleDescription()
        assert "复盘路线" in dialog._rail.accessibleDescription()
        assert dialog._rail._failed_step == 1
        dialog.resize(720, 520)
        app.processEvents()
        assert dialog._title.geometry().right() < dialog._stage.geometry().left()
        assert dialog.uses_import_black_field()
        assert not dialog.uses_import_motion_accents()
        assert not dialog._ambient_timer.isActive()
        dialog.set_animation_phase(0.37)
        assert dialog._ambient_phase == 0.37
        assert dialog._rail._phase == 0.37
        assert "项目文件夹" in dialog._recovery.text()
        pixel_labels = {label.text() for label in dialog.findChildren(_PixelLabel)}
        assert "INTAKE INTERRUPT" in pixel_labels
        assert "LOCAL PATH" in pixel_labels
        assert "RECOVERY ROUTE" in pixel_labels
        info_bands = dialog.findChildren(_ImportInfoBand)
        assert len(info_bands) == 2
        assert all(band.uses_open_information_band() for band in info_bands)
        assert isinstance(dialog._ok, _ImportReturnButton)
        assert not dialog._ok.uses_source_port()
        assert dialog._ok.uses_open_command_surface()
        assert dialog._ok.uses_unboxed_command_glyph()
        assert dialog._ok.accessibleName() == "回到项目入口"
        assert "#FFFFFF" not in dialog._ok.styleSheet()
        assert "#0B0C0F" not in dialog._ok.styleSheet()
    finally:
        dialog.close()


def test_project_import_issue_dialog_uses_source_ports_not_orbit_core() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/import_issue_dialog.py").read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "drawRoundedRect" not in source
    assert "radius=" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "轨道" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "pill" not in source
    assert "Pill" not in source
    assert "dna" not in source
    assert "helix" not in source
    assert "sphere" not in source
    assert "planet" not in source
    assert "border-radius" not in source
    assert "border-left" not in source
    assert "cubicTo" not in source
    assert "_paint_product_surface" not in source
    assert "_paint_import_black_field" in source
    assert "_paint_import_signal_specks" in source
    assert "_paint_import_wire_volume" in source
    assert "uses_import_black_field" in source
    assert "uses_import_motion_accents" in source
    assert "uses_motion_accents" in source
    assert "uses_evidence_lattice" in source
    assert "_paint_source_scan_spine" in source
    assert "_ImportInfoBand" in source
    assert "_ImportPanelFrame" not in source
    assert "uses_linear_signal_nodes" in source
    assert "RECOVERY ROUTE" in source
    assert "项目接入诊断" in source
    assert "异常定位" in source
    assert "项目接入问题" not in source
    assert "问题信号" not in source


def test_project_import_issue_dialog_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.import_issue_dialog import ProjectImportIssueDialog

    app = QApplication.instance() or QApplication([])
    dialog = ProjectImportIssueDialog(
        "项目接入异常",
        "找不到: /tmp/missing-project",
        path_text="/tmp/missing-project",
        failed_step=0,
    )
    dialog.show()
    app.processEvents()

    try:
        assert dialog._stage.text() == "异常定位  /  文件夹不可读"
        assert not dialog._ambient_timer.isActive()
    finally:
        dialog.close()
