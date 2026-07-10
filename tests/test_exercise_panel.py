from __future__ import annotations

from pathlib import Path

from debrief.ui.exercise_panel import safety_check


def test_safety_check_blocks_dangerous_tokens() -> None:
    assert safety_check("import subprocess\n") == "subprocess"
    assert safety_check("print('ok')") is None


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
        assert panel._output_empty.uses_source_ports()
        assert not panel._output_empty.uses_black_field_lumen()
        assert not panel._output_empty.uses_twinkling_star_specks()
        assert not panel._output_empty.uses_rotating_wire_geometry()
        assert panel._output_empty.uses_quiet_practice_workspace()
        assert panel._output_empty.uses_calm_practice_console()
        assert panel._output_empty._signal.accessibleName() == "练习输出接入信号"
        assert panel._output_empty._signal.uses_source_ports()
        assert not panel._output_empty._signal.uses_black_field_lumen()
        assert not panel._output_empty._signal.uses_twinkling_star_specks()
        assert not panel._output_empty._signal.uses_rotating_wire_geometry()
        assert not panel._output_empty._signal._timer.isActive()
        assert panel._output_empty._signal.uses_quiet_practice_workspace()
        assert panel._output_empty._signal.uses_calm_practice_console()
        assert panel._output_empty._title.text() == "等待沙箱验证"
        assert panel._output_empty._title.property("debriefPixelTitle") is not True
        assert panel._output_empty.uses_practice_consolidation_route_copy()
        assert "练习固化" in panel._output_empty._detail.text()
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
        assert panel._runtime_node.accessibleName() == "练习运行时源节点"
        assert panel._limit_node.accessibleName() == "练习限制源节点"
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
        assert panel._status_bar.accessibleName() == "语法错误详情"
        assert not panel._repair_strip.uses_source_ports()
        assert panel._repair_strip.uses_linear_signal_nodes()
        assert panel._repair_strip.uses_quiet_practice_workspace()
        assert panel._repair_strip.uses_calm_practice_console()
        assert not panel._repair_strip._timer.isActive()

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
        assert "禁用关键字: subprocess" in panel._output.toPlainText()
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
        assert panel._output_empty._signal._phase == 0.42
    finally:
        panel.close()


def test_exercise_panel_repair_strip_uses_selective_motion(monkeypatch) -> None:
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
        assert not panel._repair_strip._timer.isActive()
        panel._repair_strip.set_status("running", "运行中")
        app.processEvents()
        assert panel._repair_strip._timer.isActive()
        panel._repair_strip.set_status("done", "固化完成")
        app.processEvents()
        assert not panel._repair_strip._timer.isActive()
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
        assert panel._output_empty._status_node.text() == "语法待修复"
        assert panel._output_empty._status_node.accessibleName() == "练习输出状态源节点"
        assert panel._output_empty._signal._mode == "syntax"
        assert "先修复语法再运行" in panel._output_empty.accessibleDescription()
        assert panel._status_bar.isVisible()
        assert panel._status_bar.text() == "SyntaxError: invalid syntax"
        assert panel._status_bar.accessibleDescription() == "SyntaxError: invalid syntax"

        panel._on_error_state("")
        assert not panel._status_bar.isVisible()
    finally:
        panel.close()


def test_exercise_panel_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/exercise_panel.py").read_text(encoding="utf-8")

    assert "_PracticeRepairStrip" in source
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
    assert "uses_practice_consolidation_route_copy" in source
    assert "代码\", \"沙箱\", \"固化" in source
    assert "可固化证据" in source
    assert "练习固化" in source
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
