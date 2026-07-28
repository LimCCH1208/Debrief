from __future__ import annotations

import asyncio
from pathlib import Path
import threading
import time


def _wait_until(predicate, timeout: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_async_worker_request_stop_cancels_active_task() -> None:
    from debrief.util.async_worker import AsyncWorker

    class SleepingWorker(AsyncWorker):
        async def _work(self):
            await asyncio.sleep(30)

        def _on_ok(self, _result) -> None:
            raise AssertionError("cancelled worker must not finish normally")

        def _on_err(self, _error: Exception) -> None:
            raise AssertionError("cancellation is not a worker failure")

    worker = SleepingWorker()
    worker.start()
    assert _wait_until(lambda: getattr(worker, "_async_task", None) is not None)

    started = time.monotonic()
    worker.request_stop()

    assert worker.wait(1500)
    assert time.monotonic() - started < 1.5


def test_async_worker_drains_default_executor_before_thread_exit() -> None:
    from debrief.util.async_worker import AsyncWorker

    executor_started = threading.Event()
    allow_executor_exit = threading.Event()

    class ExecutorWorker(AsyncWorker):
        async def _work(self):
            loop = asyncio.get_running_loop()

            def blocking_work() -> None:
                executor_started.set()
                allow_executor_exit.wait(timeout=3)

            await loop.run_in_executor(None, blocking_work)

        def _on_ok(self, _result) -> None:
            raise AssertionError("cancelled worker must not finish normally")

        def _on_err(self, _error: Exception) -> None:
            raise AssertionError("cancellation is not a worker failure")

    worker = ExecutorWorker()
    worker.start()
    assert executor_started.wait(timeout=1)

    worker.request_stop()

    assert not worker.wait(100)
    allow_executor_exit.set()
    assert worker.wait(1500)


def test_async_worker_closes_executor_coroutine_discarded_by_cancellation() -> None:
    from debrief.util.async_worker import AsyncWorker

    executor_started = threading.Event()
    allow_executor_return = threading.Event()
    created_coroutines = []

    async def executor_coroutine() -> None:
        await asyncio.sleep(0)

    class ExecutorCoroutineWorker(AsyncWorker):
        async def _work(self):
            loop = asyncio.get_running_loop()

            def build_coroutine():
                executor_started.set()
                allow_executor_return.wait(timeout=3)
                coroutine = executor_coroutine()
                created_coroutines.append(coroutine)
                return coroutine

            coroutine = await loop.run_in_executor(None, build_coroutine)
            await coroutine

        def _on_ok(self, _result) -> None:
            raise AssertionError("cancelled worker must not finish normally")

        def _on_err(self, _error: Exception) -> None:
            raise AssertionError("cancellation is not a worker failure")

    worker = ExecutorCoroutineWorker()
    worker.start()
    assert executor_started.wait(timeout=1)

    worker.request_stop()
    allow_executor_return.set()

    assert worker.wait(1500)
    assert len(created_coroutines) == 1
    assert created_coroutines[0].cr_frame is None


def test_async_worker_awaits_executor_coroutine_on_normal_completion() -> None:
    from debrief.util.async_worker import AsyncWorker

    completed = threading.Event()
    results = []

    async def executor_coroutine() -> str:
        await asyncio.sleep(0)
        completed.set()
        return "finished"

    class ExecutorCoroutineWorker(AsyncWorker):
        async def _work(self):
            loop = asyncio.get_running_loop()
            coroutine = await loop.run_in_executor(None, executor_coroutine)
            return await coroutine

        def _on_ok(self, result) -> None:
            results.append(result)

        def _on_err(self, error: Exception) -> None:
            raise AssertionError(f"normal worker failed: {error}")

    worker = ExecutorCoroutineWorker()
    worker.start()

    assert worker.wait(1500)
    assert completed.is_set()
    assert results == ["finished"]


def test_async_worker_preserves_structured_model_error_for_ui_dispatch() -> None:
    from debrief.engine.curriculum_planner import CurriculumModelError
    from debrief.util.async_worker import AsyncWorker

    captured: list[Exception] = []

    class FailingWorker(AsyncWorker):
        async def _work(self):
            raise CurriculumModelError(
                "模型连接暂时不可用",
                stage="lesson_detail",
                kind="connection",
                status_code=503,
            )

        def _on_ok(self, _result) -> None:
            raise AssertionError("failed worker must not finish normally")

        def _on_err(self, error: Exception) -> None:
            captured.append(error)

    worker = FailingWorker()
    worker.run()

    assert captured == [worker._debrief_last_error]
    assert worker._debrief_last_error.kind == "connection"
    assert worker._debrief_last_error.status_code == 503


def test_agent_scan_worker_reuses_cached_icons(monkeypatch) -> None:
    from debrief.app import workers
    from debrief.engine.agent_discovery import AgentInfo

    calls = []
    expected = [AgentInfo(id="claude_code", name="Claude Code", icon_path=None, projects=[])]

    def fake_icons(*, force: bool):
        calls.append(force)
        return {"claude": "/tmp/claude.png"}

    monkeypatch.setattr(workers.agent_icons, "ensure_all_icons", fake_icons)
    monkeypatch.setattr(
        workers.agent_discovery,
        "discover_all",
        lambda icons, **_kwargs: expected,
    )
    monkeypatch.setattr(workers.project_namer, "prepare_local_project_indexes", lambda paths: {})

    completed = []
    worker = workers.AgentScanWorker()
    worker.finished_ok.connect(completed.append)
    worker.run()

    assert calls == [False]
    assert completed == [expected]


def test_agent_scan_worker_prepares_project_indexes_before_emit(monkeypatch) -> None:
    from debrief.app import workers
    from debrief.engine.agent_discovery import AgentInfo, AgentProject

    agents = [
        AgentInfo(
            id="codex",
            name="Codex",
            icon_path=None,
            projects=[
                AgentProject(path="/tmp/alpha", name="alpha", last_active=""),
                AgentProject(path="/tmp/beta", name="beta", last_active=""),
            ],
        )
    ]
    expected_indexes = {"/tmp/alpha": {"title": "Alpha"}}
    prepared: list[list[str]] = []

    monkeypatch.setattr(workers.agent_icons, "ensure_all_icons", lambda *, force: {})
    monkeypatch.setattr(
        workers.agent_discovery,
        "discover_all",
        lambda icons, **_kwargs: agents,
    )
    monkeypatch.setattr(
        workers.project_namer,
        "prepare_local_project_indexes",
        lambda paths: prepared.append(paths) or expected_indexes,
    )

    completed = []
    worker = workers.AgentScanWorker()
    worker.finished_ok.connect(completed.append)
    worker.run()

    assert prepared == [["/tmp/alpha", "/tmp/beta"]]
    assert worker.project_indexes == expected_indexes
    assert completed == [agents]


def test_project_index_worker_builds_details_only_for_opened_agent_paths(
    monkeypatch,
) -> None:
    from debrief.app import workers

    prepared: list[list[str]] = []
    monkeypatch.setattr(
        workers.project_namer,
        "prepare_detailed_local_project_indexes",
        lambda paths: prepared.append(paths)
        or {
            path: {"title": Path(path).name, "source": "local"}
            for path in paths
        },
    )
    completed: list[dict] = []
    worker = workers.ProjectIndexWorker(["/tmp/alpha", "/tmp/beta", "/tmp/alpha"])
    worker.finished_ok.connect(completed.append)

    worker.run()

    assert prepared == [["/tmp/alpha", "/tmp/beta"]]
    assert completed == [
        {
            "/tmp/alpha": {"title": "alpha", "source": "local"},
            "/tmp/beta": {"title": "beta", "source": "local"},
        }
    ]


def test_agent_scan_worker_reuses_prepared_icons_without_pillow_work(monkeypatch) -> None:
    from debrief.app import workers

    prepared_icons = {"codex": Path("/tmp/codex.png")}
    monkeypatch.setattr(
        workers.agent_icons,
        "ensure_all_icons",
        lambda **_kwargs: (_ for _ in ()).throw(
            AssertionError("prepared icons must bypass worker image generation")
        ),
    )
    monkeypatch.setattr(
        workers.agent_discovery,
        "discover_all",
        lambda icons, **_kwargs: [],
    )
    monkeypatch.setattr(workers.project_namer, "prepare_local_project_indexes", lambda paths: {})

    worker = workers.AgentScanWorker(icons=prepared_icons)
    worker.run()

    assert worker.project_indexes == {}


def test_agent_scan_worker_stops_inside_discovery(monkeypatch) -> None:
    from debrief.app import workers

    entered_scan = False

    def wait_for_stop(_icons, *, cancelled):
        nonlocal entered_scan
        entered_scan = True
        while not cancelled():
            time.sleep(0.001)
        return []

    monkeypatch.setattr(workers.agent_discovery, "discover_all", wait_for_stop)
    monkeypatch.setattr(
        workers.project_namer,
        "prepare_local_project_indexes",
        lambda _paths: (_ for _ in ()).throw(
            AssertionError("cancelled discovery must not build project indexes")
        ),
    )

    worker = workers.AgentScanWorker(icons={})
    worker.start()
    assert _wait_until(lambda: entered_scan)

    worker.request_stop()

    assert worker.wait(1000)
    assert not worker.isRunning()


def test_agent_discovery_does_not_start_model_backed_tagline_generation() -> None:
    from PySide6.QtCore import QObject

    from debrief.ui.main_window import MainWindow

    class _AgentView:
        agents = None

        def set_agents(self, agents, **kwargs) -> None:
            self.agents = agents
            self.kwargs = kwargs

    class _Agent:
        project_count = 2

    window_type = type(
        "Window",
        (QObject,),
        {
            "_agent_view": _AgentView(),
            "_collect_project_learning_states": lambda self, agents: {},
            "_sync_resume_course_entry": lambda self: None,
            "_reset_agent_overview_scroll": lambda self: None,
        },
    )
    window = window_type()
    window._kick_off_tagline_worker = lambda: (_ for _ in ()).throw(
        AssertionError("startup discovery must stay local-only")
    )

    MainWindow._on_agents_discovered(window, [_Agent()])

    assert len(window._agent_view.agents) == 1
    assert window._agent_view.kwargs == {"project_learning_states": {}}
