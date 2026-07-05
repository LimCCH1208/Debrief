from __future__ import annotations

from debrief.ui.exercise_panel import safety_check


def test_safety_check_blocks_dangerous_tokens() -> None:
    assert safety_check("import subprocess\n") == "subprocess"
    assert safety_check("print('ok')") is None


def test_exercise_panel_updates_verification_states(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel, _PracticeOutputSignal

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    panel.show()
    app.processEvents()

    try:
        panel._on_run()
        assert panel._run_state_pill.text() == "待输入"
        assert panel._output_state.text() == "无代码"
        assert isinstance(panel._output_signal, _PracticeOutputSignal)
        assert panel._output_signal._mode == "empty"
        assert "先写一点 Python" in panel._output.toPlainText()

        panel.set_code("import subprocess\n")
        panel._on_run()
        assert panel._run_state_pill.text() == "已拦截"
        assert panel._output_state.text() == "沙箱拦截"
        assert panel._output_signal._mode == "blocked"
        assert "禁用关键字: subprocess" in panel._output.toPlainText()

        emitted: list[tuple[int, int]] = []
        panel.attempt_finished.connect(lambda _code, _out, _err, code, elapsed: emitted.append((code, elapsed)))
        panel.set_code("print('ok')\n")
        panel._on_done(0, "ok\n", "", 24)
        assert panel._run_state_pill.text() == "已验证"
        assert panel._output_state.text() == "通过"
        assert panel._output_signal._mode == "passed"
        assert "[stdout]" in panel._output.toPlainText()
        assert "exit_code=0 · 24ms" in panel._output.toPlainText()
        assert emitted == [(0, 24)]

        panel._on_done(2, "", "boom", 31)
        assert panel._run_state_pill.text() == "未通过"
        assert panel._output_state.text() == "退出码 2"
        assert panel._output_signal._mode == "failed"
        assert "[stderr]" in panel._output.toPlainText()
        assert "boom" in panel._output.toPlainText()
    finally:
        panel.close()
