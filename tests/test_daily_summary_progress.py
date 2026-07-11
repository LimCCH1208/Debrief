from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class _Config:
    model: str = "deepseek/deepseek-v4-pro"


class _StreamingRouter:
    config = _Config()

    async def ask_with_messages(self, _messages):
        for chunk in ("今天梳理了 ", "worker.progress ", "到 UI queue 的链路。"):
            yield chunk


def test_daily_summary_emits_streaming_backend_progress() -> None:
    from debrief.engine.daily_summary import generate_summary

    events: list[dict] = []
    summary = asyncio.run(
        generate_summary(
            _StreamingRouter(),
            "2026-07-10",
            [{"role": "user", "file_path": "app.py", "line": 1, "content": "trace"}],
            progress=events.append,
        )
    )

    assert "worker.progress" in summary
    assert [event["active_index"] for event in events[:3]] == [0, 1, 2]
    assert events[-1]["active_index"] == 3
    assert events[-1]["chars"] == len(summary)
    assert events[-1]["queue"][-1] == {
        "code": "04",
        "label": "写入复盘",
        "state": "active",
    }


def test_day_summary_dialog_tracks_backend_generation_event(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-10")
    dialog.set_meta(4, 38)
    dialog.set_generating()
    event = {
        "task": "daily_summary",
        "active_index": 2,
        "title": "Claude Opus 4.6 正在生成当日总结",
        "message": "已接收 180 字符，正在整理当天学习主线。",
        "model": "anthropic/claude-opus-4-6",
        "chars": 180,
        "queue": [{"code": "03", "label": "生成总结", "state": "active"}],
    }
    dialog.apply_generation_progress(event)
    dialog.show()
    app.processEvents()

    try:
        assert dialog.current_generation_progress() == event
        assert dialog._summary_state.text() == "Claude Opus 4.6 / 生成中"
        assert dialog.summary_status() == "180 字符"
        assert "已接收 180 字符" in dialog._summary.toPlainText()
        assert dialog._day_strip.generation_progress_snapshot() == event
        assert dialog._day_strip._active_index() == 2
        assert "180 字" in dialog._day_strip.accessibleDescription()
        assert dialog._day_strip.signal_snapshot()[1]["value"] == "Claude Opus 4.6"
    finally:
        dialog.close()


def test_main_window_binds_daily_summary_progress_to_dialog() -> None:
    from pathlib import Path

    source = Path("src/debrief/ui/main_window.py").read_text(encoding="utf-8")
    assert "worker.progress.connect(dlg.apply_generation_progress)" in source
