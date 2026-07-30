from __future__ import annotations

from pathlib import Path

from debrief.ui.exercise_panel import safety_check


def test_safety_check_blocks_dangerous_tokens() -> None:
    assert safety_check("import subprocess\n") == "subprocess"
    assert safety_check(
        "from pathlib import Path\nprint(Path('main.py').suffix)\n"
    ) is None
    assert safety_check(
        "from pathlib import Path\nPath('secret.txt').read_text()\n"
    ) == "文件操作 read_text"
    assert safety_check("getattr(object, 'x')\n") == "getattr"
    assert safety_check("print('ok')") is None
    assert safety_check("fetch('/secret')", "TypeScript") == "网络访问"
    assert safety_check("console.log(6 * 7)", "TypeScript") is None


def test_run_worker_reports_runtime_setup_failure(monkeypatch) -> None:
    from debrief.ui import exercise_panel

    monkeypatch.setattr(
        exercise_panel,
        "run_exercise_code",
        lambda _code, timeout, stop_event=None, language="Python": (_ for _ in ()).throw(
            OSError("disk unavailable")
        ),
    )
    worker = exercise_panel._RunWorker("print('ok')", 7)
    results: list[tuple[int, int, str, str, int, str]] = []
    worker.finished.connect(lambda *args: results.append(args))

    worker.run()

    assert results == [
        (7, -2, "", "练习运行环境异常: disk unavailable", 0, "print('ok')")
    ]


def test_exercise_panel_cancels_active_run_during_shutdown(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import ExerciseRunResult
    from debrief.ui import exercise_panel

    def fake_run(_code, timeout, stop_event=None, language="Python"):
        assert stop_event is not None
        assert stop_event.wait(1.0)
        return ExerciseRunResult(130, "", "练习已取消", 10)

    monkeypatch.setattr(exercise_panel, "run_exercise_code", fake_run)
    app = QApplication.instance() or QApplication([])
    panel = exercise_panel.ExercisePanel()
    panel._editor.setPlainText("print('ok')")
    started: list[str] = []
    panel.attempt_started.connect(started.append)
    panel._on_run()

    panel.close()

    assert started == ["print('ok')"]
    assert panel.wait(1000)
    app.processEvents()


def test_exercise_panel_emits_exact_draft_and_retries_same_content(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import exercise_panel

    app = QApplication.instance() or QApplication([])
    panel = exercise_panel.ExercisePanel()
    emitted: list[str] = []
    panel.draft_changed.connect(emitted.append)
    panel.set_code("restored\n")
    panel.flush_draft()
    assert emitted == []

    panel._editor.setPlainText("print('exact')\n")
    panel.flush_draft()
    assert emitted == ["print('exact')\n"]

    panel.mark_draft_save_failed()
    panel.flush_draft()
    assert emitted == ["print('exact')\n", "print('exact')\n"]
    panel.mark_draft_saved(emitted[-1])
    panel.close()
    app.processEvents()


def test_exercise_panel_keeps_retrying_draft_after_rapid_failures(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import exercise_panel

    app = QApplication.instance() or QApplication([])
    panel = exercise_panel.ExercisePanel()
    panel.set_code("print('keep me')\n")

    try:
        for _attempt in range(5):
            panel.mark_draft_save_failed()
            assert panel._draft_save_timer.isActive()

        assert panel._draft_retry_attempts == 5
        assert panel._draft_save_timer.interval() == 7200

        assert panel.mark_draft_saved("print('keep me')\n") is True
        assert panel._draft_retry_attempts == 0
        assert panel._draft_save_timer.interval() == 450
        assert panel.mark_draft_saved("print('keep me')\n") is False
    finally:
        panel.close()
        app.processEvents()


def test_exercise_panel_eventually_saves_after_storage_recovers(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui import exercise_panel

    monkeypatch.setattr(exercise_panel, "_DRAFT_SAVE_DELAY_MS", 5)
    monkeypatch.setattr(exercise_panel, "_DRAFT_RETRY_MAX_MS", 20)
    app = QApplication.instance() or QApplication([])
    panel = exercise_panel.ExercisePanel()
    attempts: list[str] = []

    def save_after_recovery(code: str) -> None:
        attempts.append(code)
        if len(attempts) <= 3:
            panel.mark_draft_save_failed()
        else:
            panel.mark_draft_saved(code)

    panel.draft_changed.connect(save_after_recovery)
    panel.set_code("")
    panel._editor.setPlainText("print('eventually saved')\n")
    panel.flush_draft()

    try:
        QTest.qWait(120)
        app.processEvents()

        assert attempts == ["print('eventually saved')\n"] * 4
        assert panel._draft_retry_attempts == 0
        assert not panel._draft_save_timer.isActive()
    finally:
        panel.close()
        app.processEvents()


def test_exercise_panel_uses_selected_language_and_runtime(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import (
        ExerciseRunResult,
        ExerciseRuntimeSupport,
    )
    from debrief.ui import exercise_panel

    app = QApplication.instance() or QApplication([])
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        exercise_panel,
        "exercise_runtime_support",
        lambda language: ExerciseRuntimeSupport(
            True,
            str(language),
            "Node.js v24.0.0",
            executable="/usr/bin/node",
        ),
    )
    monkeypatch.setattr(
        exercise_panel,
        "run_exercise_code",
        lambda code, timeout, stop_event=None, language="Python": (
            calls.append((code, language))
            or ExerciseRunResult(0, "42\n", "", 8)
        ),
    )
    panel = exercise_panel.ExercisePanel()
    panel.set_language("TypeScript")
    panel.set_code("const answer: number = 6 * 7;\nconsole.log(answer);")
    app.processEvents()
    assert panel._editor.syntax_language() == "TypeScript"
    assert panel._editor._error_marker.last_error == ""
    panel._on_run()

    deadline = 2000
    while panel.isRunning() and deadline > 0:
        app.processEvents()
        QThread.msleep(1)
        deadline -= 1
    panel.wait(1000)
    app.processEvents()

    assert calls == [
        (
            "const answer: number = 6 * 7;\nconsole.log(answer);",
            "TypeScript",
        )
    ]
    assert panel._runtime_contract.text() == "TYPESCRIPT / 5S / OFFLINE"
    assert "TypeScript" in panel._subtitle.text()
    assert "TYPESCRIPT - SANDBOX" in panel._output.toPlainText()
    panel.close()


def test_exercise_panel_explains_unavailable_runtime_before_run(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine.exercise_sandbox import ExerciseRuntimeSupport
    from debrief.ui import exercise_panel

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(
        exercise_panel,
        "exercise_runtime_support",
        lambda language: ExerciseRuntimeSupport(
            False,
            str(language),
            "Node.js",
            "未找到可用的 Node.js",
        ),
    )
    panel = exercise_panel.ExercisePanel()
    panel.set_language("TypeScript")
    panel.set_code("console.log(42)")
    panel.show()
    panel._on_run()
    app.processEvents()

    assert not panel._run_btn.isEnabled()
    assert panel._run_state_node.text() == "不可用"
    assert panel._output_state_node.text() == "本机未接入"
    assert "未找到可用的 Node.js" in panel._subtitle.text()
    assert "UNAVAILABLE / TYPESCRIPT" in panel._output.toPlainText()
    assert panel._status_bar.isVisible()
    assert panel._status_bar.accessibleName() == "练习运行提示"
    panel.close()


def test_exercise_panel_updates_verification_states(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import (
        ExercisePanel,
        _PracticeCodeInputShell,
        _PracticeHeaderFrame,
        _PracticeOutputLedger,
        _PracticeOutputSignal,
        _PracticeSandboxBench,
        _RunCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    panel.show()
    app.processEvents()

    try:
        assert panel._output_stack.currentWidget() is panel._output_empty
        assert panel._output_empty.accessibleName() == "练习输出空状态"
        assert not panel._output_empty.uses_source_ports()
        assert not panel._output_empty.uses_black_field_lumen()
        assert not panel._output_empty.uses_twinkling_star_specks()
        assert not panel._output_empty.uses_rotating_wire_geometry()
        assert panel._output_empty.uses_quiet_practice_workspace()
        assert panel._output_empty.uses_calm_practice_console()
        assert panel._output_empty._title.text() == "等待沙箱验证"
        assert panel._output_empty._title.property("debriefPixelTitle") is not True
        assert not panel._output_empty.uses_practice_consolidation_route_copy()
        assert "可固化证据" in panel._output_empty._body.text()
        assert isinstance(panel._sandbox_bench, _PracticeSandboxBench)
        assert panel._sandbox_bench.uses_source_ports()
        assert not panel._sandbox_bench.uses_motion_accents()
        assert not panel._sandbox_bench.uses_black_field_lumen()
        assert not panel._sandbox_bench.uses_twinkling_star_specks()
        assert not panel._sandbox_bench.uses_rotating_wire_geometry()
        assert panel._sandbox_bench.uses_quiet_practice_workspace()
        assert panel._sandbox_bench.uses_calm_practice_console()
        assert panel._sandbox_bench.runtime_event_clock() == {"revision": 0, "state": "ready"}
        assert isinstance(panel._header, _PracticeHeaderFrame)
        assert panel._header.accessibleName() == "练习沙箱命令舱"
        assert panel._header.uses_source_ports()
        assert not panel._header.uses_motion_accents()
        assert not panel._header.uses_black_field_lumen()
        assert not panel._header.uses_twinkling_star_specks()
        assert not panel._header.uses_rotating_wire_geometry()
        assert panel._header.uses_quiet_practice_workspace()
        assert panel._header.uses_calm_practice_console()
        assert panel._runtime_contract.accessibleName() == "练习运行协议"
        assert panel._runtime_contract.text() == "PYTHON / 5S / OFFLINE"
        assert panel._run_state_node.accessibleName() == "练习运行状态源节点"
        assert panel._output_state_node.accessibleName() == "练习输出状态源节点"
        assert isinstance(panel._output, _PracticeOutputLedger)
        assert panel._output.accessibleName() == "练习运行输出"
        assert panel._output.uses_source_ports()
        assert panel._output.uses_quiet_practice_workspace()
        assert panel._output.uses_calm_practice_console()
        assert "selection-background-color" in panel._output.styleSheet()
        assert "border-radius" not in panel._run_state_node.styleSheet()
        assert isinstance(panel._editor_shell, _PracticeCodeInputShell)
        assert panel._editor_shell.accessibleName() == "练习代码输入舱"
        assert panel._editor_shell.uses_source_ports()
        assert panel._editor_shell.uses_quiet_practice_workspace()
        assert panel._editor_shell.uses_calm_practice_console()
        assert panel._editor.uses_dark_viewport()
        assert panel._editor.uses_calm_editor_surface()
        assert isinstance(panel._run_btn, _RunCommandButton)
        assert not panel._run_btn.uses_source_port()
        assert panel._run_btn.uses_unboxed_command_glyph()
        assert panel._run_btn.uses_open_command_surface()
        assert panel._run_btn.accessibleDescription() == "隔离 Python 沙箱中运行当前练习代码"
        assert "rgba(255,255,255,6)" not in panel._run_btn.styleSheet()
        assert "EXERCISE_PRIMARY_QSS" not in panel._run_btn.styleSheet()
        assert panel._sandbox_bench.accessibleName() == "练习沙箱验证台"
        assert panel._sandbox_bench.accessibleDescription() == "练习验证台等待代码输入"
        panel.resize(760, 700)
        app.processEvents()
        assert panel._run_btn.geometry().right() <= panel._header.width() - 14
        assert not panel._status_bar.isVisible()
        assert panel._status_bar.accessibleName() == "练习运行提示"
        assert panel.uses_single_runtime_route()

        panel._on_run()
        assert panel._run_state_node.text() == "待输入"
        assert panel._output_state_node.text() == "无代码"
        assert isinstance(panel._output_signal, _PracticeOutputSignal)
        assert not panel._output_signal.uses_source_ports()
        assert panel._output_signal.uses_linear_signal_nodes()
        assert panel._output_signal.uses_realtime_validation_motion()
        assert panel._output_signal.uses_runtime_event_clock()
        assert not panel._output_signal.uses_black_field_lumen()
        assert not panel._output_signal.uses_twinkling_star_specks()
        assert not panel._output_signal.uses_rotating_wire_geometry()
        assert panel._output_signal.uses_quiet_practice_workspace()
        assert panel._output_signal.uses_calm_practice_console()
        assert panel._output_signal._mode == "empty"
        assert panel._output_signal.isVisible()
        assert panel._output_signal.validation_event_clock() == {
            "revision": 1,
            "active_code": "01",
            "detail_size": len("等待代码"),
        }
        assert panel._output_stack.currentWidget() is panel._output_empty
        assert panel._output_empty._title.text() == "还没有可运行代码"
        assert panel._sandbox_bench.accessibleDescription() == "练习验证台缺少可运行代码"
        assert panel._sandbox_bench.runtime_event_clock() == {"revision": 1, "state": "empty"}

        panel.set_code("import subprocess\n")
        panel._on_run()
        assert panel._run_state_node.text() == "已拦截"
        assert panel._output_state_node.text() == "沙箱拦截"
        assert panel._output_signal._mode == "blocked"
        assert panel._output_signal.validation_event_clock()["revision"] == 2
        assert panel._output_signal.validation_event_clock()["active_code"] == "02"
        assert panel._output_stack.currentWidget() is panel._output
        assert "RUN RECEIPT / BLOCKED" in panel._output.toPlainText()
        assert "受限能力: subprocess" in panel._output.toPlainText()
        assert panel._sandbox_bench.accessibleDescription() == "练习验证台已拦截危险调用"
        assert panel._sandbox_bench.runtime_event_clock() == {"revision": 2, "state": "blocked"}
        panel._on_error_state("")
        assert panel._output_stack.currentWidget() is panel._output
        assert panel._run_state_node.text() == "已拦截"

        emitted: list[tuple[int, int]] = []
        panel.attempt_finished.connect(lambda _code, _out, _err, code, elapsed: emitted.append((code, elapsed)))
        panel.set_code("print('ok')\n")
        panel._on_done(0, "ok\n", "", 24)
        assert panel._run_state_node.text() == "已验证"
        assert panel._output_state_node.text() == "通过"
        assert panel._output_signal._mode == "passed"
        assert panel._output_signal.validation_event_clock()["active_code"] == "03"
        assert panel._output_stack.currentWidget() is panel._output
        assert "RUN RECEIPT / PASS" in panel._output.toPlainText()
        assert "[stdout]" in panel._output.toPlainText()
        assert "exit_code=0 · 24ms" in panel._output.toPlainText()
        assert emitted == [(0, 24)]
        assert panel._sandbox_bench.accessibleDescription() == "练习验证台已通过运行验证"
        panel._on_error_state("")
        assert panel._output_stack.currentWidget() is panel._output
        assert panel._run_state_node.text() == "已验证"
        assert "RUN RECEIPT / PASS" in panel._output.toPlainText()

        panel.set_code("print('changed')\n")
        panel._on_error_state("")
        assert panel._output_stack.currentWidget() is panel._output_empty
        assert panel._run_state_node.text() == "可运行"

        panel._on_done(2, "", "boom", 31)
        assert panel._run_state_node.text() == "未通过"
        assert panel._output_state_node.text() == "退出码 2"
        assert panel._output_signal._mode == "failed"
        assert "RUN RECEIPT / FAIL" in panel._output.toPlainText()
        assert "[stderr]" in panel._output.toPlainText()
        assert "boom" in panel._output.toPlainText()
        assert panel._sandbox_bench.accessibleDescription() == "练习验证台运行未通过"

        panel._on_done(125, "", "macOS 练习沙箱不可用", 12)
        assert panel._run_state_node.text() == "已停止"
        assert panel._output_state_node.text() == "安全拦截"
        assert panel._output_signal._mode == "blocked"
        assert "macOS 练习沙箱不可用" in panel._output.toPlainText()
        assert "RUN RECEIPT / BLOCKED" in panel._output.toPlainText()
        assert not panel.uses_practice_black_field()
        assert not panel.uses_practice_motion_accents()
        assert not panel.uses_black_field_lumen()
        assert not panel.uses_shared_micro_scene_accents()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert panel.uses_pixel_title_language()
        assert panel._pixel_eyebrow.text() == "PRACTICE SANDBOX"
        assert panel._title.property("debriefPixelTitle") is not True
        assert panel.uses_quiet_practice_workspace()
        assert panel.uses_calm_practice_console()
        assert not panel._ambient_timer.isActive()
        panel.set_animation_phase(0.42)
        assert panel._ambient_phase == 0.42
        assert panel._header._phase == 0.42
        assert panel._sandbox_bench._phase == 0.42
        assert panel._output_signal._phase == 0.42
    finally:
        panel.close()


def test_exercise_panel_runtime_route_uses_selective_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    panel.show()
    app.processEvents()

    try:
        assert not panel._output_signal._timer.isActive()
        panel._show_output_text()
        panel._output_signal.set_mode("running", "沙箱运行中")
        app.processEvents()
        assert panel._output_signal._timer.isActive()
        panel._output_signal.set_mode("passed", "通过")
        app.processEvents()
        assert not panel._output_signal._timer.isActive()
    finally:
        panel.close()


def test_exercise_panel_output_empty_state_exposes_syntax_repair(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    panel.show()
    app.processEvents()

    try:
        panel._on_error_state("SyntaxError: invalid syntax")
        assert panel._output_stack.currentWidget() is panel._output_empty
        assert panel._output_empty._title.text() == "先修复语法再运行"
        assert panel._output_signal._mode == "syntax"
        assert "先修复语法再运行" in panel._output_empty.accessibleDescription()
        assert panel._status_bar.isVisible()
        assert panel._status_bar.text() == "SyntaxError: invalid syntax"
        assert panel._status_bar.accessibleDescription() == "SyntaxError: invalid syntax"

        panel._on_error_state("")
        assert not panel._status_bar.isVisible()
    finally:
        panel.close()


def test_project_reset_discards_stale_freeform_runtime_result(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    class _Worker:
        def __init__(self) -> None:
            self.stop_requested = False

        def request_stop(self) -> None:
            self.stop_requested = True

    class _Thread:
        def __init__(self) -> None:
            self.interrupted = False
            self.quit_called = False

        def requestInterruption(self) -> None:  # noqa: N802
            self.interrupted = True

        def quit(self) -> None:
            self.quit_called = True

        def wait(self, _wait_ms: int) -> bool:
            return True

        def deleteLater(self) -> None:  # noqa: N802
            pass

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    worker = _Worker()
    thread = _Thread()
    panel._worker = worker
    panel._thread = thread
    panel._run_generation = 3
    emitted: list[tuple] = []
    panel.attempt_finished.connect(lambda *args: emitted.append(args))

    panel.reset_project_context()
    panel._on_done_for_generation(3, 0, "old output\n", "", 9)
    app.processEvents()

    assert worker.stop_requested
    assert thread.interrupted
    assert thread.quit_called
    assert emitted == []
    assert panel._editor.toPlainText() == ""
    assert panel._output_stack.currentWidget() is panel._output_empty
    assert panel._output_signal._mode == "empty"
    assert "old output" not in panel._output.toPlainText()
    assert panel._run_btn.isEnabled()
    panel.close()


def test_runtime_receipt_stays_bound_to_the_code_that_was_executed(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    emitted: list[tuple] = []
    panel.attempt_finished.connect(lambda *args: emitted.append(args))
    panel.set_code("print('old')\n")
    panel._run_generation = 4
    panel.set_code("print('new')\n")

    panel._on_done_for_generation(
        4,
        0,
        "old\n",
        "",
        11,
        run_code="print('old')\n",
    )
    app.processEvents()

    assert emitted == [("print('old')\n", "old\n", "", 0, 11)]
    assert panel._editor.toPlainText() == "print('new')\n"
    assert panel._run_state_node.text() == "需重跑"
    assert panel._output_state_node.text() == "旧回执"
    assert "对应修改前的代码" in panel._output.toPlainText()
    assert panel._run_btn.isEnabled()
    panel.close()


def test_runtime_receipt_returns_to_the_gui_thread(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    from debrief.ui.exercise_panel import ExercisePanel

    app = QApplication.instance() or QApplication([])
    panel = ExercisePanel()
    callback_threads: list[QThread] = []
    panel.attempt_finished.connect(
        lambda *_args: callback_threads.append(QThread.currentThread())
    )
    panel._editor.setPlainText("print(6 * 7)")

    panel._on_run()
    deadline = 5000
    while panel.isRunning() and deadline > 0:
        app.processEvents()
        QThread.msleep(1)
        deadline -= 1
    panel.wait(1000)
    app.processEvents()

    assert callback_threads == [app.thread()]
    assert panel._output_state_node.text() in {"通过", "安全拦截"}
    panel.close()


def test_exercise_panel_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/exercise_panel.py").read_text(encoding="utf-8")

    assert "_PracticeRepairStrip" not in source
    assert "_PracticeOutputEmptySignal" not in source
    assert "_PracticeOutputEmptyField" in source
    assert "_PracticeOutputLedger" in source
    assert "RUN RECEIPT /" in source
    assert "_paint_source_field_surface" in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_practice_black_field" in source
    assert "_paint_practice_signal_specks" in source
    assert "_paint_practice_wire_volume" not in source
    assert "_practice_wire_rect" in source
    assert "_paint_validation_rangefinder" in source
    assert "uses_practice_black_field" in source
    assert "uses_practice_motion_accents" in source
    assert "uses_shared_micro_scene_accents" in source
    assert "uses_realtime_validation_motion" in source
    assert "uses_runtime_event_clock" in source
    assert "validation_event_clock" in source
    assert "runtime_event_clock" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "paint_micro_scene_accents" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_motion_accents" in source
    assert "uses_quiet_practice_workspace" in source
    assert "uses_calm_practice_console" in source
    assert "uses_single_runtime_route" in source
    assert "可固化证据" in source
    assert "_paint_source_scan_lines" not in source
    assert "uses_source_ports" in source
    assert "del corner" not in source
    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QPolygonF",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "helix",
        "glow",
        "orbit",
        "轨道",
        "capsule",
        "胶囊",
        "圆环",
        "_pill_qss",
        "_run_state_pill",
        "_runtime_pill",
        "_limit_pill",
        "pill",
        "Pill",
        "Card",
        "card",
        "Product",
        "product",
        "Material",
        "material",
        "border-radius",
        "radius",
        "border-left",
        "_badge_qss",
        "_badge",
        "badge",
        "Badge",
    )
    for term in banned_terms:
        assert term not in source
