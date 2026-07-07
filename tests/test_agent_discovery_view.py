from __future__ import annotations

from debrief.engine.agent_discovery import AgentInfo, AgentProject


def test_agent_discovery_shows_designed_empty_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView, _EmptyMemoryStageRail, _PixelLabel

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([])
    view.show()
    app.processEvents()

    try:
        assert view._empty_state.isVisible()
        assert view._empty_state._memory_trace.isVisible()
        assert view._empty_state._memory_trace.accessibleName() == "项目记忆接入轨道"
        assert "可复盘路线" in view._empty_state._title.text()
        receipt = view._empty_state.findChild(_EmptyMemoryStageRail)
        assert receipt is not None
        assert receipt.accessibleName() == "项目记忆接入凭证"
        assert receipt.uses_source_ports()
        assert "agent 记忆" in receipt.accessibleDescription()
        assert view._drop_signal.accessibleName() == "项目拖入接入坞"
        assert view._hero_signal.accessibleName() == "AI 项目记忆源图谱"
        assert view._hero_signal.uses_source_ports()
        assert view._empty_state._memory_trace.uses_source_ports()
        assert "本地项目记忆汇入" in view._hero_signal.accessibleDescription()
        pixel_labels = {label.text() for label in view.findChildren(_PixelLabel)}
        assert "DEBRIEF / PROJECT MEMORY" in pixel_labels
        assert "SOURCE NODES" in pixel_labels
        assert not view._diagnosis.isVisible()
        assert not view._project_list.isVisible()
    finally:
        view.close()


def test_agent_discovery_switches_to_diagnosis_when_project_exists(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentDiscoveryView,
        _DiagnosisActionGate,
        _DiagnosisLearningOrbit,
        _DiagnosisReadinessDock,
    )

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
        dock = view._diagnosis.findChild(_DiagnosisReadinessDock)
        assert dock is not None
        assert dock.accessibleName() == "复盘诊断准备舱"
        assert "诊断准备就绪" in dock.accessibleDescription()
        assert "预计修复" in dock.accessibleDescription()
        gate = dock.findChild(_DiagnosisActionGate)
        assert gate is not None
        assert gate.accessibleName() == "复盘诊断启动门"
        assert gate.uses_source_ports()
        assert dock._rail.uses_source_ports()
        orbit = view._diagnosis.findChild(_DiagnosisLearningOrbit)
        assert orbit is not None
        assert orbit.accessibleName() == "复盘学习轨道核心"
        assert orbit.uses_source_ports()
        assert "建议路线" in orbit.accessibleDescription()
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
        assert not view._hero_signal._timer.isActive()
    finally:
        view.close()


def test_project_card_exposes_memory_index_strip(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        ProjectCard,
        _ProjectEvidenceGlyph,
        _ProjectMemoryIndexStrip,
        _ProjectReplayGate,
    )

    app = QApplication.instance() or QApplication([])
    project_root = tmp_path / "screen-copilot"
    project_root.mkdir()
    project = AgentProject(
        path=str(project_root),
        name="screen-copilot",
        last_active="2026-07-06T00:00:00",
    )
    index = {
        "title": "screen-copilot",
        "tagline": "人人可用的 AI 桌面屏幕助手",
        "detail": "从屏幕上下文、快捷动作和自动化脚本生成可复盘入口",
        "cues": ["src", "README.md", "automation"],
        "tech": ["Python", "React", "LLM"],
    }

    card = ProjectCard(project, index, compact_row=True)
    card.show()
    app.processEvents()

    try:
        strip = card.findChild(_ProjectMemoryIndexStrip)
        glyph = card.findChild(_ProjectEvidenceGlyph)
        gate = card.findChild(_ProjectReplayGate)
        assert strip is not None
        assert glyph is not None
        assert gate is not None
        assert card.minimumHeight() >= 150
        assert card.accessibleName() == "项目复盘: screen-copilot"
        assert gate.accessibleName() == "项目复盘启动门"
        assert "AI 桌面屏幕助手" in card.accessibleDescription()
        assert "Python" in card.accessibleDescription()
        assert glyph.accessibleName() == "项目代码证据节点"
        assert "3 个记忆线索" in glyph.accessibleDescription()
        glyph.set_hovered(True)
        assert glyph._hovered
        glyph.set_hovered(False)
        assert strip.accessibleName() == "项目记忆索引轨道"
        assert "src" in strip.accessibleDescription()
        assert "Python" in strip.accessibleDescription()
        assert "建议路线" in strip.accessibleDescription()
        assert "src / Python" in strip._signature()
        assert strip.uses_source_ports()
        assert gate.uses_source_ports()
        assert strip.minimumHeight() >= 46
    finally:
        card.close()


def test_agent_card_exposes_source_rail(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentCard,
        _AgentGlyph,
        _AgentProjectCountRing,
        _AgentSourceRail,
    )

    app = QApplication.instance() or QApplication([])
    project_root = tmp_path / "debrief"
    project_root.mkdir()
    agent = AgentInfo(
        id="claude_code",
        name="Claude Code",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project_root),
                name="debrief",
                last_active="2026-07-06T00:00:00",
            )
        ],
    )

    card = AgentCard(agent)
    card.show()
    app.processEvents()

    try:
        rail = card.findChild(_AgentSourceRail)
        glyph = card.findChild(_AgentGlyph)
        ring = card.findChild(_AgentProjectCountRing)
        assert rail is not None
        assert glyph is not None
        assert ring is not None
        assert card.width() == 246
        assert card.height() == 128
        assert card.accessibleName() == "AI 来源: Claude Code"
        assert glyph.accessibleName() == "claude_code AI 记忆源节点"
        assert glyph.width() == 64
        assert glyph.uses_source_ports()
        assert ring.accessibleName() == "Agent 项目记忆环"
        assert ring.uses_source_ports()
        assert "1 个可复盘项目" in ring.accessibleDescription()
        assert "1 个项目" in card.accessibleDescription()
        assert "最近 2026-07-06" in card.accessibleDescription()
        assert rail.accessibleName() == "AI 来源项目索引轨道"
        assert rail.uses_source_ports()
        assert "可选择" in rail.accessibleDescription()
        glyph.set_hovered(True)
        assert glyph._hovered
        glyph.set_hovered(False)
        assert not glyph._hovered
        card.set_active(True)
        assert "当前来源" in ring.accessibleDescription()
        assert "已选中" in rail.accessibleDescription()
    finally:
        card.close()


def test_agent_discovery_refresh_removes_stale_cards(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentCard, AgentDiscoveryView

    project_root = tmp_path / "debrief"
    project_root.mkdir()
    agents = [
        AgentInfo(
            id="claude_code",
            name="Claude Code",
            icon_path=None,
            projects=[
                AgentProject(
                    path=str(project_root),
                    name="debrief",
                    last_active="2026-07-07T00:00:00",
                )
            ],
        ),
        AgentInfo(id="codex", name="Codex", icon_path=None, projects=[]),
    ]

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents(agents)
    view.set_agents(agents[:1])
    view.show()
    app.processEvents()

    try:
        assert view._cards_row.count() == 1
        cards = view.findChildren(AgentCard)
        assert len(cards) == 1
        assert cards[0].accessibleName() == "AI 来源: Claude Code"
    finally:
        view.close()


def test_agent_discovery_project_archive_header_exposes_count(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView, _ProjectArchiveHeader

    app = QApplication.instance() or QApplication([])
    project_a = tmp_path / "alpha"
    project_b = tmp_path / "beta"
    project_a.mkdir()
    project_b.mkdir()
    agents = [
        AgentInfo(
            id="codex",
            name="Codex",
            icon_path=None,
            projects=[
                AgentProject(path=str(project_a), name="alpha", last_active="2026-07-07T00:00:00"),
                AgentProject(path=str(project_b), name="beta", last_active="2026-07-06T00:00:00"),
            ],
        )
    ]

    view = AgentDiscoveryView()
    view.set_agents(agents)
    view.show()
    app.processEvents()

    try:
        header = view.findChild(_ProjectArchiveHeader)
        assert header is view._section_label
        assert header.isVisible()
        assert header.accessibleName() == "项目记忆归档标题"
        assert "1 个项目" in header.accessibleDescription()
    finally:
        view.close()
