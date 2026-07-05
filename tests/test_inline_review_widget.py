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

        widget.append_chunk("await 会等待协程结果。")
        assert widget._status_label.text() == "回答中"
        assert "协程结果" in widget._answer.toPlainText()

        widget.mark_done("")
        assert widget._status_label.text() == "可追问"
        assert widget._input.isEnabled()
        assert widget._submit_btn.text() == "继续问"

        widget.append_error("网络断开")
        assert widget._status_label.text() == "失败"
        assert widget._submit_btn.text() == "重试"
    finally:
        widget.close()
