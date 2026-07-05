from __future__ import annotations

from debrief.ui.exercise_panel import safety_check


def test_safety_check_blocks_dangerous_tokens() -> None:
    assert safety_check("import subprocess\n") == "subprocess"
    assert safety_check("print('ok')") is None


def test_exercise_panel_updates_verification_states(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    panel.show()
    app.processEvents()

    try:
        panel._on_run()
        assert panel._run_state_pill.text() == "待输入"
        assert panel._output_state.text() == "无代码"

        panel.set_code("import subprocess\n")
        panel._on_run()
        assert panel._run_state_pill.text() == "已拦截"
        assert panel._output_state.text() == "沙箱拦截"

        emitted: list[tuple[int, int]] = []
        panel.attempt_finished.connect(lambda _code, _out, _err, code, elapsed: emitted.append((code, elapsed)))
        panel.set_code("print('ok')\n")
        panel._on_done(0, "ok\n", "", 24)
        assert panel._run_state_pill.text() == "已验证"
        assert panel._output_state.text() == "通过"
        assert emitted == [(0, 24)]

        panel._on_done(2, "", "boom", 31)
        assert panel._run_state_pill.text() == "未通过"
        assert panel._output_state.text() == "退出码 2"
    finally:
        panel.close()
