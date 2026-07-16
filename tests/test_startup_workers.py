from __future__ import annotations

import asyncio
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


def test_agent_scan_worker_reuses_cached_icons(monkeypatch) -> None:
    from debrief.app import workers

    calls = []
    expected = [object()]

    def fake_icons(*, force: bool):
        calls.append(force)
        return {"claude": "/tmp/claude.png"}

    monkeypatch.setattr(workers.agent_icons, "ensure_all_icons", fake_icons)
    monkeypatch.setattr(workers.agent_discovery, "discover_all", lambda icons: expected)

    completed = []
    worker = workers.AgentScanWorker()
    worker.finished_ok.connect(completed.append)
    worker.run()

    assert calls == [False]
    assert completed == [expected]


def test_agent_discovery_does_not_start_model_backed_tagline_generation() -> None:
    from debrief.ui.main_window import MainWindow

    class _AgentView:
        agents = None

        def set_agents(self, agents) -> None:
            self.agents = agents

    class _Agent:
        project_count = 2

    window = type(
        "Window",
        (),
        {
            "_agent_view": _AgentView(),
            "_reset_agent_overview_scroll": lambda self: None,
        },
    )()
    window._kick_off_tagline_worker = lambda: (_ for _ in ()).throw(
        AssertionError("startup discovery must stay local-only")
    )

    MainWindow._on_agents_discovered(window, [_Agent()])

    assert len(window._agent_view.agents) == 1
