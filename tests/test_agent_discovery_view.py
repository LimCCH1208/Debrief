from __future__ import annotations

from pathlib import Path

from debrief.engine.agent_discovery import AgentInfo, AgentProject


def test_agent_discovery_shows_designed_empty_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentDiscoveryView,
        _EntryCopyBlock,
        _PixelLabel,
    )

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([])
    view.show()
    app.processEvents()
    browse_requests: list[bool] = []
    view.project_browse_requested.connect(lambda: browse_requests.append(True))

    try:
        assert view._empty_state.isVisible()
        assert view._empty_state._memory_trace.isVisible()
        assert view._empty_state._memory_trace.accessibleName() == "项目记忆接入源场"
        assert "可复盘路线" in view._empty_state._title.text()
        assert not hasattr(view._empty_state, "_stage_rail")
        assert not hasattr(view, "_drop_signal")
        assert view._hero_signal is None
        assert view.uses_micro_motion_details()
        assert view.uses_black_field_lumen()
        assert view.uses_quiet_hero_stage()
        assert not view.uses_minimal_entry_header_symbol()
        assert not view.uses_compact_entry_icon_dock()
        assert not view.uses_icon_only_entry_header()
        assert view.uses_compact_entry_copy()
        assert view.uses_restored_entry_label_and_description()
        assert view.uses_single_wordmark_entry()
        assert view.uses_restrained_entry_whitespace()
        assert view.uses_ide_code_backdrop()
        assert view.uses_background_code_context()
        assert view._entry_icon_dock is None
        assert view._entry_copy.accessibleName() == "debrief 入口说明"
        assert view._entry_copy.uses_compact_entry_copy()
        assert view._entry_copy.uses_restored_entry_label_and_description()
        assert view._entry_copy.uses_debrief_pixel_wordmark()
        assert view._entry_copy.uses_large_debrief_wordmark()
        assert view._entry_copy._label.uses_luminous_pixel_title()
        assert view._entry_copy._label.sizeHint().height() >= 56
        assert isinstance(view._entry_copy, _EntryCopyBlock)
        assert not view._empty_state._memory_trace.uses_source_ports()
        assert view._empty_state._memory_trace.uses_minimal_intake_symbols()
        assert view._empty_state._memory_trace.uses_open_signal_nodes()
        assert view._empty_state.uses_unframed_intake_field()
        assert view._empty_state._browse.accessibleName() == "选择项目文件夹"
        assert view._empty_state._browse.focusPolicy() == Qt.FocusPolicy.StrongFocus
        view._empty_state._browse.click()
        assert browse_requests == [True]
        pixel_labels = {label.text() for label in view.findChildren(_PixelLabel)}
        assert "DEBRIEF" in pixel_labels
        assert "DEBRIEF / AGENT MEMORY" not in pixel_labels
        assert "DEBRIEF / PROJECT MEMORY" not in pixel_labels
        assert "SOURCE NODES" not in pixel_labels
        assert not view._diagnosis.isVisible()
        assert not view._project_list.isVisible()
    finally:
        view.close()


def test_agent_discovery_scan_failure_is_not_presented_as_zero_projects(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.show_scan_failure()
    view.show()
    app.processEvents()

    try:
        assert view._empty_state.isVisible()
        assert view._empty_state._title.text() == "项目记忆扫描未完成"
        assert "暂时无法读取" in view._empty_state._body.text()
        assert "没有把读取错误当成 0 个项目" in view._empty_state._detail.text()
        assert "扫描未完成" in view._empty_state.accessibleDescription()
        assert view._empty_state._browse.isEnabled()
    finally:
        view.close()


def test_agent_discovery_resume_course_band_is_explicit_and_actionable(
    monkeypatch, tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    app = QApplication.instance() or QApplication([])
    project = tmp_path / "resume-project"
    project.mkdir()
    view = AgentDiscoveryView()
    resumed: list[tuple[str, str]] = []
    view.resume_requested.connect(
        lambda path, lesson_id: resumed.append((path, lesson_id))
    )
    view.set_resume_course({
        "path": str(project),
        "title": "resume-project",
        "action_label": "继续第 2 关",
        "status_label": "学习中",
        "detail": "第 2/5 关 · 找到状态变化位置",
        "lesson_id": "lesson-two",
    })
    view.show()
    app.processEvents()

    try:
        assert view._resume_course.isVisible()
        assert view._resume_course._title.text() == "继续 resume-project"
        assert view._resume_course._state.text() == "学习中"
        assert view._resume_course._button.text() == "继续第 2 关  →"
        assert view._resume_course._button.accessibleName() == (
            "继续第 2 关: resume-project"
        )
        assert "直接恢复" in view._resume_course._button.accessibleDescription()
        view._resume_course._button.click()
        assert resumed == [(str(project), "lesson-two")]

        view.set_resume_course(None)
        app.processEvents()
        assert not view._resume_course.isVisible()
    finally:
        view.close()


def test_agent_discovery_uses_worker_indexes_without_gui_file_scan(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.engine import project_namer
    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    project_root = tmp_path / "worker-indexed"
    project_root.mkdir()
    agent = AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project_root),
                name="worker-indexed",
                last_active="2026-07-16T00:00:00",
            )
        ],
    )
    supplied = {
        str(project_root): {
            "title": "后台索引",
            "tagline": "扫描线程已经准备",
            "detail": "GUI 只负责渲染",
            "cues": ["src"],
            "tech": ["Python"],
        }
    }
    monkeypatch.setattr(
        project_namer,
        "prepare_local_project_indexes",
        lambda _paths: (_ for _ in ()).throw(AssertionError("GUI must not prepare indexes")),
    )
    monkeypatch.setattr(
        project_namer,
        "build_local_project_index",
        lambda _path: (_ for _ in ()).throw(AssertionError("GUI must not scan project files")),
    )

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([agent], project_indexes=supplied)
    view.show()
    view.open_agent("codex")
    app.processEvents()

    try:
        assert view._project_indexes[str(project_root)]["title"] == "后台索引"
        assert view._diagnosis.isVisible()
    finally:
        view.close()


def test_agent_discovery_applies_on_demand_local_project_details(
    monkeypatch,
    tmp_path,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    project_root = tmp_path / "local-memory"
    project_root.mkdir()
    agent = AgentInfo(
        id="codex",
        name="Codex",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project_root),
                name="local-memory",
                last_active="2026-07-27T00:00:00",
            )
        ],
    )
    generic = {
        str(project_root): {
            "title": "local-memory",
            "tagline": "本地代码项目",
            "detail": "从项目记忆进入课程路线",
            "cues": [],
            "tech": [],
            "source": "local",
        }
    }
    detailed = {
        str(project_root): {
            "title": "代码复盘课程",
            "tagline": "把 Agent 开发轨迹整理成闯关课程",
            "detail": "从真实代码和会话证据生成练习与复习路线",
            "cues": ["Agent 轨迹", "课程路线"],
            "tech": ["Python", "SQLite"],
            "source": "local",
        }
    }
    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([agent], project_indexes=generic)
    view.open_agent("codex")
    app.processEvents()

    try:
        assert view.paths_needing_local_index("codex") == [str(project_root)]

        view.apply_project_indexes(detailed)
        app.processEvents()

        assert view.paths_needing_local_index("codex") == []
        assert view._project_indexes[str(project_root)]["title"] == "代码复盘课程"
    finally:
        view.close()


def test_agent_discovery_waits_for_scan_before_starting_background_motion(
    monkeypatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    monkeypatch.setattr(AgentDiscoveryView, "_application_is_active", lambda _self: True)
    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.show()
    app.processEvents()

    try:
        assert not view._timer.isActive()
        view.set_agents(
            [AgentInfo(id="codex", name="Codex", icon_path=None, projects=[])],
            project_indexes={},
        )
        app.processEvents()
        assert view._timer.isActive()
        view.set_agents([], project_indexes={})
        app.processEvents()
        assert not view._timer.isActive()
    finally:
        view.close()


def test_agent_discovery_ambient_motion_stops_in_background(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    monkeypatch.setattr(AgentDiscoveryView, "_application_is_active", lambda _self: False)
    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents(
        [AgentInfo(id="codex", name="Codex", icon_path=None, projects=[])],
        project_indexes={},
    )
    view.show()
    app.processEvents()

    try:
        assert not view._timer.isActive()
        assert view.ambient_refresh_interval_ms() >= 800
    finally:
        view.close()


def test_agent_discovery_runtime_budget_can_exercise_foreground_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_RUNTIME_BUDGET_ACTIVE", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents(
        [AgentInfo(id="codex", name="Codex", icon_path=None, projects=[])],
        project_indexes={},
    )
    view.show()
    app.processEvents()

    try:
        assert view._timer.isActive()
        assert view._timer.objectName() == "AgentDiscoveryAmbientTimer"
        assert not view._overview_drop_signal._timer.isActive()
        previous_phase = view._overview_drop_signal._phase
        view._advance_background()
        assert view._overview_drop_signal._phase != previous_phase
    finally:
        view.close()


def test_agent_discovery_switches_to_diagnosis_when_project_exists(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(tmp_path / "data"))
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentDiscoveryView,
        _DiagnosisActionGate,
        _DiagnosisLearningField,
        _DiagnosisReadinessDock,
        _SelectedProjectMemoryIndexBand,
    )

    project_root = tmp_path / "demo"
    project_root.mkdir()
    (project_root / "pyproject.toml").write_text(
        "[project]\nname = 'demo'\ndescription = 'local review target'\n",
        encoding="utf-8",
    )

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents(
        [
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
        ],
        project_learning_states={
            str(project_root): {
                "phase": "waiting_model",
                "action_label": "继续第 1 关",
                "status_label": "等待模型",
                "detail": "第 1/5 关 · 答案已保存",
            }
        },
    )
    view.show()
    app.processEvents()
    view.open_agent("codex")
    app.processEvents()
    opened: list[str] = []
    view.project_selected.connect(opened.append)

    try:
        assert view._scene_stack.currentWidget() is view._detail_scene
        assert view._diagnosis.isVisible()
        assert 248 <= view._diagnosis.minimumHeight() <= 260
        assert view._diagnosis.maximumHeight() <= 276
        assert view._diagnosis.uses_quiet_diagnosis_runway()
        assert not view._empty_state.isVisible()
        assert not view._project_list.isVisible()
        memory_band = view.findChild(_SelectedProjectMemoryIndexBand)
        assert memory_band is view._memory_index
        assert memory_band.isVisible()
        assert memory_band.accessibleName() == "项目记忆索引"
        assert str(project_root).split("/pytest-of-")[0] in memory_band._path.text()
        assert memory_band._path.text().endswith("…") or memory_band._path.text().endswith("demo")
        assert memory_band._detail.text()
        dock = view._diagnosis.findChild(_DiagnosisReadinessDock)
        assert dock is not None
        assert dock.accessibleName() == "复盘路线准备舱"
        assert "等待模型" in dock.accessibleDescription()
        assert "答案已保存" in dock.accessibleDescription()
        assert "预计修复" in dock.accessibleDescription()
        gate = dock.findChild(_DiagnosisActionGate)
        assert gate is not None
        assert gate.accessibleName() == "继续第 1 关: demo"
        assert gate.property("debriefProjectPath") == str(project_root.resolve())
        assert gate.text() == "继续第 1 关"
        assert "demo" in gate.accessibleDescription()
        assert gate.minimumWidth() >= 154
        assert gate.minimumHeight() >= 44
        assert dock.minimumWidth() >= 178
        assert not gate.uses_source_ports()
        assert gate.uses_open_command()
        gate.click()
        assert opened == [str(project_root)]
        view.set_project_learning_states({
            str(project_root): {
                "phase": "ready",
                "action_label": "开始第 1 关",
                "status_label": "课程已就绪",
                "detail": "第 1/5 关 · 从项目入口开始",
            }
        })
        app.processEvents()
        refreshed_gate = view._diagnosis.findChild(_DiagnosisActionGate)
        assert refreshed_gate is not None
        assert refreshed_gate.accessibleName() == "开始第 1 关: demo"
        assert "课程已就绪" in view._diagnosis.accessibleDescription()
        view.set_project_learning_states({
            str(project_root): {
                "phase": "source_changed",
                "action_label": "更新课程",
                "status_label": "代码已更新",
                "detail": "1 个课程证据文件已变化 · 学习进度会保留",
            }
        })
        app.processEvents()
        updated_gate = view._diagnosis.findChild(_DiagnosisActionGate)
        assert updated_gate is not None
        assert updated_gate.accessibleName() == "更新课程: demo"
        assert updated_gate.text() == "更新课程"
        assert "代码已更新" in view._diagnosis.accessibleDescription()
        assert "学习进度会保留" in updated_gate.accessibleDescription()
        assert not dock._rail.uses_source_ports()
        assert dock._rail.uses_codex_style_header_symbols()
        assert dock._rail.uses_open_readiness_signal()
        field = view._diagnosis.findChild(_DiagnosisLearningField)
        assert field is not None
        assert field.accessibleName() == "复盘学习源场核心"
        assert not field.uses_source_ports()
        assert field.uses_minimal_diagnosis_symbols()
        assert field.uses_codex_style_diagnosis_symbols()
        assert field.uses_open_diagnosis_route()
        assert "建议路线" in field.accessibleDescription()
    finally:
        view.close()


def test_agent_discovery_source_fields_do_not_use_orbit_or_glow_language() -> None:
    source = Path("src/debrief/ui/agent_discovery_view.py").read_text(encoding="utf-8")

    assert "_DiagnosisLearningField" in source
    assert "REVIEW FIELD" not in source
    assert "_paint_diagnosis_route" in source
    assert "uses_open_diagnosis_route" in source
    assert "_paint_internal_signal" not in source
    assert "REVIEW CORE" not in source
    assert "VECTOR " not in source
    assert "LOCAL CODE" not in source
    assert "AI TRACE" not in source
    assert "REVIEW ROUTE" not in source
    assert "PROJECT TRACE" not in source
    assert "MEMORY TRACE" not in source
    assert "INTAKE RECEIPT" not in source
    assert "PROJECT MEMORY INTAKE" not in source
    assert "PROJECT ARCHIVE" not in source
    assert "MEMORY ROUTES" not in source
    assert "CUES /" not in source
    assert "TECH" not in source
    assert "SRC-" not in source
    assert "PROFILE" not in source
    assert "AgentSourceCell" in source
    assert "_AgentBrandAvatar" in source
    assert "_EntryCopyBlock" in source
    assert "uses_agent_brand_avatar" in source
    assert "uses_recognizable_agent_avatar" in source
    assert "uses_claude_pixel_robot_avatar" in source
    assert "uses_claude_official_pixel_robot_avatar" in source
    assert "uses_claude_pixel_robot_details" in source
    assert "uses_codex_terminal_bubble_avatar" in source
    assert "uses_agent_brand_avatars" in source
    assert "uses_single_wordmark_entry" in source
    assert "uses_restrained_entry_whitespace" in source
    assert "uses_compact_entry_copy" in source
    assert "uses_restored_entry_label_and_description" in source
    assert "uses_compact_brand_icon_source_rows" in source
    assert "uses_no_left_source_portrait_block" in source
    assert "uses_command_scale_source_rows" in source
    assert "_draw_debrief_aperture_core" in source
    assert "_paint_restrained_code_texture" in source
    assert "_paint_source_command_plane" not in source
    assert "async " in source
    assert "build_debrief_route" in source
    assert "queue.push" in source
    assert "uses_ide_code_backdrop" in source
    assert "uses_background_code_context" in source
    assert "_paint_source_lattice" in source
    assert "_paint_source_scan_spine" in source
    assert "uses_source_portrait" in source
    assert "uses_reference_scale_source_portrait" in source
    assert "_draw_family_signature" in source
    assert "uses_protocol_signature" in source
    assert "_draw_protocol_signature" in source
    assert "_paint_high_contrast_identity_plane" in source
    assert "_paint_protocol_rangefinder" in source
    assert "_paint_protocol_micro_tessellation" in source
    assert "_paint_edge_lit_signature_lens" in source
    assert "_paint_backlit_agent_aperture" in source
    assert "_paint_aperture_stage_lumen" in source
    assert "_paint_single_source_focus_beam" in source
    assert "_paint_protocol_genome_weave" in source
    assert "_paint_source_recognition_plane" in source
    assert "uses_backlit_agent_aperture" in source
    assert "uses_aperture_stage_lumen" in source
    assert "uses_single_source_focus_beam" in source
    assert "uses_black_field_lumen" in source
    assert "uses_protocol_genome_weave" in source
    assert "uses_source_recognition_plane" in source
    assert "uses_agentic_black_field" in source
    assert "self._hero_signal = None" in source
    assert "uses_quiet_hero_stage" in source
    assert "uses_minimal_hero_source_field" in source
    assert "uses_minimal_hero_node_symbols" in source
    assert "self._entry_icon_dock = None" in source
    assert "uses_codex_style_header_symbol" in source
    assert "uses_codex_style_header_symbols" in source
    assert "uses_minimal_diagnosis_symbols" in source
    assert "uses_codex_style_diagnosis_symbols" in source
    assert "uses_minimal_route_symbols" in source
    assert "uses_minimal_intake_symbols" in source
    assert "uses_open_signal_nodes" in source
    assert "uses_unframed_intake_field" in source
    assert "uses_minimal_archive_symbols" in source
    assert '"CODE", 0.30' not in source
    assert '"IDE", 0.66' not in source
    assert '"LOCAL", 0.50' not in source
    assert "把 AI 开发记忆接成" in source
    assert "接入任意 AI agent、IDE 轨迹或本地项目" not in source
    assert "top.addWidget(self._glyph)" not in source
    assert "self._glyph = _AgentGlyph(agent.id)" not in source
    assert "_SOURCE_GLYPH_WIDTH + 76.0" not in source
    assert "mission control" not in source
    assert "uses_reference_scale_command_slabs" in source
    assert "uses_readable_graphite_source_slabs" in source
    assert "uses_premium_protocol_portrait" in source
    assert "uses_premium_source_command_rows" in source
    assert "_paint_agentic_black_field" in source
    assert "_paint_signal_specks" in source
    assert "_paint_wire_volume" not in source
    assert "paint_micro_scene_accents" in source
    assert "paint_black_field_lumen" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_ambient_specks" not in source
    assert "paint_wire_prism" not in source
    assert "_agent_memory_queue" in source
    assert "uses_micro_motion_details" in source
    assert "uses_live_memory_queue" in source
    assert "uses_three_row_memory_queue" in source
    assert "_paint_source_handoff_plane" in source
    assert "uses_source_handoff_plane" in source
    assert "uses_shared_dynamic_accents" in source
    assert "grazing" in source
    assert "uses_source_ports" in source
    assert "uses_source_lattice" in source
    assert "uses_protocol_rangefinder" in source
    assert "uses_high_contrast_identity_plane" in source
    assert "uses_signature_gene_lanes" in source
    assert "uses_quiet_source_glyph_system" in source
    assert "uses_cursor_scale_micro_symbols" in source
    assert "uses_quiet_source_row_system" in source
    assert "uses_protocol_micro_tessellation" in source
    assert "uses_edge_lit_signature_lens" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "drawEllipse" not in source
    assert "drawPolygon" not in source
    assert "QPolygonF" not in source
    assert "drawRoundedRect" not in source
    assert "QRadialGradient" not in source
    assert "border-radius" not in source
    assert "border-left" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "prism" not in source.lower()
    assert "_paint_product_surface" not in source
    assert "AgentCard" not in source
    assert "_cards" not in source
    assert "_cards_row" not in source
    assert "_on_card_clicked" not in source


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
        assert view._hero_signal is None
    finally:
        view.close()


def test_project_memory_route_exposes_memory_index_strip(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        ProjectCard,
        ProjectMemoryRoute,
        _ProjectEvidenceGlyph,
        _ProjectMemoryIndexStrip,
        _ProjectMemoryRouteStrip,
        _ProjectReplayGate,
        _ProjectRouteGate,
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

    route = ProjectMemoryRoute(project, index, compact_row=True)
    route.show()
    app.processEvents()

    try:
        assert ProjectCard is ProjectMemoryRoute
        assert _ProjectMemoryIndexStrip is _ProjectMemoryRouteStrip
        assert _ProjectReplayGate is _ProjectRouteGate
        strip = route.findChild(_ProjectMemoryRouteStrip)
        glyph = route.findChild(_ProjectEvidenceGlyph)
        gate = route.findChild(_ProjectRouteGate)
        assert strip is not None
        assert glyph is not None
        assert gate is not None
        assert route.objectName() == "ProjectMemoryRoute"
        assert 140 <= route.minimumHeight() <= 148
        assert route.accessibleName() == "项目记忆路线: screen-copilot"
        assert route.uses_source_ports()
        assert route.uses_quiet_project_route_runway()
        assert gate.accessibleName() == "生成课程: screen-copilot"
        assert gate.property("debriefProjectPath") == str(project_root.resolve())
        assert "生成项目课程" in gate.accessibleDescription()
        assert "AI 桌面屏幕助手" in route.accessibleDescription()
        assert "Python" in route.accessibleDescription()
        assert glyph.accessibleName() == "项目代码证据节点"
        assert "3 个记忆线索" in glyph.accessibleDescription()
        glyph.set_hovered(True)
        assert glyph._hovered
        glyph.set_hovered(False)
        assert strip.accessibleName() == "项目记忆路线索引"
        assert "src" in strip.accessibleDescription()
        assert "Python" in strip.accessibleDescription()
        assert "建议路线" in strip.accessibleDescription()
        assert "src / Python" in strip._signature()
        assert strip.uses_source_ports()
        assert strip.uses_minimal_route_symbols()
        assert gate.uses_source_ports()
        assert 40 <= strip.minimumHeight() <= 44
    finally:
        route.close()


def test_agent_source_cell_exposes_source_rail(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QAccessible
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentSourceCell,
        _AgentBrandAvatar,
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

    cell = AgentSourceCell(agent)
    cell.show()
    app.processEvents()

    try:
        rail = cell.findChild(_AgentSourceRail)
        glyph = cell.findChild(_AgentGlyph)
        avatar = cell.findChild(_AgentBrandAvatar)
        ring = cell.findChild(_AgentProjectCountRing)
        assert rail is not None
        assert glyph is None
        assert avatar is not None
        assert ring is not None
        assert cell.sizeHint().width() == 1180
        assert cell.minimumWidth() < cell.sizeHint().width()
        assert cell.height() == 180
        assert cell.uses_expanded_source_tile()
        assert cell.uses_single_column_source_runway()
        assert cell.uses_compact_brand_icon_source_rows()
        assert cell.uses_no_left_source_portrait_block()
        assert cell.uses_command_scale_source_rows()
        assert cell.uses_three_row_memory_queue()
        assert cell.uses_live_memory_queue()
        assert cell.uses_contextual_detail_reveal()
        assert cell.uses_quiet_source_row_system()
        assert cell.uses_source_handoff_plane()
        assert cell.uses_shared_dynamic_accents()
        assert cell.uses_reference_scale_command_slabs()
        assert cell.uses_readable_graphite_source_slabs()
        assert cell.uses_premium_source_command_rows()
        assert cell.uses_cursor_scale_micro_symbols()
        assert cell.uses_cursor_graphite_source_rows()
        assert cell.uses_reduced_source_row_noise()
        assert cell.uses_agent_brand_avatars()
        assert cell.uses_black_field_lumen()
        assert cell.uses_single_source_focus_beam()
        assert cell.uses_twinkling_star_specks()
        assert cell.uses_rotating_wire_geometry()
        assert cell.accessibleName() == "AI 来源: Claude Code"
        interface = QAccessible.queryAccessibleInterface(cell)
        assert interface is not None
        assert interface.role() == QAccessible.Role.Button
        assert "来源交接平面" in cell.accessibleDescription()
        assert "记忆队列 debrief" in cell.accessibleDescription()
        assert cell.memory_queue_snapshot()[0] == {
            "state": "READY",
            "name": "debrief",
            "date": "2026-07-06",
        }
        assert avatar.accessibleName() == "Claude Code Agent 头像标记"
        assert avatar.width() == 34
        assert avatar.height() == 34
        assert avatar.uses_agent_brand_avatar()
        assert avatar.uses_recognizable_agent_avatar()
        assert avatar.uses_claude_pixel_robot_avatar()
        assert not avatar.uses_codex_terminal_bubble_avatar()
        assert avatar.uses_cursor_scale_micro_symbols()
        assert ring.accessibleName() == "Agent 项目记忆环"
        assert ring.uses_source_ports()
        assert "1 个可复盘项目" in ring.accessibleDescription()
        assert "1 个项目" in cell.accessibleDescription()
        assert "最近 2026-07-06" in cell.accessibleDescription()
        assert rail.accessibleName() == "AI 来源项目索引线"
        assert rail.uses_source_ports()
        assert 24 <= rail.minimumHeight() <= 27
        assert "可选择" in rail.accessibleDescription()
        cell.set_animation_phase(1.2)
        assert round(cell._phase, 1) == 1.2
        cell.set_active(True)
        assert avatar._active
        assert "当前来源" in ring.accessibleDescription()
        assert "已选中" in rail.accessibleDescription()
    finally:
        cell.close()


def test_agent_source_cell_uses_extensible_agent_profiles(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentSourceCell,
        _AgentBrandAvatar,
        _AgentGlyph,
        _PixelLabel,
        _agent_accent,
        _agent_blurb,
        _agent_code,
        _agent_family,
        _agent_family_label,
        _agent_has_named_protocol_signature,
    )

    app = QApplication.instance() or QApplication([])
    project_root = tmp_path / "qoder-lab"
    project_root.mkdir()
    agent = AgentInfo(
        id="qoder",
        name="Qoder",
        icon_path=None,
        projects=[
            AgentProject(
                path=str(project_root),
                name="qoder-lab",
                last_active="2026-07-08T00:00:00",
            )
        ],
    )

    cell = AgentSourceCell(agent)
    cell.show()
    app.processEvents()

    try:
        assert _agent_code("qoder") == "QD"
        assert _agent_code("trae-ai") == "TR"
        assert _agent_code("google-antigravity") == "AN"
        assert _agent_code("super-agent-os") == "SA"
        assert _agent_family("qoder") == "ide"
        assert _agent_family("google-antigravity") == "ide"
        assert _agent_family("zed-ai") == "ide"
        assert _agent_family("augment-code") == "ide"
        assert _agent_family("void-ai") == "ide"
        assert _agent_family("pear-ai") == "ide"
        assert _agent_family("open-code") == "terminal"
        assert _agent_family("gemini-cli") == "terminal"
        assert _agent_family("amazon-q-cli") == "terminal"
        assert _agent_family("sourcegraph-amp") == "terminal"
        assert _agent_family("devin-ai") == "agent"
        assert _agent_family("jetbrains-junie") == "agent"
        assert _agent_family("jules-ai") == "agent"
        assert _agent_family("replit") == "agent"
        assert _agent_family("bolt-new") == "web"
        assert _agent_family_label("bolt-new") == "WEB"
        assert _agent_family("super-agent-os") == "agent"
        assert _agent_family_label("claude_code") == "MEMORY"
        assert _agent_family_label("codex") == "WORKSPC"
        assert _agent_family("open-claw") == "open"
        assert _agent_accent("open-claw") == "#B9C8BF"
        assert _agent_has_named_protocol_signature("qoder")
        assert _agent_has_named_protocol_signature("z-code")
        assert _agent_has_named_protocol_signature("open-claw")
        assert _agent_has_named_protocol_signature("trae-ai")
        assert _agent_has_named_protocol_signature("google-antigravity")
        assert _agent_has_named_protocol_signature("windsurf")
        assert _agent_has_named_protocol_signature("zed-ai")
        assert _agent_has_named_protocol_signature("augment-code")
        assert _agent_has_named_protocol_signature("open-code")
        assert _agent_has_named_protocol_signature("gemini-cli")
        assert _agent_has_named_protocol_signature("amazon-q-cli")
        assert _agent_has_named_protocol_signature("sourcegraph-amp")
        assert _agent_has_named_protocol_signature("cline")
        assert _agent_has_named_protocol_signature("roo-code")
        assert _agent_has_named_protocol_signature("jetbrains-junie")
        assert _agent_has_named_protocol_signature("github-copilot")
        assert _agent_has_named_protocol_signature("cody")
        assert _agent_has_named_protocol_signature("open-devin")
        assert _agent_has_named_protocol_signature("bolt-new")
        assert _agent_has_named_protocol_signature("lovable-ai")
        assert _agent_has_named_protocol_signature("vercel-v0")
        assert _agent_has_named_protocol_signature("continue")
        assert not _agent_has_named_protocol_signature("super-agent-os")
        assert _agent_blurb(agent) == "代理编码记忆"
        assert cell.accessibleName() == "AI 来源: Qoder"
        assert "代理编码记忆" in cell.accessibleDescription()
        assert "记忆队列 qoder-lab" in cell.accessibleDescription()
        assert "最近 2026-07-08" in cell.accessibleDescription()
        assert cell.memory_queue_snapshot()[0]["name"] == "qoder-lab"
        avatar = cell.findChild(_AgentBrandAvatar)
        assert avatar is not None
        assert cell.findChild(_AgentGlyph) is None
        pixel_names = [label for label in cell.findChildren(_PixelLabel) if label.text() == "QODER"]
        assert pixel_names
        assert pixel_names[0].uses_ide_lit_pixel_title()
        glyph = _AgentGlyph("qoder")
        assert glyph.uses_named_agent_protocol_signature()
        glyph.close()
    finally:
        cell.close()


def test_agent_brand_avatars_use_resolved_icons_or_pixel_titles(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PIL import Image
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _AgentBrandAvatar

    app = QApplication.instance() or QApplication([])
    icon_path = tmp_path / "codex.png"
    Image.new("RGBA", (64, 64), (80, 140, 240, 255)).save(icon_path)
    fallback_path = tmp_path / "hermes-fallback.png"
    Image.new("RGBA", (64, 64), (20, 24, 28, 255)).save(fallback_path)
    claude = _AgentBrandAvatar("claude_code", "Claude Code")
    codex = _AgentBrandAvatar("codex", "Codex", icon_path)
    hermes = _AgentBrandAvatar("hermes", "Hermes", fallback_path)
    qoder = _AgentBrandAvatar("qoder", "Qoder")
    zcode = _AgentBrandAvatar("zcode", "ZCode")
    trae = _AgentBrandAvatar("trae", "Trae")
    antigravity = _AgentBrandAvatar("google-antigravity", "Antigravity")

    try:
        for avatar in (claude, codex, hermes, qoder, zcode, trae, antigravity):
            avatar.show()
            app.processEvents()
            assert avatar.uses_agent_brand_avatar()
            assert avatar.uses_recognizable_agent_avatar()
            assert avatar.uses_cursor_scale_micro_symbols()
            assert avatar.width() == 34
            assert avatar.height() == 34
        assert not claude.uses_direct_official_icon_asset()
        assert claude.uses_pixel_name_fallback_avatar()
        assert codex.uses_direct_official_icon_asset()
        assert not codex.uses_pixel_name_fallback_avatar()
        assert not hermes.uses_direct_official_icon_asset()
        assert hermes.uses_pixel_name_fallback_avatar()
        assert not qoder.uses_family_agent_avatar()
        assert qoder.uses_pixel_name_fallback_avatar()
        assert zcode.uses_pixel_name_fallback_avatar()
        assert trae.uses_pixel_name_fallback_avatar()
        assert antigravity.uses_pixel_name_fallback_avatar()
        codex.set_active(True)
        codex.set_hovered(True)
        assert codex._active
        assert codex._hovered
    finally:
        for avatar in (claude, codex, hermes, qoder, zcode, trae, antigravity):
            avatar.close()


def test_agent_glyphs_have_named_protocol_signatures_for_new_sources(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _AgentGlyph

    app = QApplication.instance() or QApplication([])
    glyphs = [_AgentGlyph(agent_id) for agent_id in (
        "qoder",
        "zcode",
        "openclaw",
        "trae",
        "antigravity",
        "windsurf",
        "zed",
        "augment",
        "void",
        "pearai",
        "kiro",
        "aider",
        "opencode",
        "gemini_cli",
        "amazon_q",
        "amp",
        "codebuff",
        "crush",
        "cline",
        "roo_code",
        "devin",
        "junie",
        "jules",
        "replit_agent",
        "github_copilot",
        "sourcegraph_cody",
        "openhands",
        "factory_droid",
        "tabby",
        "supermaven",
        "blackbox",
        "bolt",
        "lovable",
        "v0",
        "tabnine",
        "continue",
    )]
    fallback = _AgentGlyph("super-agent-os")

    try:
        for glyph in glyphs:
            glyph.show()
            glyph.set_animation_phase(0.37)
            app.processEvents()
            assert glyph.uses_named_agent_protocol_signature()
            assert glyph.uses_protocol_signature()
            assert glyph.uses_high_contrast_identity_plane()
            assert glyph.uses_signature_gene_lanes()
            assert glyph.uses_source_portrait()
            assert glyph.uses_edge_lit_protocol_portrait()
            assert glyph.uses_dimensional_aperture_field()
            assert glyph.uses_protocol_rangefinder()
            assert glyph.uses_protocol_micro_tessellation()
            assert glyph.uses_edge_lit_signature_lens()
            assert glyph.uses_backlit_agent_aperture()
            assert glyph.uses_aperture_stage_lumen()
            assert glyph.uses_single_source_focus_beam()
            assert glyph.uses_black_field_lumen()
            assert glyph.uses_protocol_genome_weave()
            assert glyph.uses_source_recognition_plane()
            assert glyph.uses_twinkling_star_specks()
            assert glyph.uses_rotating_wire_geometry()
            assert glyph.uses_restrained_source_signature()
            assert glyph.uses_cursor_scale_micro_symbols()
        assert not fallback.uses_named_agent_protocol_signature()
    finally:
        for glyph in glyphs:
            glyph.close()
        fallback.close()


def test_agent_discovery_refresh_removes_stale_source_cells(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView, AgentSourceCell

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
    view.resize(960, 700)
    view.set_agents(agents)
    view.set_agents(agents[:1])
    view.show()
    app.processEvents()

    try:
        assert view._source_cells_grid.count() == 1
        assert view._source_columns == 1
        assert view.uses_agentic_black_field()
        assert view.uses_graphite_agent_canvas()
        assert view.uses_single_column_source_runway()
        assert view.uses_reference_scale_command_slabs()
        assert view.uses_calm_premium_motion()
        assert view._source_scroller.accessibleName() == "AI 来源记忆跑道"
        assert "可上下滚动浏览" in view._source_scroller.accessibleDescription()
        assert "source command row" in view._source_scroller.accessibleDescription()
        assert 390 <= view._source_scroller.minimumHeight() <= 468
        cells = view.findChildren(AgentSourceCell)
        assert len(cells) == 1
        assert view.width() == 960
        assert cells[0].width() <= view._source_scroller.viewport().width()
        assert view._source_scroller.verticalScrollBar().value() == 0
        assert cells[0].accessibleName() == "AI 来源: Claude Code"
    finally:
        view.close()


def test_agent_discovery_project_archive_header_exposes_count(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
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
    selected: list[str] = []
    view.project_selected.connect(selected.append)
    view.set_agents(agents)
    view.show()
    app.processEvents()
    view.open_agent("codex")
    app.processEvents()

    try:
        header = view.findChild(_ProjectArchiveHeader)
        assert header is view._section_label
        assert header.isVisible()
        assert header.accessibleName() == "项目记忆归档标题"
        assert "1 个项目" in header.accessibleDescription()
        assert header.uses_minimal_archive_symbols()
        assert view._project_list.height() >= 162
        assert view._project_list.accessibleName() == "其他项目记忆"
        assert "Codex 的其他 1 个可复盘项目" in view._project_list.accessibleDescription()
        assert view._project_list.count() == 1
        route = view._project_list.route(0)
        assert route._route_gate.text() == "生成课程"
        assert route._route_gate.accessibleName() == "生成课程: beta"
        assert route._route_gate.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert "项目记忆路线" in route.accessibleName()
        assert "按 Enter" in view._project_list.accessibleDescription()
        route.setFocus()
        QTest.keyClick(route, Qt.Key.Key_Return)
        app.processEvents()
        assert selected == [str(project_b)]
        selected.clear()
        QTest.mouseClick(route._route_gate, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert selected == [str(project_b)]
        selected.clear()
        QTest.mouseClick(route, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert selected == [str(project_b)]
        selected.clear()
        project_b.rmdir()
        QTest.mouseClick(route._route_gate, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert selected == [str(project_b)]
    finally:
        view.close()


def test_agent_source_cards_open_distinct_memory_pages_and_return(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import AgentDiscoveryView

    claude_project = tmp_path / "claude-project"
    claude_project.mkdir()
    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.resize(1200, 820)
    view.set_agents([
        AgentInfo(
            id="claude_code",
            name="Claude Code",
            icon_path=None,
            projects=[
                AgentProject(
                    path=str(claude_project),
                    name="claude-project",
                    last_active="2026-07-10T00:00:00",
                )
            ],
        ),
        AgentInfo(
            id="hermes",
            name="Hermes",
            icon_path=None,
            projects=[],
            has_local_records=True,
        ),
        AgentInfo(id="gemini_cli", name="Gemini CLI", icon_path=None, projects=[]),
    ])
    opened: list[tuple[str, str]] = []
    view.agent_opened.connect(lambda agent_id, name: opened.append((agent_id, name)))
    view.show()
    app.processEvents()

    try:
        assert view._scene_stack.currentWidget() is view._overview_scene

        view._source_cells["claude_code"].setFocus()
        QTest.keyClick(view._source_cells["claude_code"], Qt.Key.Key_Return)
        app.processEvents()
        assert view._scene_stack.currentWidget() is view._detail_scene
        assert view._detail_title.text() == "CLAUDE CODE"
        assert view._diagnosis.isVisible()
        assert view._detail_back.accessibleDescription() == "返回 Agent 记忆来源列表"
        assert view._detail_back.text() == "←  返回"
        assert view._detail_back.width() >= 72
        assert "border: none" in view._detail_back.styleSheet()
        assert "border-bottom-color" in view._detail_back.styleSheet()
        assert opened[-1] == ("claude_code", "Claude Code")

        QTest.mouseClick(view._detail_back, Qt.MouseButton.LeftButton)
        app.processEvents()
        assert view._scene_stack.currentWidget() is view._overview_scene

        QTest.mouseClick(view._source_cells["hermes"], Qt.MouseButton.LeftButton)
        app.processEvents()
        assert view._scene_stack.currentWidget() is view._detail_scene
        assert view._detail_title.text() == "HERMES"
        assert view._empty_state.isVisible()
        assert not view._diagnosis.isVisible()
        assert "已发现本机 Hermes 的会话或工作区记录" in view._empty_state._body.text()
        assert "项目可能已移动" in view._empty_state._body.text()
        assert view._empty_state._detail.text() == "本机发现开发记录 · 0 个可关联项目 · 可重新选择文件夹"
        assert opened[-1] == ("hermes", "Hermes")

        QTest.mouseClick(view._detail_back, Qt.MouseButton.LeftButton)
        app.processEvents()
        QTest.mouseClick(view._source_cells["gemini_cli"], Qt.MouseButton.LeftButton)
        app.processEvents()
        assert view._detail_title.text() == "GEMINI CLI"
        assert "没有发现可导入的本地开发记录" in view._empty_state._body.text()
        assert "你可能尚未用 Gemini CLI 做过项目" in view._empty_state._body.text()
        assert view._empty_state._detail.text() == "本机未发现开发记录 · 0 个项目 · 可直接选择文件夹"
        assert opened[-1] == ("gemini_cli", "Gemini CLI")
    finally:
        view.close()
