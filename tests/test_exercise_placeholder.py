from __future__ import annotations

from pathlib import Path


def test_exercise_placeholder_uses_readiness_surface(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_placeholder import (
        ExercisePlaceholder,
        _PracticeReadinessField,
        _PracticeReadinessSignal,
    )

    app = QApplication.instance() or QApplication([])
    widget = ExercisePlaceholder()
    widget.show()
    app.processEvents()

    try:
        assert widget.accessibleName() == "练习验证准备状态"
        assert "复盘路线中的练习节点" in widget.accessibleDescription()
        assert not widget.uses_source_ports()
        assert widget.uses_linear_signal_nodes()
        assert not widget.uses_twinkling_star_specks()
        assert not widget.uses_rotating_wire_geometry()
        assert not widget.uses_readiness_motion()
        assert widget._readiness_field.accessibleName() == "练习验证实验台待接入场"
        assert isinstance(widget._readiness_field, _PracticeReadinessField)
        assert not widget._readiness_field.uses_source_ports()
        assert widget._readiness_field.uses_open_readiness_band()
        assert widget._readiness_field.sizeHint().width() == 840
        assert widget._title.text() == "用代码验证项目概念"
        assert widget._title.property("debriefPixelTitle") is not True
        assert "隔离 Python 沙箱" in widget._body.text()
        assert widget._detail.text() == "等待复盘路线中的练习节点"
        assert isinstance(widget._signal, _PracticeReadinessSignal)
        assert widget._signal.accessibleName() == "练习验证实验台预览"
        assert "练习实验路径" in widget._signal.accessibleDescription()
        assert not widget._signal.uses_source_ports()
        assert widget._signal.uses_linear_signal_nodes()
        assert not widget._signal.uses_twinkling_star_specks()
        assert not widget._signal.uses_rotating_wire_geometry()
        assert not widget._signal.uses_readiness_motion()
        assert not hasattr(widget, "set_animation_phase")
        assert not hasattr(widget._signal, "set_animation_phase")
        combined = " ".join(
            child.text()
            for child in widget.findChildren(type(widget._title))
            if hasattr(child, "text")
        )
        assert "v0.2" not in combined
    finally:
        widget.close()


def test_exercise_placeholder_readiness_route_is_static(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_placeholder import ExercisePlaceholder

    app = QApplication.instance() or QApplication([])
    widget = ExercisePlaceholder()
    widget.show()
    app.processEvents()

    try:
        assert not widget.uses_readiness_motion()
        assert not widget._signal.uses_readiness_motion()
        assert not hasattr(widget, "_phase")
        assert not hasattr(widget._signal, "_phase")
    finally:
        widget.close()


def test_exercise_placeholder_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/exercise_placeholder.py").read_text(encoding="utf-8")

    assert "_paint_source_port" not in source
    assert "_paint_signal_pixel" in source
    assert "_paint_source_scan_spine" not in source
    assert "_PracticeReadinessField" in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_readiness_motion" in source
    assert "uses_source_ports" in source
    assert "打开课程后" not in source
    assert "等待课程接入" not in source
    assert "drawEllipse" not in source
    assert "drawRoundedRect" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "_card" not in source
    assert "card_layout" not in source
    assert "Card" not in source
    assert "card" not in source
