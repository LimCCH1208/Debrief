from __future__ import annotations


def test_chat_panel_composer_scope_and_send(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    sent: list[str] = []
    panel.user_sent.connect(sent.append)
    panel.show()
    app.processEvents()

    try:
        assert panel._composer_scope.text() == "未绑定代码"
        assert "先在左侧" in panel._input.placeholderText()

        panel.set_current_context("src/app.py", 12, "await run_task()")
        assert panel._composer_scope.text() == "绑定第 12 行"
        assert panel._quick_btn.isEnabled()

        panel._input.setPlainText("为什么这里要 await？")
        panel._submit_input_text()

        assert sent == ["为什么这里要 await？"]
        assert panel._input.toPlainText() == ""
        assert panel._has_messages
    finally:
        panel.close()


def test_chat_input_enter_submits(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import _ChatInput

    app = QApplication.instance() or QApplication([])
    input_box = _ChatInput()
    emitted: list[str] = []
    input_box.submitted.connect(emitted.append)
    input_box.show()
    app.processEvents()

    try:
        input_box.setPlainText("继续解释")
        event = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
        input_box.keyPressEvent(event)

        assert emitted == ["继续解释"]
        assert input_box.toPlainText() == ""
    finally:
        input_box.close()
