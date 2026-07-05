from __future__ import annotations

def test_predict_output_widget_feedback_lifecycle(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="看这段代码会输出什么",
        code="print('<ok>')",
        ex_type="predict_output",
    )
    submitted: list[str] = []
    widget.submit_requested.connect(submitted.append)
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        assert submitted == []

        widget._answer_input.setText("<ok>")
        widget._on_submit()
        assert submitted == ["<ok>"]
        assert widget._grade_pill.text() == "判分中"
        assert not widget._submit_btn.isEnabled()

        widget.show_feedback("correct", "完全正确 <nice>", "<ok>", "输出来自 print")
        assert widget._grade_pill.text() == "通过"
        assert not widget._submit_btn.isEnabled()
        assert not widget._answer_input.isEnabled()
        assert widget._feedback_view.isVisible()
        assert "完全正确 &lt;nice&gt;" in widget._feedback_view.toHtml()
        assert "&lt;ok&gt;" in widget._feedback_view.toHtml()
    finally:
        widget.close()


def test_predict_output_widget_mcq_submit(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.lesson_page import PredictOutputWidget

    app = QApplication.instance() or QApplication([])
    widget = PredictOutputWidget(
        intro="选出正确输出",
        code="",
        ex_type="mcq",
        options=["A. 1", "B. 2", "C. 3"],
    )
    submitted: list[str] = []
    widget.submit_requested.connect(submitted.append)
    widget.show()
    app.processEvents()

    try:
        widget._on_submit()
        assert submitted == []

        widget._mcq_buttons[1].setChecked(True)
        widget._on_submit()
        assert submitted == ["B"]
        assert widget._grade_pill.text() == "判分中"
        assert all(not button.isEnabled() for button in widget._mcq_buttons)
    finally:
        widget.close()
