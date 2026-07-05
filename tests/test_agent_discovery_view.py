from __future__ import annotations

from debrief.engine.agent_discovery import AgentInfo, AgentProject


def test_agent_discovery_shows_designed_empty_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([])
    view.show()
    app.processEvents()

    try:
        assert view._empty_state.isVisible()
        assert view._empty_state._memory_trace.isVisible()
        assert view._empty_state._memory_trace.accessibleName() == "项目记忆接入轨道"
        assert view._drop_signal.accessibleName() == "项目拖入接入信号"
        assert not view._diagnosis.isVisible()
        assert not view._project_list.isVisible()
    finally:
        view.close()


def test_agent_discovery_switches_to_diagnosis_when_project_exists(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    project_root = tmp_path / "demo"
    project_root.mkdir()
    (project_root / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndescription = 'local review target'\n",
        encoding="utf-8",
    )

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([
        AgentInfo(
            id="codex",
            name="Codex",
            icon_path=None,
            projects=[
                AgentProject(
                    path=str(project_root),
                    name="demo",
                    last_active="2026-07-06T00:00:00",
                )
            ],
        )
    ])
    view.show()
    app.processEvents()

    try:
        assert view._diagnosis.isVisible()
        assert not view._empty_state.isVisible()
        assert not view._project_list.isVisible()
    finally:
        view.close()


def test_agent_discovery_empty_trace_respects_reduced_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([])
    view.show()
    app.processEvents()

    try:
        trace = view._empty_state._memory_trace
        trace.set_animation_phase(1.2)
        assert trace.isVisible()
        assert not trace._timer.isActive()
    finally:
        view.close()
