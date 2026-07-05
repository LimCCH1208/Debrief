from __future__ import annotations


def test_inline_review_widget_question_lifecycle(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.inline_review_widget import InlineReviewWidget

    app = QApplication.instance() or QApplication([])
    widget = InlineReviewWidget()
    submitted: list[str] = []
    widget.submitted.connect(submitted.append)
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        assert submitted == []

        widget._input.setText("这里为什么要 await？")
        widget._on_submit()
        assert submitted == ["这里为什么要 await？"]
        assert widget._status_label.text() == "生成中"
        assert not widget._input.isEnabled()
        assert widget._answer.isVisible()
        assert widget._signal.isVisible()
        assert widget._signal._timer.isActive()
        assert widget._signal._title.text() == "段落证据接入中"

        widget.append_chunk("await 会等待协程结果。")
        assert widget._status_label.text() == "回答中"
        assert widget._signal._mode == "answering"
        assert "协程结果" in widget._answer.toPlainText()

        widget.mark_done("")
        assert widget._status_label.text() == "可追问"
        assert widget._input.isEnabled()
        assert widget._submit_btn.text() == "继续问"
        assert not widget._signal.isVisible()

        widget.append_error("网络断开")
        assert widget._status_label.text() == "失败"
        assert widget._submit_btn.text() == "重试"
        assert widget._signal.isVisible()
        assert widget._signal._mode == "error"
        assert not widget._signal._timer.isActive()
        assert "网络断开" in widget._signal.accessibleDescription()
    finally:
        widget.close()


def test_inline_review_signal_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.inline_review_widget import InlineReviewWidget

    app = QApplication.instance() or QApplication([])
    widget = InlineReviewWidget()
    widget.show()
    app.processEvents()

    try:
        widget._input.setText("这一段是什么意思？")
        widget._on_submit()
        app.processEvents()

        assert widget._signal.isVisible()
        assert not widget._signal._timer.isActive()
        assert widget._signal.accessibleName() == "段落证据信号"
    finally:
        widget.close()
