from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from debrief.ui.knowledge_tree_view import (
    KnowledgeTreeView,
    _ConceptFocusLens,
    _ConceptRepairActionButton,
    _KnowledgeBackCommandButton,
    _KnowledgeTreeItemDelegate,
    _ROW_KIND_ROLE,
    _ROW_META_ROLE,
    _atlas_metrics,
    _concept_display_name,
    _level_source_code,
    _level_from_row,
    _repair_action_button_label,
    _repair_action_copy,
    _source_summary,
    _source_text,
    _subdomain_display_name,
)
from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import QFrame, QStyleOptionViewItem


def test_knowledge_tree_atlas_metrics_group_rows() -> None:
    rows = [
        {"concept_name": "函数", "mastery_level": 0, "domain": "Python"},
        {"concept_name": "闭包", "mastery_level": 1, "domain": "Python"},
        {"concept_name": "AST", "mastery_level": 2, "domain": "编译"},
        {"concept_name": "参数解析", "mastery_level": 3, "domain": "项目结构"},
    ]

    assert _atlas_metrics(rows) == {
        "total": 4,
        "learning": 2,
        "mastered": 1,
        "domains": 3,
    }


def test_concept_focus_reading_geometry_keeps_labels_and_xp_clear() -> None:
    rect = QRectF(0, 0, 360, 270)
    line_start, line_end, marker, telemetry_text = _ConceptFocusLens._telemetry_layout(rect)

    assert line_start.x() < line_end.x()
    assert marker.right() < telemetry_text.left()
    assert line_end.x() < telemetry_text.left()

    reactor = QRectF(rect).adjusted(18, 78, -18, -102)
    points = _ConceptFocusLens._reactor_points(reactor)
    assert points[0].x() - 39 >= reactor.left()
    assert points[-1].x() + 39 <= reactor.right()


def test_subdomain_progress_layout_keeps_complete_count_visible() -> None:
    rect = QRectF(0, 0, 620, 40)
    count_text_width = 31.0

    label, meter, count = _KnowledgeTreeItemDelegate._subdomain_progress_layout(
        rect,
        label_left=172.0,
        count_text_width=count_text_width,
    )

    assert count.width() >= count_text_width + 8
    assert meter.right() + 12 <= count.left()
    assert label.right() + 14 <= meter.left()
    assert label.width() > 0


def test_knowledge_tree_translates_extractor_kinds_for_beginners() -> None:
    assert _subdomain_display_name("async_def") == "异步函数"
    assert _subdomain_display_name("function_def") == "函数"
    assert _subdomain_display_name("custom_runtime") == "custom runtime"


def test_knowledge_tree_humanizes_internal_concept_keys_for_learners() -> None:
    assert _concept_display_name("entry_point") == "程序入口"
    assert _concept_display_name("comparison_operator") == "比较运算符"
    assert _concept_display_name("project_specific_hook") == "project specific hook"
    assert _concept_display_name("async def build_route") == "async def build_route"


def test_knowledge_tree_source_copy_hides_raw_json() -> None:
    row = {"source_projects": "[1, 2, 3]", "sessions_count": 5}

    assert _source_text(row) == "3 个项目"
    assert _source_summary(row) == "3 个来源项目 · 5 次复盘会话"


def test_knowledge_tree_level_falls_back_to_mastery_text() -> None:
    assert _level_from_row({"mastery": "mastered"}) == 3
    assert _level_from_row({"mastery_level": "2"}) == 2
    assert _level_source_code(0) == "E0"
    assert _level_source_code(2) == "P2"
    assert _level_source_code(9) == "M3"


def test_knowledge_tree_repair_action_copy_tracks_mastery_level() -> None:
    row = {"source_projects": "[1, 2]", "parent_concept": "函数"}

    assert _repair_action_button_label(0) == "查看概念证据"
    assert _repair_action_button_label(1) == "查看概念证据"
    assert _repair_action_button_label(3) == "查看概念证据"
    assert _repair_action_copy(row, 0) == (
        "看 1 处真实代码",
        "先确认它在项目里负责什么",
        "能说清它在当前项目里的作用",
    )
    assert _repair_action_copy(row, 1) == (
        "做 1 次短练习",
        "已经见过它，但还需要无提示判断",
        "能独立解释并复现",
    )
    assert _repair_action_copy(row, 2) == (
        "无提示复盘一遍",
        "已经连到上游概念「函数」，现在练稳定回忆",
        "能在新代码中主动使用",
    )
    assert _repair_action_copy(row, 3) == (
        "安排一次轻复习",
        "已经掌握，这次只防止遗忘",
        "保持跨项目迁移能力",
    )


def test_knowledge_tree_view_updates_concept_signal(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    class DummyDb:
        def get_user_knowledge_for_tree(self) -> list[dict]:
            return [
                {"concept_name": "函数", "mastery_level": 1, "domain": "Python", "source_projects": "[1]"},
                {"concept_name": "测试桩", "mastery_level": 3, "domain": "测试", "source_projects": "[2]"},
            ]

    class DummyMainWindow:
        _db = DummyDb()
        _concepts: list[dict] = []

    app = QApplication.instance() or QApplication([])
    view = KnowledgeTreeView()
    view.load_data(DummyMainWindow())
    first_top_level_item = view._tree.topLevelItem(0)
    view.load_data(DummyMainWindow())
    view.resize(960, 620)
    view.show()
    app.processEvents()

    try:
        assert not hasattr(view, "_signal_strip")
        assert not view.uses_knowledge_field_plane()
        assert view.uses_knowledge_black_field()
        assert view.uses_black_field_lumen()
        assert not view.uses_knowledge_motion_accents()
        assert not view.uses_twinkling_star_specks()
        assert not view.uses_rotating_wire_geometry()
        assert view.uses_quiet_knowledge_workspace()
        assert view.uses_cursor_scale_micro_symbols()
        assert view.accessibleName() == "概念账本页面"
        assert view.focusPolicy() == Qt.FocusPolicy.StrongFocus
        assert "2 个概念" in view.accessibleDescription()
        assert "1 个已固化" in view.accessibleDescription()
        assert "概念预览" in view.accessibleDescription()
        assert "函数 练习中" in view.accessibleDescription()
        assert "当前焦点" in view.accessibleDescription()
        assert view._overview.accessibleName() == "知识复盘总览"
        assert view._overview.uses_pixel_title_language()
        assert view._overview.minimumHeight() >= 110
        assert view._overview.maximumHeight() <= 154
        assert view._summary.objectName() == "knowledgeHeroSummary"
        assert not view._summary.isVisible()
        assert isinstance(view._back_btn, _KnowledgeBackCommandButton)
        assert view._back_btn.accessibleName() == "返回上一页"
        view.set_return_destination("课程闯关")
        assert view._back_btn.text() == "返回课程闯关"
        assert view._back_btn.accessibleName() == "返回课程闯关"
        assert not view._back_btn.uses_source_port()
        assert view._back_btn.uses_unboxed_command_glyph()
        assert view._back_btn.uses_open_command_surface()
        assert not view._back_btn.uses_pixel_title_language()
        assert view._back_btn.uses_system_label_language()
        assert "message-circle" not in view._back_btn.styleSheet()
        assert "border: 1px solid" not in view._back_btn.styleSheet()
        assert "#30343B" not in view._back_btn.styleSheet()
        assert "2 个概念" in view._overview.accessibleDescription()
        assert view._tree.topLevelItem(0) is first_top_level_item
        assert "1 个已固化" in view._overview.accessibleDescription()
        assert "当前焦点" in view._overview.accessibleDescription()
        assert "练后结果" in view._overview.accessibleDescription()
        hero_rect = QRectF(0, 0, 960, 162)
        subtitle = view._overview._hero_subtitle_layout(hero_rect)
        _, practice_label, practice_title = view._overview._outcome_trace_layout(hero_rect)
        assert practice_label.top() - subtitle.bottom() >= 8
        assert practice_title.top() - practice_label.bottom() >= 12
        assert view._repair_stage.accessibleName() == "概念复盘舞台"
        assert view._repair_stage.uses_source_ports()
        assert view._repair_stage.uses_black_field_lumen()
        assert view._repair_stage.uses_twinkling_star_specks()
        assert view._repair_stage.uses_rotating_wire_geometry()
        assert view._repair_stage.uses_quiet_knowledge_workspace()
        assert view._repair_stage.uses_cursor_scale_micro_symbols()
        assert "当前焦点" in view._repair_stage.accessibleDescription()
        assert "练后结果" in view._repair_stage.accessibleDescription()
        view._repair_stage.set_animation_phase(0.42)
        assert not view._repair_stage._timer.isActive()
        assert view._tree.topLevelItemCount() == 2
        assert view._tree.accessibleName() == "概念谱系列表"
        assert "2 个概念" in view._tree.accessibleDescription()
        assert "1 个已固化" in view._tree.accessibleDescription()
        assert view._tree.columnCount() == 1
        assert view._tree.isHeaderHidden()
        assert view._tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert view._tree.frameShape() == QFrame.Shape.NoFrame
        assert view._tree.indentation() == 10
        assert isinstance(view._tree.itemDelegate(), _KnowledgeTreeItemDelegate)
        assert view._tree.itemDelegate().uses_source_coordinates()
        assert view._tree.itemDelegate().uses_cursor_scale_micro_symbols()
        assert view._tree.itemDelegate().uses_open_signal_nodes()
        delegate = view._tree.itemDelegate()
        option = QStyleOptionViewItem()
        domain_index = view._tree.indexFromItem(view._tree.topLevelItem(0))
        subdomain_index = view._tree.indexFromItem(view._tree.topLevelItem(0).child(0))
        concept_index = view._tree.indexFromItem(view._tree.topLevelItem(0).child(0).child(0))
        assert delegate.sizeHint(option, domain_index).height() >= 68
        assert delegate.sizeHint(option, subdomain_index).height() >= 48
        assert delegate.sizeHint(option, concept_index).height() >= 82
        assert view._inspector._lens.minimumHeight() >= 270
        assert view._inspector._lens._action_button.minimumHeight() >= 38
        assert "item:selected { background: transparent" in view._tree.styleSheet()
        assert view._tree.topLevelItem(0).data(0, _ROW_KIND_ROLE) == "domain"
        assert view._tree.topLevelItem(0).child(0).data(0, _ROW_KIND_ROLE) == "subdomain"
        assert view._tree.topLevelItem(0).child(0).child(0).data(0, _ROW_KIND_ROLE) == "concept"
        assert "领域 Python" in view._tree.topLevelItem(0).data(
            0, Qt.ItemDataRole.AccessibleTextRole
        )
        assert "概念 函数" in view._tree.topLevelItem(0).child(0).child(0).data(
            0, Qt.ItemDataRole.AccessibleTextRole
        )
        assert "来源" in view._tree.topLevelItem(0).child(0).child(0).data(
            0, Qt.ItemDataRole.AccessibleDescriptionRole
        )
        sub_meta = view._tree.topLevelItem(0).child(0).data(0, _ROW_META_ROLE)
        assert sub_meta["count"] == 1
        assert sub_meta["rate"] in {0, 100}
        assert view._tree.topLevelItem(0).child(0).child(0).icon(0).isNull()
        assert not (view._tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsSelectable)
        assert not (view._tree.topLevelItem(0).child(0).flags() & Qt.ItemFlag.ItemIsSelectable)
        assert view._inspector.accessibleName() == "概念焦点镜面板"
        assert view._inspector._lens.accessibleName() == "概念焦点镜"
        assert not view._inspector._lens.uses_source_ports()
        assert view._inspector._lens.uses_open_signal_nodes()
        assert view._inspector._lens.uses_pixel_title_language()
        assert view._inspector._lens.uses_segment_endpoint_language()
        assert view._inspector._lens.uses_black_field_lumen()
        assert not view._inspector._lens.uses_twinkling_star_specks()
        assert not view._inspector._lens.uses_rotating_wire_geometry()
        assert view._inspector._lens.uses_quiet_knowledge_workspace()
        assert view._inspector._lens.uses_cursor_scale_micro_symbols()
        assert not view._inspector._lens._empty
        assert view._inspector._lens._source == "1 个来源项目"
        assert view._inspector._lens._concept in {"函数", "测试桩"}
        assert view._inspector._lens._next_action in {"做 1 次短练习", "安排一次轻复习"}
        assert "下一步" in view._inspector.accessibleDescription()
        assert view._inspector._lens._action_button.isEnabled()
        assert isinstance(view._inspector._lens._action_button, _ConceptRepairActionButton)
        assert not view._inspector._lens._action_button.uses_source_port()
        assert view._inspector._lens._action_button.uses_unboxed_command_glyph()
        assert view._inspector._lens._action_button.uses_open_command_surface()
        assert view._inspector._lens._action_button.text() == "查看概念证据"
        assert view._inspector._lens._action_button.accessibleName() == "查看概念证据"
        assert "打开" in view._inspector._lens._action_button.accessibleDescription()
        assert "课程代码证据" in view._inspector._lens._action_button.accessibleDescription()
        assert "#F1F3F5" not in view._inspector._lens._action_button.styleSheet()
        assert "#FFFFFF" not in view._inspector._lens._action_button.styleSheet()
        triggered: list[bool] = []
        view.back_to_main.connect(lambda: triggered.append(True))
        view._back_btn.click()
        assert triggered == [True]
        evidence_rows: list[dict] = []
        view.concept_evidence_requested.connect(evidence_rows.append)
        view._inspector._lens._action_button.click()
        assert triggered == [True]
        assert len(evidence_rows) == 1
        assert evidence_rows[0]["concept_name"] in {"函数", "测试桩"}
        view._inspector._lens.set_animation_phase(0.38)
        assert not view._inspector._lens._timer.isActive()
        assert "1 个来源项目" in view._inspector.accessibleDescription()
    finally:
        view.close()


def test_knowledge_tree_prefers_current_project_over_unrelated_global_rows(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    calls: list[int] = []

    class DummyDb:
        def get_project_knowledge_for_tree(self, project_id: int) -> list[dict]:
            calls.append(project_id)
            return [
                {"concept_name": "当前入口", "mastery_level": 1, "domain": "当前项目"},
                {"concept_name": "异步任务", "mastery_level": 2, "domain": "当前项目"},
            ]

        def get_user_knowledge_for_tree(self) -> list[dict]:
            return [{"concept_name": "无关旧概念", "mastery_level": 3, "domain": "旧项目"}]

    class DummyMainWindow:
        _db = DummyDb()
        _project_id = 42
        _concepts: list[dict] = []

    app = QApplication.instance() or QApplication([])
    view = KnowledgeTreeView()
    view.load_data(DummyMainWindow())
    view.show()
    app.processEvents()
    try:
        assert calls == [42]
        assert "2 个概念" in view.accessibleDescription()
        assert "当前入口" in view.accessibleDescription()
        assert "无关旧概念" not in view.accessibleDescription()
    finally:
        view.close()


def test_knowledge_tree_follows_current_lesson_concept_and_evidence(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    class DummyDb:
        def get_project_knowledge_for_tree(self, project_id: int) -> list[dict]:
            assert project_id == 42
            return [
                {
                    "concept_name": "entry_point",
                    "mastery_level": 0,
                    "domain": "Python",
                    "source_projects": "[42]",
                    "file_path": "old.py",
                    "line": 2,
                },
                {
                    "concept_name": "unrelated_symbol",
                    "mastery_level": 0,
                    "domain": "当前项目",
                    "source_projects": "[42]",
                    "file_path": "other.py",
                    "line": 2,
                }
            ]

    lesson = SimpleNamespace(
        id="lesson-entry",
        title="程序从哪里开始运行",
        status="pending",
        part=1,
        concept_refs=["entry_point", "zz_course_only"],
        user_code_refs=[
            SimpleNamespace(
                file="main.py",
                lines=[14],
                why_relevant="项目的实际启动入口",
            )
        ],
    )

    class DummyMainWindow:
        _db = DummyDb()
        _project_id = 42
        _concepts: list[dict] = []
        _curriculum = SimpleNamespace(skeleton=[lesson])
        _current_lesson_id = "lesson-entry"
        _curriculum_view = SimpleNamespace(_active_lesson_id="lesson-entry")

    app = QApplication.instance() or QApplication([])
    view = KnowledgeTreeView()
    view.load_data(DummyMainWindow())
    view.show()
    app.processEvents()

    try:
        current = view._tree.currentItem()
        assert current is not None
        row = current.data(0, Qt.ItemDataRole.UserRole)
        assert row["concept_name"] == "entry_point"
        assert row["domain"] == "当前课程"
        assert row["file_path"] == "old.py"
        assert row["line"] == 2
        assert view._summary.text().startswith(
            "当前课程 2 个概念 · 项目索引 2 项"
        )
        assert "当前课程 2 个概念" in view._overview.accessibleDescription()
        assert "项目索引 2 项" in view._overview.accessibleDescription()
        assert "合并去重后 3 个概念" in view._overview.accessibleDescription()
        assert "项目索引 2 项" in view.accessibleDescription()
        assert "合并去重后 3 个概念" in view.accessibleDescription()
        assert "索引项" not in view.accessibleDescription()
        assert view._tree.topLevelItem(0).text(0) == "当前课程"
        assert view._tree.topLevelItem(0).child(0).childCount() == 2
        assert "当前焦点：程序入口" in view.accessibleDescription()
        assert "entry_point" not in view.accessibleDescription()

        evidence_rows: list[dict] = []
        view.concept_evidence_requested.connect(evidence_rows.append)
        view._inspector._lens._action_button.click()
        assert evidence_rows == [row]
    finally:
        view.close()


def test_knowledge_tree_empty_rows_use_ledger_state(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    class DummyDb:
        def get_user_knowledge_for_tree(self) -> list[dict]:
            return []

    class DummyMainWindow:
        _db = DummyDb()
        _concepts: list[dict] = []

    app = QApplication.instance() or QApplication([])
    view = KnowledgeTreeView()
    view.load_data(DummyMainWindow())
    view.resize(960, 620)
    view.show()
    app.processEvents()

    try:
        assert not view._tree.isVisible()
        assert view._empty_ledger.isVisible()
        assert view._empty_ledger.accessibleName() == "知识账本空状态"
        assert view._empty_ledger._signal.accessibleName() == "知识账本接入信号"
        assert view._empty_ledger._signal.uses_twinkling_star_specks()
        assert view._empty_ledger._signal.uses_rotating_wire_geometry()
        assert not view._empty_ledger._signal._timer.isActive()
        assert view._empty_ledger._title.text() == "等待第一组项目概念"
        assert "复盘 → 概念 → 项目记忆" in view._empty_ledger._detail.text()
        assert view._inspector._lens.accessibleName() == "概念焦点镜"
        assert view._inspector._lens._empty
        assert view._inspector._lens._concept == "概念证据待绑定"
        assert view._inspector._lens._source == "等待项目证据"
        assert not view._inspector._lens._action_button.isEnabled()
        assert "概念证据待绑定" in view._inspector.accessibleDescription()
        assert view._tree.topLevelItemCount() == 0
        assert view._summary.text() == "0 个概念"
    finally:
        view.close()


def test_knowledge_tree_view_source_ports_do_not_use_round_visual_language() -> None:
    source = Path("src/debrief/ui/knowledge_tree_view.py").read_text(encoding="utf-8")

    assert "_paint_source_port" in source
    assert "_paint_outcome_trace" in source
    assert "_paint_source_field_surface" in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_knowledge_field_plane" in source
    assert "_paint_knowledge_black_field" in source
    assert "_paint_knowledge_motion_accents" in source
    assert "_paint_knowledge_wire_space" not in source
    assert "uses_source_ports" in source
    assert "uses_source_coordinates" in source
    assert "uses_knowledge_field_plane" in source
    assert "uses_knowledge_black_field" in source
    assert "paint_black_field_lumen" in source
    assert "uses_black_field_lumen" in source
    assert "uses_knowledge_motion_accents" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_cursor_scale_micro_symbols" in source
    assert "CONCEPT REPLAY" in source
    assert "scale=3" in source
    assert "聊天" not in source
    assert "chat" not in source.lower()
    assert "概念修复地图" not in source
    assert "KNOWLEDGE REPAIR" not in source
    assert "PROJECT MEMORY" not in source
    assert "把 AI 开发痕迹里的概念、证据和掌握度接成可回看的项目记忆图谱" in source
    assert "看懂它在项目里的用法" not in source
    assert "AI 项目里的概念" not in source
    assert "下次项目里主动迁移" not in source
    assert "setIcon" not in source
    assert "load_icon" not in source
    banned_terms = (
        "drawRoundedRect",
        "radius=",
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
        "product",
        "Product",
        "material",
        "Material",
        "card",
        "Card",
        "badge",
        "Badge",
        "border-radius",
        "border-left",
        "line_x",
        "rect.left() - 8",
        "rect.left() - 11",
    )
    for term in banned_terms:
        assert term not in source
    assert "top_scan = QLinearGradient" in source
    assert 'painter.drawText(\n            QRectF(rect.left() + 18' in source
