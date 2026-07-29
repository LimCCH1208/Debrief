from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class _Config:
    model: str = "deepseek/deepseek-v4-pro"


class _StreamingRouter:
    config = _Config()

    def __init__(self) -> None:
        self.request_priority = None

    async def ask_with_messages(self, _messages, *, request_priority=0):
        self.request_priority = request_priority
        for chunk in ("今天梳理了 ", "worker.progress ", "到 UI queue 的链路。"):
            yield chunk


def test_daily_summary_emits_streaming_backend_progress() -> None:
    from debrief.engine.daily_summary import generate_summary

    events: list[dict] = []
    router = _StreamingRouter()
    summary = asyncio.run(
        generate_summary(
            router,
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
    assert router.request_priority == -10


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
    assert "worker.progress.connect(" in source
    assert "worker, dlg.apply_generation_progress, event" in source


def test_daily_summary_from_previous_project_is_discarded(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

        def emit(self, *args) -> None:
            for callback in list(self.callbacks):
                callback(*args)

    class _DailyWorker:
        instances = []

        def __init__(self, *_args) -> None:
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.finished = _Signal()
            self.started = False
            self.stop_requested = False
            self.instances.append(self)

        def start(self) -> None:
            self.started = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self.started and not self.stop_requested

        def request_stop(self) -> None:
            self.stop_requested = True

        def wait(self, _wait_ms: int) -> bool:
            return True

    class _Dialog:
        def __init__(self) -> None:
            self.summary = ""

        def set_generating(self) -> None:
            pass

        def apply_generation_progress(self, _event) -> None:
            pass

        def set_error(self, _error: str) -> None:
            pass

        def set_summary(self, summary: str) -> None:
            self.summary = summary

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "DailySummaryWorker", _DailyWorker)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    first_id = db.upsert_project(str(first), "first")
    second_id = db.upsert_project(str(second), "second")
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    dialog = _Dialog()

    try:
        window._project_id = first_id
        window._project_root = first
        window._generate_summary_for(
            "2026-07-20",
            [{"file_path": "first.py", "line": 1}],
            dialog,
        )
        worker = _DailyWorker.instances[-1]

        window._project_epoch += 1
        window._project_id = second_id
        window._project_root = second
        worker.finished_ok.emit("first project summary")
        app.processEvents()

        assert dialog.summary == ""
        assert db.get_daily_summary(first_id, "2026-07-20") is None
        assert db.get_daily_summary(second_id, "2026-07-20") is None
    finally:
        worker.request_stop()
        window.close()


def test_daily_summary_workers_remain_tracked_until_each_finishes(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

        def emit(self, *args) -> None:
            for callback in list(self.callbacks):
                callback(*args)

    class _DailyWorker:
        instances = []

        def __init__(self, *_args) -> None:
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.finished = _Signal()
            self.running = False
            self.instances.append(self)

        def start(self) -> None:
            self.running = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self.running

        def request_stop(self) -> None:
            self.running = False

        def wait(self, _wait_ms: int) -> bool:
            return True

        def finish(self) -> None:
            self.running = False
            self.finished.emit()

    class _Dialog:
        def set_generating(self) -> None:
            pass

        def apply_generation_progress(self, _event) -> None:
            pass

        def set_error(self, _error: str) -> None:
            pass

        def set_summary(self, _summary: str) -> None:
            pass

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "DailySummaryWorker", _DailyWorker)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)

    try:
        window._generate_summary_for("2026-07-20", [], _Dialog())
        first = _DailyWorker.instances[-1]
        window._generate_summary_for("2026-07-21", [], _Dialog())
        second = _DailyWorker.instances[-1]

        assert window._daily_workers == {first, second}
        assert window._daily_workers_by_key == {
            (None, "2026-07-20"): first,
            (None, "2026-07-21"): second,
        }
        assert window._last_daily_worker is second

        first.finish()
        assert window._daily_workers == {second}
        assert window._daily_workers_by_key == {
            (None, "2026-07-21"): second,
        }
        assert window._last_daily_worker is second

        second.finish()
        assert window._daily_workers == set()
        assert window._daily_workers_by_key == {}
        assert window._last_daily_worker is None
    finally:
        for worker in _DailyWorker.instances:
            worker.request_stop()
        window.close()


def test_reopened_daily_summary_reuses_the_active_model_worker(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

        def emit(self, *args) -> None:
            for callback in list(self.callbacks):
                callback(*args)

    class _DailyWorker:
        instances = []

        def __init__(self, *_args) -> None:
            self.progress = _Signal()
            self.finished_ok = _Signal()
            self.finished_err = _Signal()
            self.finished = _Signal()
            self.running = False
            self.instances.append(self)

        def start(self) -> None:
            self.running = True

        def isRunning(self) -> bool:  # noqa: N802 - Qt-compatible test double
            return self.running

        def request_stop(self) -> None:
            self.running = False

        def wait(self, _wait_ms: int) -> bool:
            return True

        def finish(self) -> None:
            self.running = False
            self.finished.emit()

    class _Dialog:
        def __init__(self) -> None:
            self.generating = 0
            self.progress_events = []
            self.summary = ""
            self.error = ""

        def set_generating(self) -> None:
            self.generating += 1

        def apply_generation_progress(self, event) -> None:
            self.progress_events.append(event)

        def set_error(self, error: str) -> None:
            self.error = error

        def set_summary(self, summary: str) -> None:
            self.summary = summary

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "DailySummaryWorker", _DailyWorker)
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    project = tmp_path / "project"
    project.mkdir()
    project_id = db.upsert_project(str(project), project.name)
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window._project_id = project_id
    window._project_root = project
    first_dialog = _Dialog()
    reopened_dialog = _Dialog()
    evidence = [{"evidence_type": "learning", "content": "完成第一关"}]

    try:
        window._generate_summary_for("2026-07-20", evidence, first_dialog)
        worker = _DailyWorker.instances[-1]
        window._generate_summary_for("2026-07-20", evidence, reopened_dialog)

        assert len(_DailyWorker.instances) == 1
        assert window._daily_workers == {worker}
        assert window._daily_workers_by_key == {
            (project_id, "2026-07-20"): worker,
        }
        worker.progress.emit({"task": "daily_summary", "chars": 24})
        assert first_dialog.progress_events == [
            {"task": "daily_summary", "chars": 24}
        ]
        assert reopened_dialog.progress_events == [
            {"task": "daily_summary", "chars": 24}
        ]

        worker.finished_ok.emit("今天完成了第一关。")
        app.processEvents()
        assert first_dialog.summary == "今天完成了第一关。"
        assert reopened_dialog.summary == "今天完成了第一关。"
        assert db.get_daily_summary(project_id, "2026-07-20")["summary"] == (
            "今天完成了第一关。"
        )

        worker.finish()
        assert window._daily_workers == set()
        assert window._daily_workers_by_key == {}
    finally:
        worker.request_stop()
        window.close()


def test_existing_daily_summary_disables_regeneration_without_a_model(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.data.config_store import ConfigManager
    from debrief.data.db import DB
    from debrief.ui import main_window as main_window_module
    from debrief.ui.main_window import MainWindow

    class _Signal:
        def __init__(self) -> None:
            self.callbacks = []

        def connect(self, callback) -> None:
            self.callbacks.append(callback)

    class _Button:
        def __init__(self) -> None:
            self.enabled = True
            self.clicked = _Signal()

        def setEnabled(self, enabled: bool) -> None:  # noqa: N802
            self.enabled = enabled

    class _Dialog:
        instances = []

        def __init__(self, *_args) -> None:
            self._regen = _Button()
            self.summary = ""
            self.meta = None
            self.instances.append(self)

        def set_meta(self, sessions: int, messages: int) -> None:
            self.meta = (sessions, messages)

        def set_summary(self, summary: str) -> None:
            self.summary = summary
            self._regen.setEnabled(True)

        def exec(self) -> int:
            return 0

    monkeypatch.setattr(MainWindow, "_refresh_agents", lambda self: None)
    monkeypatch.setattr(main_window_module, "DaySummaryDialog", _Dialog)
    monkeypatch.setattr(
        main_window_module,
        "has_model_credentials",
        lambda *_args: False,
    )
    app = QApplication.instance() or QApplication([])
    db = DB(tmp_path / "debrief.sqlite3")
    project = tmp_path / "project"
    project.mkdir()
    project_id = db.upsert_project(str(project), project.name)
    db.upsert_daily_summary(
        project_id,
        "2026-07-20",
        "今天理清了入口函数。",
        1,
        2,
        1,
    )
    window = MainWindow(ConfigManager(tmp_path / "config.json"), db)
    window._project_id = project_id
    window._project_root = project

    try:
        window._show_day_summary("2026-07-20", window)
        dialog = _Dialog.instances[-1]
        assert dialog.summary == "今天理清了入口函数。"
        assert dialog._regen.enabled is False
        assert dialog._regen.clicked.callbacks == []
    finally:
        window.close()
