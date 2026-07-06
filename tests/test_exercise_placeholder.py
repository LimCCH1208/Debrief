from __future__ import annotations


def test_exercise_placeholder_uses_readiness_surface(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_placeholder import ExercisePlaceholder, _PracticeReadinessSignal

    app = QApplication.instance() or QApplication([])
    widget = ExercisePlaceholder()
    widget.show()
    app.processEvents()

    try:
        assert widget.accessibleName() == "练习验证准备状态"
        assert "练习验证实验台" in widget.accessibleDescription()
        assert widget._card.accessibleName() == "练习验证实验台待接入卡"
        assert widget._title.text() == "把概念送进练习实验台"
        assert "隔离 Python 沙箱" in widget._body.text()
        assert "概念 -> 代码证据 -> 隔离沙箱 -> 验证结果" in widget._detail.text()
        assert isinstance(widget._signal, _PracticeReadinessSignal)
        assert widget._signal.accessibleName() == "练习验证实验台预览"
        assert "练习实验路径" in widget._signal.accessibleDescription()
        combined = " ".join(
            child.text()
            for child in widget.findChildren(type(widget._title))
            if hasattr(child, "text")
        )
        assert "v0.2" not in combined
    finally:
        widget.close()
