from __future__ import annotations

import asyncio
from pathlib import Path
import time


def test_chat_panel_composer_scope_and_send(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.chat_panel import (
        ChatPanel,
        _ChatComposerFrame,
        _ComposerRouteStrip,
        _ComposerSourceField,
        _LineExplainCommandButton,
        _ReplayLedgerView,
        _SendNodeButton,
    )

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    sent: list[str] = []
    panel.user_sent.connect(sent.append)
    panel.show()
    app.processEvents()

    try:
        assert panel._review_identity.uses_evidence_engine_identity()
        assert "当前代码证据" in panel._review_identity.accessibleDescription()
        assert panel._composer_scope.text() == "未绑定代码"
        assert panel._input.placeholderText() == "先在左侧选择代码证据，再输入复盘线索"
        assert panel._input.accessibleName() == "代码证据复盘输入框"
        assert panel._input.uses_evidence_review_prompt()
        assert isinstance(panel._composer, _ChatComposerFrame)
        assert isinstance(panel._composer_route, _ComposerRouteStrip)
        assert isinstance(panel._input_shell, _ComposerSourceField)
        assert panel._input_shell.accessibleName() == "复盘输入源场"
        assert isinstance(panel._view, _ReplayLedgerView)
        assert panel._view.accessibleName() == "AI 复盘源流"
        assert panel._view.uses_source_ports()
        assert panel._view.uses_black_field_lumen()
        assert panel._view.uses_replay_coordinate_aperture()
        assert panel._view.uses_quiet_replay_teaching_surface()
        assert panel._view.uses_cursor_scale_micro_symbols()
        assert panel._view.document().documentMargin() == 14
        assert isinstance(panel._send_btn, _SendNodeButton)
        assert isinstance(panel._quick_btn, _LineExplainCommandButton)
        assert panel._lens.accessibleName() == "复盘证据接入镜头"
        assert panel._lens.uses_source_ports()
        assert not panel._lens.uses_black_field_lumen()
        assert not panel._lens.uses_twinkling_star_specks()
        assert not panel._lens.uses_rotating_wire_geometry()
        assert not panel._lens.uses_evidence_route_lens()
        assert panel._lens.uses_segment_endpoint_language()
        assert panel._lens.uses_quiet_replay_teaching_surface()
        assert panel._lens.uses_cursor_scale_micro_symbols()
        assert panel._composer.uses_source_ports()
        assert not panel._composer.uses_black_field_lumen()
        assert panel._composer.uses_quiet_replay_teaching_surface()
        assert panel._composer.uses_cursor_scale_micro_symbols()
        assert not panel.uses_replay_black_field()
        assert not panel.uses_replay_motion_accents()
        assert not panel.uses_black_field_lumen()
        assert not panel.uses_shared_micro_scene_accents()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert not panel._ambient_timer.isActive()
        assert panel.uses_quiet_replay_teaching_surface()
        assert panel.uses_cursor_scale_micro_symbols()
        assert panel._composer_route.uses_source_ports()
        assert panel._composer_route.uses_segment_endpoint_language()
        assert not panel._composer_route.uses_black_field_lumen()
        assert panel._composer_route.uses_quiet_replay_teaching_surface()
        assert panel._composer_route.uses_cursor_scale_micro_symbols()
        assert panel._input_shell.uses_source_ports()
        assert not panel._input_shell.uses_black_field_lumen()
        assert not panel._input_shell.uses_twinkling_star_specks()
        assert not panel._input_shell.uses_rotating_wire_geometry()
        assert panel._input_shell.uses_quiet_replay_teaching_surface()
        assert panel._input_shell.uses_cursor_scale_micro_symbols()
        assert not panel._send_btn.uses_source_port()
        assert panel._send_btn.uses_unboxed_command_glyph()
        assert panel._send_btn.uses_cursor_scale_micro_symbols()
        assert not panel._quick_btn.uses_source_port()
        assert panel._quick_btn.uses_unboxed_command_glyph()
        assert panel._quick_btn.uses_cursor_scale_micro_symbols()
        assert panel._quick_btn.accessibleName() == "复盘这一行"
        assert panel._quick_btn.minimumWidth() == 164
        assert panel._quick_btn.minimumHeight() == 42
        assert panel._quick_btn.LABEL_POINT_SIZE == 12
        assert panel._lens.BODY_POINT_SIZE == 11
        assert panel._lens.STAGE_POINT_SIZE == 10
        assert panel._view.BODY_POINT_SIZE == 11
        assert panel._view.font().pointSize() == 11
        assert panel._input.BODY_POINT_SIZE == 13
        assert panel._input.font().pointSize() == 13
        assert panel._thinking_signal._trace.LABEL_POINT_SIZE == 9
        assert "font-size: 12px" in panel._thinking_signal._meta_label.styleSheet()
        assert not panel.has_replay_context()
        assert "CHAT_PRIMARY_QSS" not in panel._quick_btn.styleSheet()
        assert "#1A1C1F" not in panel._quick_btn.styleSheet()
        assert panel._send_btn.text() == ""
        assert panel._composer.accessibleDescription() == "输入台尚未绑定代码证据"
        assert panel._composer_route.accessibleName() == "复盘输入路径"
        assert panel._input_shell.accessibleDescription() == "输入尚未绑定代码证据"

        panel.set_current_context("src/app.py", 12, "await run_task()")
        context_html = panel._context_label.text()
        assert "<code>" not in context_html
        assert f"font-family:{theme.FONT_MONO}" in context_html
        assert panel._composer_scope.text() == "绑定第 12 行"
        assert panel._quick_btn.isEnabled()
        assert panel._quick_btn.accessibleName() == "复盘第 12 行"
        assert panel._composer.accessibleDescription() == "输入台已绑定第 12 行代码证据"
        assert panel._composer_route.accessibleDescription() == "第 12 行代码证据 -> 复盘线索 -> AI 复盘"
        assert panel._input_shell.accessibleDescription() == "输入已绑定第 12 行代码证据"
        assert panel._input.placeholderText() == "写下复盘线索 · Enter 发送 · Shift+Enter 换行"

        panel._input.setPlainText("为什么这里要 await？")
        panel._submit_input_text()

        assert sent == ["为什么这里要 await？"]
        assert panel._input.toPlainText() == ""
        assert panel._has_messages
        assert panel.has_replay_context()
        replay_html = panel._view.document().toHtml()
        assert "font-size:15px" in replay_html
        assert "font-size:13px" in replay_html
    finally:
        panel.close()


def test_chat_context_escapes_local_code_evidence(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()

    try:
        panel.set_current_context("src/<entry>.py", 3, "value < threshold")

        context_html = panel._context_label.text()
        assert "&lt;entry&gt;" in context_html
        assert "value &lt; threshold" in context_html
        assert "<entry>" not in context_html
    finally:
        panel.close()


def test_chat_composer_motion_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.set_current_context("src/app.py", 12, "await run_task()")
        app.processEvents()

        assert not panel._ambient_timer.isActive()
        assert panel._input_shell.accessibleDescription() == "输入已绑定第 12 行代码证据"
        assert not panel._input_shell._timer.isActive()

        panel._input_shell.set_animation_phase(0.66)
        assert panel._input_shell._phase == 0.66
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
        assert input_box.uses_evidence_review_prompt()
        assert "#000102" not in input_box.styleSheet()
        assert "#000102" not in input_box.viewport().styleSheet()
    finally:
        input_box.close()


def test_chat_panel_error_uses_replay_source_article(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.append_error("LLM 调用失败:\nAPI key 缺失")
        app.processEvents()

        plain = panel._view.toPlainText()
        assert "REPLAY SOURCE / ERR" in plain
        assert "AI 复盘中断" in plain
        assert "当前代码上下文已经保留" in plain
        assert "检查模型连接" in plain
        assert panel._thinking_signal.isVisible()
        assert panel._thinking_signal._title_label.text() == "复盘中断"
        assert "LLM 调用失败" in panel._thinking_signal._detail_label.text()
        assert panel._thinking_signal._trace._mode == "error"
        assert not panel._thinking_signal._timer.isActive()
    finally:
        panel.close()


def test_chat_panel_exposes_anchor_retry_and_restores_controls(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.set_current_context("app.py", 1, "async def build_route(agent, project):")
        panel.add_user_replay_entry("复盘第 1 行")
        panel.set_stream_mode("anchor")
        panel._active_stream_line = 1
        panel._set_stream_controls_running()
        panel.append_assistant_start()
        panel.append_assistant_chunk("未完成的半截回复")

        assert panel._quick_btn.text() == "正在复盘第 1 行"
        assert not panel._quick_btn.isEnabled()
        assert not panel._send_btn.isEnabled()
        assert panel._input.isReadOnly()

        panel._on_stream_failed("连接暂时不可用")
        app.processEvents()

        failed_ledger = panel._view.toPlainText()
        assert "AI 复盘中断" in failed_ledger
        assert "未完成的半截回复" not in failed_ledger
        assert "从这行代码展开复盘" not in failed_ledger
        assert panel._quick_btn.text() == "重试本次复盘"
        assert panel._quick_btn.accessibleName() == "重新复盘第 1 行"
        assert panel._quick_btn.toolTip() == "重试第 1 行的代码复盘"
        assert panel._quick_btn.isEnabled()
        assert panel._send_btn.isEnabled()
        assert not panel._input.isReadOnly()

        retried: list[int] = []
        replayed: list[int] = []
        panel.retry_line_requested.connect(retried.append)
        panel.explain_line_requested.connect(replayed.append)
        panel._quick_btn.click()

        assert retried == [1]
        assert replayed == []
        retry_ledger = panel._view.toPlainText()
        assert retry_ledger.count("复盘第 1 行") == 1
        assert "未完成的半截回复" not in retry_ledger
        assert "AI 复盘中断" not in retry_ledger
        assert "LLM 调用失败" not in retry_ledger
    finally:
        panel.close()


def test_chat_panel_recovered_retry_only_shows_successful_attempt(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.set_current_context("app.py", 1, "async def build_route(agent, project):")
        panel.add_user_replay_entry("复盘第 1 行")
        panel.set_stream_mode("anchor")
        panel._active_stream_line = 1
        panel.append_assistant_start()
        panel.append_assistant_chunk("旧的半截回复")
        panel._on_stream_failed("连接暂时不可用")

        panel._quick_btn.click()
        panel.append_assistant_start()
        panel.append_assistant_chunk("这是恢复后的完整解释。")
        panel.append_assistant_done()
        app.processEvents()

        plain = panel._view.toPlainText()
        assert plain.count("复盘第 1 行") == 1
        assert "这是恢复后的完整解释。" in plain
        assert "旧的半截回复" not in plain
        assert "AI 复盘中断" not in plain
        assert "LLM 调用失败" not in plain
    finally:
        panel.close()


def test_chat_panel_empty_reply_uses_recovery_source_article(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.append_assistant_start()
        panel.append_assistant_done()
        app.processEvents()

        plain = panel._view.toPlainText()
        assert "REPLAY SOURCE / AI" in plain
        assert "REPLAY SOURCE / ERR" in plain
        assert "复盘未形成" in plain
        assert "AI 这次没有返回可读内容" in plain
        assert "代码证据 → 复盘线索 → 复盘" in plain
        assert "(AI 这次没生成回复" not in plain
        assert not panel._thinking_signal.isVisible()
    finally:
        panel.close()


def test_chat_panel_replay_thread_uses_source_articles(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.set_current_context("src/app.py", 12, "await run_task()")
    panel.show()
    app.processEvents()

    try:
        panel.add_user_replay_entry("为什么这里要 await？")
        panel.append_assistant_start()
        panel.append_assistant_chunk("因为后面的逻辑需要已完成的结果。")
        panel.append_assistant_done()
        app.processEvents()

        plain = panel._view.toPlainText()
        assert "REPLAY SOURCE / USER" in plain
        assert "REPLAY SOURCE / AI" in plain
        assert "EVIDENCE - CUE - REVIEW" in plain
        assert "CODE - QUESTION - REVIEW" not in plain
        assert "复盘线索" in plain
        assert "绑定代码证据 · 第 12 行" in plain
        assert "AI 复盘草稿" in plain
        assert "代码证据 → 复盘线索 → 练习固化" in plain
        assert "因为后面的逻辑需要已完成的结果。" in plain
    finally:
        panel.close()


def test_chat_panel_thinking_uses_replay_signal(monkeypatch) -> None:
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.set_current_context("src/app.py", 12, "await run_task()")
    panel.show()
    app.processEvents()

    try:
        panel.append_assistant_start()
        app.processEvents()

        assert panel._thinking_signal.isVisible()
        assert panel._thinking_signal._title_label.text() == "复盘信号生成中"
        assert "第 12 行" in panel._thinking_signal._meta_label.text()
        assert not panel._thinking_signal.uses_source_ports()
        assert not panel._thinking_signal.uses_black_field_lumen()
        assert not panel._thinking_signal.uses_twinkling_star_specks()
        assert not panel._thinking_signal.uses_rotating_wire_geometry()
        assert panel._thinking_signal.uses_quiet_replay_teaching_surface()
        assert panel._thinking_signal.uses_cursor_scale_micro_symbols()
        assert panel._thinking_signal.uses_backend_progress_binding()
        assert panel._thinking_signal.uses_open_backend_route()
        assert not panel._thinking_signal._trace.uses_source_ports()
        assert not panel._thinking_signal._trace.uses_black_field_lumen()
        assert not panel._thinking_signal._trace.uses_twinkling_star_specks()
        assert not panel._thinking_signal._trace.uses_rotating_wire_geometry()
        assert panel._thinking_signal._trace.uses_quiet_replay_teaching_surface()
        assert panel._thinking_signal._trace.uses_cursor_scale_micro_symbols()
        assert panel._thinking_signal._trace.uses_realtime_backend_queue()
        assert panel._thinking_signal._trace.uses_open_backend_route()
        assert panel._thinking_signal._timer.isActive()

        event = {
            "task": "chat_replay",
            "active_index": 2,
            "title": "接收回复",
            "message": "已接收 128 字符",
            "chars": 128,
            "queue": [
                {"code": "01", "label": "整理上下文", "state": "done"},
                {"code": "02", "label": "连接模型", "state": "done"},
                {"code": "03", "label": "接收回复", "state": "active"},
                {"code": "04", "label": "完成复盘", "state": "pending"},
            ],
        }
        panel.apply_stream_progress(event)
        app.processEvents()

        assert panel.current_stream_progress() == event
        assert panel._thinking_signal._trace.queue_snapshot()[2]["state"] == "active"
        assert panel._thinking_signal._trace.queue_event_clock()["active_index"] == 2
        assert panel._thinking_signal._trace.queue_event_clock()["chars"] == 128

        panel.append_assistant_chunk("解释内容")
        app.processEvents()

        assert panel._thinking_signal.isVisible()
        panel.append_assistant_done()
        app.processEvents()
        assert not panel._thinking_signal.isVisible()
        assert not panel._thinking_signal._timer.isActive()
    finally:
        panel.close()


def test_chat_replay_error_auto_hide_is_owned_by_widget(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import _ChatReplaySignal

    app = QApplication.instance() or QApplication([])
    signal = _ChatReplaySignal()
    signal.show()
    signal.show_error("连接失败", auto_hide_ms=10)

    assert signal._auto_hide_timer.parent() is signal
    assert signal._auto_hide_timer.isSingleShot()
    assert signal._auto_hide_timer.isActive()

    signal.show_running("第 12 行")
    assert not signal._auto_hide_timer.isActive()

    signal.show_error("连接失败", auto_hide_ms=10)
    signal.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QTest.qWait(30)
    app.processEvents()


def test_stream_worker_emits_backend_lifecycle_progress() -> None:
    from debrief.ui.chat_panel import StreamWorker

    async def build_stream(_retry_callback):
        yield "a" * 60
        yield "b" * 60

    worker = StreamWorker(build_stream, model="anthropic/claude-opus-4-6")
    events: list[dict] = []
    chunks: list[str] = []
    finished: list[str] = []
    worker.progress.connect(events.append)
    worker.chunk.connect(chunks.append)
    worker.finished.connect(finished.append)

    worker.run()

    assert [event["active_index"] for event in events] == [0, 1, 2, 3]
    assert events[2]["chars"] == 60
    assert events[-1]["chars"] == 120
    assert all(event["model"] == "anthropic/claude-opus-4-6" for event in events)
    assert "Claude Opus 4.6" in events[1]["message"]
    assert events[-1]["queue"][-1] == {
        "code": "04",
        "label": "完成复盘",
        "state": "done",
    }
    assert chunks == ["a" * 60, "b" * 60]
    assert finished == ["a" * 60 + "b" * 60]


def test_stream_worker_exposes_model_retry_as_backend_progress() -> None:
    from debrief.ui.chat_panel import StreamWorker

    async def build_stream(retry_callback):
        retry_callback({
            "model": "anthropic/claude-opus-4-6",
            "next_attempt": 2,
            "max_attempts": 3,
            "delay_seconds": 0.6,
            "kind": "rate_limit",
        })
        yield "recovered"

    worker = StreamWorker(build_stream, model="anthropic/claude-opus-4-6")
    events: list[dict] = []
    worker.progress.connect(events.append)

    worker.run()

    reconnect = next(event for event in events if event.get("retry"))
    assert reconnect["active_index"] == 1
    assert reconnect["title"] == "正在重新连接 Claude Opus 4.6"
    assert reconnect["message"] == "请求较多，0.6 秒后进行第 2/3 次连接。"
    assert reconnect["queue"][1]["state"] == "active"


def test_stream_worker_returns_actionable_error_without_traceback() -> None:
    from debrief.ui.chat_panel import StreamWorker

    class _AuthError(RuntimeError):
        status_code = 401

    async def build_stream(_retry_callback):
        raise _AuthError("request headers contained a secret")
        yield "never"

    worker = StreamWorker(build_stream, model="openai/gpt-5")
    failures: list[str] = []
    worker.failed.connect(failures.append)

    worker.run()

    assert failures == ["模型凭据未通过验证，请在“选择大模型”中检查 API Key。"]
    assert "Traceback" not in failures[0]
    assert "secret" not in failures[0]


def test_stream_worker_cancels_blocked_async_stream() -> None:
    from PySide6.QtCore import QCoreApplication, QThread, Qt

    from debrief.ui.chat_panel import StreamWorker

    app = QCoreApplication.instance() or QCoreApplication([])

    async def build_stream(_retry_callback):
        await asyncio.sleep(60)
        yield "never"

    thread = QThread()
    worker = StreamWorker(build_stream)
    worker.moveToThread(thread)
    thread.finished.connect(worker.deleteLater)
    thread.started.connect(worker.run)
    worker.finished.connect(thread.quit, Qt.ConnectionType.DirectConnection)
    worker.failed.connect(thread.quit, Qt.ConnectionType.DirectConnection)
    thread.start()
    deadline = time.monotonic() + 1.0
    while worker._task is None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    worker.request_stop()

    assert thread.wait(1000)
    thread.deleteLater()
    app.processEvents()


def test_chat_panel_retires_old_model_stream_without_accepting_completion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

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
    panel = ChatPanel()
    panel.set_current_context("app.py", 7, "trace = await read_history(project)")
    worker = _Worker()
    thread = _Thread()
    panel._worker = worker
    panel._thread = thread
    panel._streaming = True
    panel._active_stream_line = 7
    finished: list[str] = []
    panel.assistant_finished.connect(finished.append)

    assert panel.retire_for_model_change()
    assert panel._input.isReadOnly()
    assert not panel._send_btn.isEnabled()
    assert not panel._quick_btn.isEnabled()
    assert panel._quick_btn.text() == "正在结束旧模型连接"
    panel.append_assistant_chunk("旧模型片段")
    panel._on_stream_done("旧模型完整答案")
    app.processEvents()

    assert worker.stop_requested
    assert thread.interrupted and thread.quit_called
    assert finished == []
    assert panel._thread is None
    assert not panel._input.isReadOnly()
    assert panel._send_btn.isEnabled()
    assert panel._quick_btn.isEnabled()
    assert "旧模型完整答案" not in panel._view.toPlainText()
    assert "复盘模型已切换" in panel._view.toPlainText()


def test_chat_panel_retires_stream_and_context_when_project_changes(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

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
    panel = ChatPanel()
    panel.set_current_context("old/app.py", 7, "old_project_call()")
    panel.append_assistant_start()
    worker = _Worker()
    thread = _Thread()
    panel._worker = worker
    panel._thread = thread
    finished: list[str] = []
    panel.assistant_finished.connect(finished.append)

    assert panel.retire_for_project_change()
    panel.clear()
    panel.set_current_context(None, None, None)
    panel.append_assistant_chunk("上一个项目的迟到回复")
    panel._on_stream_done("上一个项目的迟到回复")
    app.processEvents()

    assert worker.stop_requested
    assert thread.interrupted and thread.quit_called
    assert finished == []
    assert panel._thread is None
    assert panel._current_line is None
    assert panel._current_file_path is None
    assert not panel._quick_btn.isEnabled()
    assert panel._context_label.text() == "尚未选中代码"
    assert "上一个项目的迟到回复" not in panel._view.toPlainText()
    assert "复盘模型已切换" not in panel._view.toPlainText()


def test_chat_panel_replay_signal_uses_hard_source_trace_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/chat_panel.py"
    ).read_text(encoding="utf-8")

    banned_terms = (
        "drawRoundedRect",
        "radius=",
        "corner=",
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
        "material",
        "Material",
        "pill",
        "Pill",
        "replay_article_card",
        "empty_replay_card",
        "user_replay_card",
        "web-style replay card",
        "answer card",
        "bubble",
        "气泡",
        "insertTable(1, 2",
        "QTextLength.Type.FixedLength, 3",
        "border-radius",
        "border-left",
        "top_line = QLinearGradient",
        "left = QLinearGradient(QPointF(rect.left() + 1",
        "bottom = QLinearGradient(QPointF(rect.left() + 10",
        "继续追问这一行代码",
        "先在左侧点一行代码",
        "证据追问",
        "#000102",
        "用户问题",
        "聊天区",
        "CODE - QUESTION - REVIEW",
        "代码证据 → 问题 → 复盘",
        "复盘问题",
        "这里会把证据、问题",
        "这次问题",
    )
    for term in banned_terms:
        assert term not in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_replay_black_field" in source
    assert "_paint_replay_motion_accents" in source
    assert "_paint_replay_wire_space" in source
    assert "_paint_replay_coordinate_aperture" in source
    assert "uses_replay_coordinate_aperture" in source
    assert "set_visual_phase" in source
    assert "paint_black_field_lumen" in source
    assert "paint_micro_scene_accents" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "_ReplayLedgerView" in source
    assert "uses_evidence_route_lens" in source
    assert "uses_replay_black_field" in source
    assert "uses_replay_motion_accents" in source
    assert "uses_black_field_lumen" in source
    assert "uses_shared_micro_scene_accents" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_quiet_replay_teaching_surface" in source
    assert "uses_cursor_scale_micro_symbols" in source
    assert "uses_evidence_review_prompt" in source
    assert "写下复盘线索" in source
    assert "代码证据复盘输入框" in source
    assert "EVIDENCE - CUE - REVIEW" in source
    assert "复盘线索 -> AI 复盘" in source
    assert "复盘提问" not in source
    assert "AI 讲解" not in source
    assert "REPLAY SOURCE /" in source
    assert "add_user_replay_entry" in source
    assert "insertTable(1, 1" in source
    assert "孤立聊天" not in source
    assert "再问 AI" not in source


def test_chat_panel_thinking_signal_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.chat_panel import ChatPanel

    app = QApplication.instance() or QApplication([])
    panel = ChatPanel()
    panel.show()
    app.processEvents()

    try:
        panel.append_assistant_start()
        app.processEvents()

        assert panel._thinking_signal.isVisible()
        assert not panel._thinking_signal._timer.isActive()
        assert panel._thinking_signal.accessibleName() == "复盘生成状态"
    finally:
        panel.close()
