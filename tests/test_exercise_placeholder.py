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
        assert "练习验证实验台" in widget.accessibleDescription()
        assert widget.uses_source_ports()
        assert widget._readiness_field.accessibleName() == "练习验证实验台待接入场"
        assert isinstance(widget._readiness_field, _PracticeReadinessField)
        assert widget._readiness_field.uses_source_ports()
        assert widget._title.text() == "把概念送进练习实验台"
        assert "隔离 Python 沙箱" in widget._body.text()
        assert "概念 -> 代码证据 -> 隔离沙箱 -> 验证结果" in widget._detail.text()
        assert isinstance(widget._signal, _PracticeReadinessSignal)
        assert widget._signal.accessibleName() == "练习验证实验台预览"
        assert "练习实验路径" in widget._signal.accessibleDescription()
        assert widget._signal.uses_source_ports()
        combined = " ".join(
            child.text()
            for child in widget.findChildren(type(widget._title))
            if hasattr(child, "text")
        )
        assert "v0.2" not in combined
    finally:
        widget.close()


def test_exercise_placeholder_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/exercise_placeholder.py").read_text(encoding="utf-8")

    assert "_paint_source_port" in source
    assert "_paint_signal_pixel" in source
    assert "_paint_source_scan_spine" in source
    assert "_PracticeReadinessField" in source
    assert "uses_source_ports" in source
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
