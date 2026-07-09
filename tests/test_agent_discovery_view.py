from __future__ import annotations

from pathlib import Path

from debrief.engine.agent_discovery import AgentInfo, AgentProject


def test_agent_discovery_shows_designed_empty_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import (
        AgentDiscoveryView,
        _EmptyMemoryStageRail,
        _EntrySourceDock,
        _PixelLabel,
        _SourceHeaderSymbol,
    )

    app = QApplication.instance() or QApplication([])
    view = AgentDiscoveryView()
    view.set_agents([])
    view.show()
    app.processEvents()

    try:
        assert view._empty_state.isVisible()
        assert view._empty_state._memory_trace.isVisible()
        assert view._empty_state._memory_trace.accessibleName() == "项目记忆接入源场"
        assert "可复盘路线" in view._empty_state._title.text()
        receipt = view._empty_state.findChild(_EmptyMemoryStageRail)
        assert receipt is not None
        assert receipt.accessibleName() == "项目记忆接入凭证"
        assert receipt.uses_source_ports()
        assert receipt.uses_minimal_intake_symbols()
        assert "agent 记忆" in receipt.accessibleDescription()
        assert view._drop_signal.accessibleName() == "项目拖入接入源场"
        assert view._hero_signal.accessibleName() == "AI 项目记忆源图谱"
        assert view._hero_signal.uses_source_ports()
        assert view._hero_signal.uses_grazing_light_field()
        assert view._hero_signal.uses_micro_motion_details()
        assert view._hero_signal.uses_quiet_hero_signal_field()
        assert view._hero_signal.uses_minimal_hero_node_symbols()
        assert view.uses_micro_motion_details()
        assert view.uses_black_field_lumen()
        assert view.uses_quiet_hero_stage()
        assert view.uses_minimal_entry_header_symbol()
        assert view.uses_compact_entry_icon_dock()
        assert view.uses_icon_only_entry_header()
        assert view._entry_icon_dock.accessibleName() == "debrief 入口小图标组"
        assert view._entry_icon_dock.uses_compact_entry_icon_dock()
        assert view._entry_icon_dock.uses_icon_only_entry_header()
        assert isinstance(view._entry_icon_dock, _EntrySourceDock)
        assert view._empty_state._memory_trace.uses_source_ports()
        assert view._empty_state._memory_trace.uses_minimal_intake_symbols()
        assert "本地项目记忆汇入" in view._hero_signal.accessibleDescription()
        entry_mark = view.findChild(_SourceHeaderSymbol)
        assert entry_mark is not None
        assert entry_mark.accessibleName() == "debrief 入口源符号"
        assert entry_mark.uses_codex_style_header_symbol()
        assert entry_mark.uses_minimal_source_mark()
        pixel_labels = {label.text() for label in view.findChildren(_PixelLabel)}
        assert "DEBRIEF / PROJECT MEMORY" not in pixel_labels
        assert "SOURCE NODES" not in pixel_labels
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
        _DiagnosisLearningField,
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
        assert 248 <= view._diagnosis.minimumHeight() <= 260
        assert view._diagnosis.maximumHeight() <= 276
        assert view._diagnosis.uses_quiet_diagnosis_runway()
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
        assert dock._rail.uses_codex_style_header_symbols()
        field = view._diagnosis.findChild(_DiagnosisLearningField)
        assert field is not None
        assert field.accessibleName() == "复盘学习源场核心"
        assert field.uses_source_ports()
        assert field.uses_minimal_diagnosis_symbols()
        assert field.uses_codex_style_diagnosis_symbols()
        assert "建议路线" in field.accessibleDescription()
    finally:
        view.close()


def test_agent_discovery_source_fields_do_not_use_orbit_or_glow_language() -> None:
    source = Path("src/debrief/ui/agent_discovery_view.py").read_text(encoding="utf-8")

    assert "_DiagnosisLearningField" in source
    assert "REVIEW FIELD" not in source
    assert "_paint_source_matrix" in source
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
    assert "_EntrySourceDock" in source
    assert "uses_agent_brand_avatar" in source
    assert "uses_recognizable_agent_avatar" in source
    assert "uses_claude_pixel_robot_avatar" in source
    assert "uses_claude_official_pixel_robot_avatar" in source
    assert "uses_codex_terminal_bubble_avatar" in source
    assert "uses_agent_brand_avatars" in source
    assert "uses_compact_entry_icon_dock" in source
    assert "uses_icon_only_entry_header" in source
    assert "_draw_debrief_aperture_core" in source
    assert "_paint_source_command_plane" in source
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
    assert "uses_quiet_hero_signal_field" in source
    assert "uses_quiet_hero_stage" in source
    assert "uses_minimal_hero_source_field" in source
    assert "uses_minimal_hero_node_symbols" in source
    assert "uses_minimal_entry_header_symbol" in source
    assert "uses_codex_style_header_symbol" in source
    assert "uses_codex_style_header_symbols" in source
    assert "uses_minimal_diagnosis_symbols" in source
    assert "uses_codex_style_diagnosis_symbols" in source
    assert "uses_minimal_route_symbols" in source
    assert "uses_minimal_intake_symbols" in source
    assert "uses_minimal_archive_symbols" in source
    assert '"CODE", 0.30' not in source
    assert '"IDE", 0.66' not in source
    assert '"LOCAL", 0.50' not in source
    assert "把 AI 开发记忆接成" not in source
    assert "接入任意 AI agent、IDE 轨迹或本地项目" not in source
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
        assert not view._hero_signal._timer.isActive()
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
        assert 128 <= route.minimumHeight() <= 142
        assert route.accessibleName() == "项目记忆路线: screen-copilot"
        assert route.uses_source_ports()
        assert route.uses_quiet_project_route_runway()
        assert gate.accessibleName() == "项目复盘路线启动门"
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
        assert glyph is not None
        assert avatar is not None
        assert ring is not None
        assert cell.width() == 1180
        assert cell.height() == 236
        assert cell.uses_expanded_source_tile()
        assert cell.uses_single_column_source_runway()
        assert cell.uses_reference_scale_source_portrait()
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
        assert "来源交接平面" in cell.accessibleDescription()
        assert "记忆队列 debrief" in cell.accessibleDescription()
        assert cell.memory_queue_snapshot()[0] == {
            "state": "READY",
            "name": "debrief",
            "date": "2026-07-06",
        }
        assert glyph.accessibleName() == "claude_code AI 记忆源节点"
        assert "点阵源栅格" in glyph.accessibleDescription()
        assert "掠光黑场" in glyph.accessibleDescription()
        assert "背光孔径" in glyph.accessibleDescription()
        assert "微型协议切片" in glyph.accessibleDescription()
        assert "校准线" in glyph.accessibleDescription()
        assert glyph.width() == 246
        assert glyph.uses_source_ports()
        assert glyph.uses_source_lattice()
        assert glyph.uses_grazing_light_field()
        assert glyph.uses_source_portrait()
        assert glyph.uses_reference_scale_source_portrait()
        assert glyph.uses_wire_volume_marker()
        assert glyph.uses_protocol_signature()
        assert glyph.uses_high_contrast_identity_plane()
        assert glyph.uses_signature_gene_lanes()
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
        assert glyph.uses_quiet_source_glyph_system()
        assert glyph.uses_premium_protocol_portrait()
        assert glyph.uses_cursor_scale_micro_symbols()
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
        assert "可选择" in rail.accessibleDescription()
        glyph.set_hovered(True)
        assert glyph._hovered
        glyph.set_hovered(False)
        assert not glyph._hovered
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
        _AgentGlyph,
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
        assert _agent_code("super-agent-os") == "SA"
        assert _agent_family("qoder") == "ide"
        assert _agent_family("zed-ai") == "ide"
        assert _agent_family("augment-code") == "ide"
        assert _agent_family("void-ai") == "ide"
        assert _agent_family("pear-ai") == "ide"
        assert _agent_family("open-code") == "terminal"
        assert _agent_family("gemini-cli") == "terminal"
        assert _agent_family("devin-ai") == "agent"
        assert _agent_family("jules-ai") == "agent"
        assert _agent_family("replit") == "agent"
        assert _agent_family("super-agent-os") == "agent"
        assert _agent_family_label("claude_code") == "MEMORY"
        assert _agent_family_label("codex") == "WORKSPC"
        assert _agent_family("open-claw") == "open"
        assert _agent_accent("open-claw") == "#B9C8BF"
        assert _agent_has_named_protocol_signature("qoder")
        assert _agent_has_named_protocol_signature("z-code")
        assert _agent_has_named_protocol_signature("open-claw")
        assert _agent_has_named_protocol_signature("trae-ai")
        assert _agent_has_named_protocol_signature("windsurf")
        assert _agent_has_named_protocol_signature("zed-ai")
        assert _agent_has_named_protocol_signature("augment-code")
        assert _agent_has_named_protocol_signature("open-code")
        assert _agent_has_named_protocol_signature("gemini-cli")
        assert _agent_has_named_protocol_signature("cline")
        assert _agent_has_named_protocol_signature("roo-code")
        assert _agent_has_named_protocol_signature("github-copilot")
        assert _agent_has_named_protocol_signature("continue")
        assert not _agent_has_named_protocol_signature("super-agent-os")
        assert _agent_blurb(agent) == "代理编码记忆"
        assert cell.accessibleName() == "AI 来源: Qoder"
        assert "代理编码记忆" in cell.accessibleDescription()
        assert "记忆队列 qoder-lab" in cell.accessibleDescription()
        assert "最近 2026-07-08" in cell.accessibleDescription()
        assert cell.memory_queue_snapshot()[0]["name"] == "qoder-lab"
        glyph = cell.findChild(_AgentGlyph)
        assert glyph is not None
        assert glyph.uses_named_agent_protocol_signature()
    finally:
        cell.close()


def test_agent_brand_avatars_keep_key_agent_features(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.agent_discovery_view import _AgentBrandAvatar

    app = QApplication.instance() or QApplication([])
    claude = _AgentBrandAvatar("claude_code", "Claude Code")
    codex = _AgentBrandAvatar("codex", "Codex")
    hermes = _AgentBrandAvatar("hermes", "Hermes")
    qoder = _AgentBrandAvatar("qoder", "Qoder")

    try:
        for avatar in (claude, codex, hermes, qoder):
            avatar.show()
            app.processEvents()
            assert avatar.uses_agent_brand_avatar()
            assert avatar.uses_recognizable_agent_avatar()
            assert avatar.uses_cursor_scale_micro_symbols()
            assert avatar.width() == 34
            assert avatar.height() == 34
        assert claude.uses_claude_pixel_robot_avatar()
        assert claude.uses_claude_official_pixel_robot_avatar()
        assert codex.uses_codex_terminal_bubble_avatar()
        assert not hermes.uses_codex_terminal_bubble_avatar()
        assert qoder.uses_family_agent_avatar()
        codex.set_active(True)
        codex.set_hovered(True)
        assert codex._active
        assert codex._hovered
    finally:
        for avatar in (claude, codex, hermes, qoder):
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
        "windsurf",
        "zed",
        "augment",
        "void",
        "pearai",
        "kiro",
        "aider",
        "opencode",
        "gemini_cli",
        "crush",
        "cline",
        "roo_code",
        "devin",
        "jules",
        "replit_agent",
        "github_copilot",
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
        assert "premium source command row" in view._source_scroller.accessibleDescription()
        cells = view.findChildren(AgentSourceCell)
        assert len(cells) == 1
        assert cells[0].accessibleName() == "AI 来源: Claude Code"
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
        assert header.uses_minimal_archive_symbols()
    finally:
        view.close()
