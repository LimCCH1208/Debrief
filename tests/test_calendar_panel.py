from __future__ import annotations

from pathlib import Path

from debrief.ui.calendar_panel import _bucket, _calendar_metrics, _metric_source_code


def test_calendar_metrics_summarize_activity() -> None:
    rows = [
        {"d": "2026-07-01", "mc": 0, "sc": 0, "has_summary": False},
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
    ]

    assert _calendar_metrics(rows) == {
        "active_days": 2,
        "messages": 38,
        "sessions": 5,
        "summary_days": 1,
        "peak_day": "2026-07-03",
        "peak_messages": 30,
    }


def test_calendar_bucket_boundaries() -> None:
    assert _bucket(0) == 0
    assert _bucket(5) == 1
    assert _bucket(20) == 2
    assert _bucket(50) == 3
    assert _bucket(51) == 4


def test_calendar_metric_source_codes_match_replay_fields() -> None:
    assert _metric_source_code("活跃天数") == "DAY"
    assert _metric_source_code("复盘会话") == "SES"
    assert _metric_source_code("复盘段落") == "SEG"
    assert _metric_source_code("证据片段") == "EVD"
    assert _metric_source_code("已生成总结") == "SUM"
    assert _metric_source_code("未知") == "RPL"


def test_heatmap_grid_fits_compact_width(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import HeatmapView

    app = QApplication.instance() or QApplication([])
    heatmap = HeatmapView()
    heatmap.resize(720, 180)
    heatmap.show()
    app.processEvents()

    try:
        cell, gap, left = heatmap._grid_metrics()
        weeks = heatmap._days_back // 7 + 1
        grid_width = weeks * cell + (weeks - 1) * gap
        assert heatmap.accessibleName() == "复盘轨迹材料账本"
        assert left >= 0
        assert grid_width <= heatmap.width()
    finally:
        heatmap.close()


def test_calendar_panel_updates_replay_signal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    rows = [
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 30, "sc": 3, "has_summary": False},
    ]
    panel.set_activity(rows)
    opened_days: list[str] = []
    panel.day_clicked.connect(opened_days.append)
    panel.resize(880, 520)
    panel.show()
    app.processEvents()

    try:
        assert panel.accessibleName() == "复盘轨迹页面"
        assert panel.uses_calendar_black_field()
        assert not panel.uses_calendar_motion_accents()
        assert not panel.uses_black_field_lumen()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert panel.uses_pixel_title_language()
        assert panel._pixel_eyebrow.text() == "REPLAY TREE"
        assert panel._title.property("debriefPixelTitle") is not True
        assert panel.uses_quiet_replay_history_workspace()
        assert not panel._ambient_timer.isActive()
        panel.set_animation_phase(0.37)
        assert panel._ambient_phase == 0.37
        assert panel._empty_trail._signal._phase == 0.37
        assert panel._metric_rail.accessibleName() == "复盘摘要索引带"
        assert panel._metric_rail.uses_source_ports()
        assert panel._metric_rail.uses_black_field_lumen()
        assert panel._metric_rail.uses_quiet_replay_history_workspace()
        assert "38 条证据片段" in panel._metric_rail.accessibleDescription()
        assert "5 个复盘段落" in panel._metric_rail.accessibleDescription()
        assert panel._active_metric.uses_source_ports()
        assert panel._active_metric.uses_replay_coordinate()
        assert panel._active_metric.uses_pixel_metric_marker()
        assert panel._active_metric.uses_quiet_replay_history_workspace()
        assert panel._active_metric.accessibleDescription() == "活跃天数: 2"
        assert panel._heatmap.accessibleName() == "复盘轨迹材料账本"
        assert panel._heatmap.uses_source_ports()
        assert not panel._heatmap.uses_black_field_lumen()
        assert not panel._heatmap.uses_twinkling_star_specks()
        assert not panel._heatmap.uses_rotating_wire_geometry()
        assert panel._heatmap.uses_quiet_replay_history_workspace()
        assert panel._heatmap._phase == 0.37
        assert panel._heatmap.accessibleDescription() == "2 个活跃复盘日, 1 个已生成总结"
        assert panel._knowledge_tree.accessibleName() == "可拖拽复盘知识树"
        assert panel._knowledge_tree.uses_drag_focus_interaction()
        assert not panel._knowledge_tree.uses_continuous_animation()
        assert len(panel._knowledge_tree._nodes) == 9
        day_node = panel._knowledge_tree._nodes["day:2026-07-03"]
        original = day_node.pos()
        start = panel._knowledge_tree.mapFromScene(original)
        QTest.mousePress(
            panel._knowledge_tree.viewport(), Qt.MouseButton.LeftButton, pos=start,
        )
        QTest.mouseMove(panel._knowledge_tree.viewport(), start + QPoint(24, -8), delay=30)
        QTest.mouseRelease(
            panel._knowledge_tree.viewport(), Qt.MouseButton.LeftButton,
            pos=start + QPoint(24, -8),
        )
        assert day_node.pos() != original
        panel._knowledge_tree.focus_node("day:2026-07-03")
        assert panel._knowledge_tree.is_emphasized("evidence:2026-07-03")
        assert not panel._knowledge_tree.is_emphasized("evidence:2026-07-02")
        assert panel._recent_ledger.accessibleName() == "近期复盘记录带"
        assert panel._recent_ledger.uses_segment_endpoint_language()
        assert panel._recent_ledger.uses_pixel_dates()
        assert panel._recent_ledger.row_dates() == ["2026-07-03", "2026-07-02"]
        assert panel._recent_ledger.isVisible()
        QTest.mouseClick(
            panel._recent_ledger,
            Qt.MouseButton.LeftButton,
            pos=panel._recent_ledger._row_rect(0).center().toPoint(),
        )
        assert opened_days == ["2026-07-03"]
        assert panel._active_metric._value.text() == "2"
        assert not panel._empty_trail.isVisible()
        assert panel._trail_field.isVisible()
        assert not panel._empty_tail.isVisible()
        assert panel._metric_rail.isVisible()
        assert panel._trail_field.accessibleName() == "年度复盘轨迹场"
        assert panel._knowledge_tree.geometry().top() - panel._metric_rail.geometry().bottom() <= 24
        assert panel._insight.geometry().top() - panel._knowledge_tree.geometry().bottom() <= 20
    finally:
        panel.close()


def test_calendar_panel_empty_history_uses_replay_trail_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication, QLabel

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel.set_activity([])
    panel.resize(880, 620)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_trail.isVisible()
        assert not panel._trail_field.isVisible()
        assert panel._recent_ledger.row_dates() == []
        assert panel._empty_tail.isVisible()
        assert not panel._metric_rail.isVisible()
        assert panel._empty_trail.accessibleName() == "复盘轨迹空状态"
        assert not panel._empty_trail.uses_black_field_lumen()
        assert panel._empty_trail.uses_quiet_replay_history_workspace()
        assert panel._empty_trail._signal.accessibleName() == "复盘轨迹接入信号"
        assert panel._empty_trail._signal.uses_source_ports()
        assert not panel._empty_trail._signal.uses_black_field_lumen()
        assert not panel._empty_trail._signal.uses_twinkling_star_specks()
        assert not panel._empty_trail._signal.uses_rotating_wire_geometry()
        assert panel._empty_trail._signal.uses_quiet_replay_history_workspace()
        assert not panel._empty_trail._signal._timer.isActive()
        assert panel._empty_trail._title.property("debriefPixelTitle") is not True
        assert panel._active_metric._value.text() == "0"
        assert panel._insight.text() == "第一次复盘完成后，debrief 会把日期、证据片段和总结状态写入轨迹。"
        labels = [child.text() for child in panel._empty_trail.findChildren(QLabel)]
        assert "打开项目并完成一次代码复盘" in labels
    finally:
        panel.close()


def test_replay_tree_builds_data_driven_knowledge_tree(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import ReplayKnowledgeTree

    app = QApplication.instance() or QApplication([])
    tree = ReplayKnowledgeTree()
    rows = [
        {"d": "2026-07-02", "mc": 8, "sc": 2, "has_summary": True},
        {"d": "2026-07-03", "mc": 12, "sc": 3, "has_summary": False},
    ]
    concepts = [
        {"id": 1, "name": "build_route", "file_path": "app.py", "kind": "function", "status": "pending"},
        {"id": 2, "name": "read_history", "file_path": "app.py", "kind": "call"},
        {"id": 3, "name": "await", "file_path": "worker.py", "kind": "async", "status": "mastered"},
        {"id": 4, "name": "ReplayRoute", "file_path": "routes.py", "kind": "class"},
    ]
    evidence = {
        "2026-07-02": [{"file_path": "app.py"}],
        "2026-07-03": [{"file_path": "worker.py"}, {"file_path": "routes.py"}],
    }
    tree.set_activity(
        rows,
        concepts=concepts,
        evidence_by_day=evidence,
        project_name="debrief-core",
    )

    try:
        assert tree._nodes["root"].label == "debrief-core"
        assert not tree.uses_reference_graph_topology()
        assert tree.uses_vertical_data_tree()
        assert tree.uses_sacred_gold_light_field()
        assert tree.uses_subtle_erdtree_contour()
        assert tree.uses_semantic_zoom_navigation()
        assert tree.uses_three_depth_layers()
        assert tree.uses_pointer_directed_light()
        assert tree.uses_immersive_overview()
        assert tree.uses_knowledge_lifecycle_light()
        assert tree.knowledge_state("concept:1") == "pending"
        assert tree.knowledge_state("concept:3") == "mastered"
        assert tree.growth_stage() == "seedling"
        assert 0.12 < tree.growth_progress() < 0.32
        assert len(tree._nodes) >= 12
        assert len(tree._links) == len(tree._nodes) - 1
        assert tree._parent_by_key["day:2026-07-02"] == "root"
        assert tree._parent_by_key["day:2026-07-03"] == "day:2026-07-02"
        assert tree._parent_by_key["concept:3"] == "day:2026-07-03"
        route = tree.path_to_root("concept:3")
        assert route == ["concept:3", "day:2026-07-03", "day:2026-07-02", "root"]
        assert len(route) == len(set(route))
        assert tree._nodes["root"].pos().y() > tree._nodes["day:2026-07-03"].pos().y()
        tree.focus_node("concept:3")
        assert tree.is_emphasized("root")
        assert tree.is_emphasized("day:2026-07-02")
        assert tree.is_emphasized("day:2026-07-03")
        assert tree._focus_animation.state() == tree._focus_animation.State.Running
        tree.resize(900, 460)
        tree.show()
        app.processEvents()
        overview_scale = tree.transform().m11()
        detail_rect = tree._detail_rect("concept:3")
        assert detail_rect.contains(tree._nodes["concept:3"].pos())
        assert detail_rect.contains(tree._nodes["root"].pos())
        tree.zoom_to_node("concept:3")
        assert tree._detail_zoom_active
        assert tree.semantic_zoom_level() >= 1
        assert tree.transform().m11() > overview_scale
        assert tree._overview_button.isVisible()
        tree.show_overview()
        assert not tree._detail_zoom_active
        assert tree.semantic_zoom_level() == 0
        assert not tree._overview_button.isVisible()
        tree.set_immersive(True)
        assert tree._immersive
        assert tree.maximumHeight() > 520
        tree.set_immersive(False)
        assert not tree._immersive
        assert tree.maximumHeight() == 520
    finally:
        tree.close()


def test_calendar_panel_empty_history_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import CalendarPanel

    app = QApplication.instance() or QApplication([])
    panel = CalendarPanel()
    panel.set_activity([])
    panel.resize(760, 600)
    panel.show()
    app.processEvents()

    try:
        assert panel._empty_trail.isVisible()
        assert not panel._empty_trail._signal._timer.isActive()
        assert not panel._ambient_timer.isActive()
        assert panel._streak_label.text() == ""
    finally:
        panel.close()


def test_day_summary_dialog_exposes_replay_evidence(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import (
        DaySummaryDialog,
        _DaySummaryCloseCommandButton,
        _DaySummaryRegenerateCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(3, 42)
    dialog.set_summary("## 当日复盘\n\n完成了项目入口和测试路径的梳理。")
    dialog.show()
    app.processEvents()

    try:
        assert dialog.accessibleName() == "单日复盘详情"
        assert dialog.uses_pixel_day_title()
        assert dialog._header.text() == "2026-07-03"
        assert dialog._header.accessibleName() == "复盘日期 2026-07-03"
        assert dialog.uses_single_replay_signal_path()
        assert dialog.summary_status() == "已生成"
        assert dialog._day_strip.accessibleName() == "单日复盘证据源线"
        assert not dialog._day_strip.uses_source_ports()
        assert dialog._day_strip.uses_linear_signal_nodes()
        assert not dialog._day_strip.uses_black_field_lumen()
        assert not dialog._day_strip.uses_twinkling_star_specks()
        assert not dialog._day_strip.uses_rotating_wire_geometry()
        assert dialog._day_strip._summary_ready is True
        assert dialog._day_strip.signal_snapshot() == [
            {"label": "证据", "value": "42 条", "ready": True},
            {"label": "模型", "value": "3 段", "ready": True},
            {"label": "总结", "value": "已生成", "ready": True},
        ]
        assert "42 条" in dialog._day_strip.accessibleDescription()
        assert dialog._summary_surface.uses_open_summary_band()
        assert dialog._summary_state.text() == "已生成总结"
        assert isinstance(dialog._regen, _DaySummaryRegenerateCommandButton)
        assert dialog._regen.objectName() == "daySummaryRegenerateButton"
        assert dialog._regen.accessibleName() == "重新生成单日复盘"
        assert not dialog._regen.uses_source_port()
        assert dialog._regen.uses_unboxed_command_glyph()
        assert dialog._regen.uses_open_command_surface()
        assert "refresh-cw" not in dialog._regen.styleSheet()
        assert "border: 1px solid" not in dialog._regen.styleSheet()
        assert "#30343B" not in dialog._regen.styleSheet()
        assert isinstance(dialog._close_btn, _DaySummaryCloseCommandButton)
        assert dialog._close_btn.objectName() == "daySummaryCloseButton"
        assert not dialog._close_btn.uses_source_port()
        assert dialog._close_btn.uses_unboxed_command_glyph()
        assert dialog._close_btn.uses_open_command_surface()
        assert "#F1F3F5" not in dialog._close_btn.styleSheet()
        assert "#FFFFFF" not in dialog._close_btn.styleSheet()
        assert "#090A0C" not in dialog._close_btn.styleSheet()
        assert "##" not in dialog._summary.toPlainText()
        assert "当日复盘" in dialog._summary.toPlainText()
        dialog.resize(660, 440)
        app.processEvents()
        assert dialog._summary_state.geometry().left() > dialog._header.geometry().right()
        assert dialog._close_btn.geometry().right() <= dialog.width() - 30
    finally:
        dialog.close()


def test_day_summary_regenerate_command_emits(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog, _DaySummaryRegenerateCommandButton

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    emitted: list[bool] = []
    dialog._regen.clicked.connect(lambda: emitted.append(True))
    dialog.set_summary("当天完成了代码入口复盘。")
    dialog.show()
    app.processEvents()

    try:
        assert isinstance(dialog._regen, _DaySummaryRegenerateCommandButton)
        assert dialog._regen.isEnabled()

        dialog._regen.click()
        assert emitted == [True]
    finally:
        dialog.close()


def test_day_summary_dialog_generating_uses_selective_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(2, 18)
    dialog.set_generating()
    dialog.show()
    app.processEvents()

    try:
        assert dialog._summary_state.text() == "正在生成复盘"
        assert dialog.summary_status() == "生成中"
        assert dialog._day_strip._mode == "generating"
        assert dialog._day_strip._timer.isActive()
        assert not dialog._regen.isEnabled()
    finally:
        dialog.close()


def test_day_summary_dialog_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_generating()
    dialog.show()
    app.processEvents()

    try:
        assert dialog._day_strip._mode == "generating"
        assert not dialog._day_strip._timer.isActive()
    finally:
        dialog.close()


def test_day_summary_dialog_error_state_is_text_backed(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.calendar_panel import DaySummaryDialog, _DaySummaryRecoveryField

    app = QApplication.instance() or QApplication([])
    dialog = DaySummaryDialog("2026-07-03")
    dialog.set_meta(3, 42)
    dialog.set_error("模型暂时不可用")
    dialog.show()
    app.processEvents()

    try:
        assert dialog._summary_state.text() == "生成中断"
        assert dialog._header.text() == "2026-07-03"
        assert dialog.uses_pixel_day_title()
        assert dialog._header.isVisible()
        assert dialog._meta.text() == "3 个复盘段落 · 42 条证据片段"
        assert dialog._meta.isVisible()
        assert dialog.summary_status() == "失败"
        assert dialog._day_strip._mode == "error"
        assert not dialog._summary.isVisible()
        assert isinstance(dialog._summary_error_field, _DaySummaryRecoveryField)
        assert dialog._summary_error_field.isVisible()
        assert dialog._summary_error_field.accessibleName() == "单日复盘恢复场"
        assert dialog._summary_error_field.uses_text_backed_recovery()
        assert dialog._day_strip.signal_snapshot()[1] == {
            "label": "模型",
            "value": "连接中断",
            "ready": False,
        }
        assert "模型暂时不可用" in dialog._summary_error_field._message.text()
        assert "模型暂时不可用" in dialog._summary_error_field.accessibleDescription()
        assert dialog._regen.isEnabled()
    finally:
        dialog.close()


def test_calendar_panel_source_ports_do_not_use_round_glow_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/calendar_panel.py"
    ).read_text(encoding="utf-8")

    assert "_paint_replay_scan_spine" in source
    assert "_paint_calendar_black_field" in source
    assert "_paint_calendar_signal_specks" in source
    assert "_paint_calendar_wire_volume" in source
    assert "uses_calendar_black_field" in source
    assert "uses_calendar_motion_accents" in source
    assert "uses_replay_coordinate" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_quiet_replay_history_workspace" in source
    assert "让代码证据、概念和复盘日期在同一棵知识树里显出关联" in source
    assert "可拖拽复盘知识树" in source
    assert 'self.setAccessibleName("复盘轨迹页面")' in source
    assert "把 AI 复盘沉淀成日期、证据片段与学习节奏" not in source
    assert "代码证据 -> 复盘路线 -> 学习轨迹" in source
    assert "完成一次 AI 复盘后" not in source
    assert "#111316" not in source
    assert "#2B3037" not in source

    banned_terms = (
        "drawRoundedRect",
        "drawArc",
        "QPolygonF",
        "RoundCap",
        "RoundJoin",
        "helix",
        "orbit",
        "轨道",
        "capsule",
        "胶囊",
        "圆环",
        "material",
        "Material",
        "border-radius",
        "card",
        "Card",
        "badge",
        "Badge",
        "_paint_product_surface",
        "_paint_material_shell",
        "DaySummaryRecoveryCard",
        "_summary_error_card",
        "恢复卡",
        "recovery card",
        "证据追问",
    )
    for term in banned_terms:
        assert term not in source
    assert "证据线索" in source
    assert "证据片段" in source
