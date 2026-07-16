from __future__ import annotations

from pathlib import Path


def test_concept_panel_ledger_counts_and_signals(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    monkeypatch.delenv("QT_ACCESSIBILITY_REDUCE_MOTION", raising=False)
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.concept_panel import (
        ConceptPanel,
        _ConceptLedgerShell,
        _ConceptListItemDelegate,
        _ROLE_EVIDENCE_COUNT,
        _ROLE_KIND,
        _ROLE_LOCATION,
        _ROLE_SOURCE_INDEX,
        _group_concepts_for_display,
        _status_source_code,
    )

    app = QApplication.instance() or QApplication([])
    panel = ConceptPanel()
    panel.show()
    app.processEvents()

    try:
        panel.set_concepts([])
        assert panel.uses_source_ports()
        assert not panel.uses_shared_micro_scene_accents()
        assert not panel.uses_twinkling_star_specks()
        assert not panel.uses_rotating_wire_geometry()
        assert panel.uses_pixel_replay_title()
        assert panel._title_label.text() == "CONCEPT REPLAY"
        assert panel._title_label.uses_ide_lit_pixel_title()
        assert panel._title_label.uses_luminous_pixel_title()
        assert panel._subtitle_label.text() == "代码概念索引 · 同名证据已合并"
        assert theme.FG_DIM in panel._empty_state._detail.styleSheet()
        assert panel._empty_state.isVisible()
        assert panel._empty_state.accessibleName() == "概念索引空状态"
        assert not panel._empty_state.uses_source_ports()
        assert panel._empty_state.uses_open_empty_canvas()
        assert not panel._empty_state.uses_twinkling_star_specks()
        assert not panel._empty_state.uses_rotating_wire_geometry()
        assert panel._empty_state._trace.accessibleName() == "概念证据接入源场"
        assert not panel._empty_state._trace.uses_source_ports()
        assert panel._empty_state._trace.uses_linear_signal_nodes()
        assert not panel._empty_state._trace.uses_twinkling_star_specks()
        assert not panel._empty_state._trace.uses_rotating_wire_geometry()
        assert panel._empty_state._title.text() == "等待第一条概念证据"
        assert panel._empty_state._title.property("debriefPixelTitle") is not True
        assert "代码证据 → 复盘路线 → 可复习索引" in panel._empty_state._detail.text()
        assert "复盘线索" in panel._empty_state._body.text()
        assert panel._empty_state.uses_concept_replay_route_copy()
        assert not panel._list.isVisible()
        assert isinstance(panel._list_shell, _ConceptLedgerShell)
        assert not panel._list_shell.isVisible()
        assert panel._list_shell.accessibleName() == "概念黑场索引"
        assert panel._list_shell.uses_source_ports()
        assert not panel._list_shell.uses_coordinate_lattice()
        assert not panel._list_shell.uses_twinkling_star_specks()
        assert not panel._list_shell.uses_rotating_wire_geometry()
        assert panel._count_label.text() == "0 个概念 · 0 处证据"
        assert not panel._count_label.isVisible()
        assert not panel._mastery_rail.isVisible()
        assert not panel._ambient_timer.isActive()
        assert "background: transparent; border: none" in panel._list.styleSheet()
        assert "QFrame#ConceptMetric { background: transparent; border: none; }" in panel._pending_metric.styleSheet()
        assert panel._pending_metric.uses_source_ports()
        assert panel._pending_metric.uses_unframed_metric()
        assert theme.FG_DIM in panel._pending_metric._label.styleSheet()
        assert not panel._metrics_host.isVisible()
        assert panel._mastery_rail.uses_source_ports()
        assert not panel._mastery_rail.uses_twinkling_star_specks()
        assert not panel._mastery_rail.uses_rotating_wire_geometry()
        assert _status_source_code("mastered") == "READ"

        concepts = [
            {"id": 1, "name": "await", "status": "pending", "kind": "syntax", "file_path": "app.py", "line": 8},
            {"id": 2, "name": "dataclass", "status": "learning", "kind": "decorator", "file_path": "model.py", "line": 3},
            {"id": 3, "name": "pytest", "status": "mastered", "kind": "tool", "file_path": "tests/test_app.py", "line": 1},
            {"id": 4, "name": "await", "status": "pending", "kind": "syntax", "file_path": "worker.py", "line": 12},
        ]
        panel.set_concepts(concepts)

        assert not panel._empty_state.isVisible()
        assert panel._list.isVisible()
        assert panel._list_shell.isVisible()
        assert panel._list_shell._node_count == 3
        assert isinstance(panel._list.itemDelegate(), _ConceptListItemDelegate)
        assert "QListWidget::item:selected { background: transparent; }" in panel._list.styleSheet()
        assert panel._count_label.text() == "3 个概念 · 4 处证据"
        assert not panel._load_more.isVisible()
        assert panel._count_label.isVisible()
        assert panel._mastery_rail.isVisible()
        assert panel._pending_metric._value.text() == "1"
        assert panel._learning_metric._value.text() == "1"
        assert panel._mastered_metric._value.text() == "1"
        assert not panel._items_by_id[1].text().startswith("[ ]")
        assert "2 处证据" in panel._items_by_id[1].text()
        assert panel._items_by_id[1].sizeHint().height() == 58
        assert panel._items_by_id[1].icon().isNull()
        assert panel._items_by_id[1].data(_ROLE_KIND) == "syntax"
        assert panel._items_by_id[1].data(_ROLE_LOCATION) == "app.py:8"
        assert panel._items_by_id[1].data(_ROLE_SOURCE_INDEX) == 0
        assert panel._items_by_id[1].data(_ROLE_EVIDENCE_COUNT) == 2
        assert 4 not in panel._items_by_id

        clicked: list[tuple[int, str]] = []
        panel.concept_clicked.connect(lambda cid, name: clicked.append((cid, name)))
        panel._on_clicked(panel._items_by_id[1])
        assert clicked == [(1, "await")]

        clicked.clear()
        panel._list.setCurrentItem(panel._items_by_id[2])
        panel._list.setFocus()
        QTest.keyClick(panel._list, Qt.Key.Key_Return)
        QTest.keyClick(panel._list, Qt.Key.Key_Space)
        app.processEvents()
        assert clicked == [(2, "dataclass"), (2, "dataclass")]

        panel.update_status_by_name("await", "learning")
        assert panel._count_label.text() == "3 个概念 · 4 处证据"
        assert panel._pending_metric._value.text() == "0"
        assert panel._learning_metric._value.text() == "2"
        panel.set_animation_phase(0.42)
        assert panel._mastery_rail._phase == 0.42
        assert panel._empty_state._trace._phase == 0.42
        assert panel._list_shell._phase == 0.42

        grouped = _group_concepts_for_display(
            [
                {"id": 8, "name": "trace", "status": "pending", "kind": "", "file_path": "", "line": None},
                {"id": 9, "name": "trace", "status": "mastered", "kind": "call", "file_path": "route.py", "line": 4},
            ]
        )
        assert grouped == [
            {
                "id": 8,
                "name": "trace",
                "status": "mastered",
                "kind": "call",
                "file_path": "route.py",
                "line": 4,
                "evidence_count": 2,
            }
        ]
    finally:
        panel.close()


def test_concept_panel_batches_large_indexes_without_losing_totals(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from debrief.ui.concept_panel import ConceptPanel, _CONCEPT_BATCH_SIZE

    app = QApplication.instance() or QApplication([])
    panel = ConceptPanel()
    panel.show()
    concepts = [
        {
            "id": index + 1,
            "name": f"concept-{index:04d}",
            "status": "learning" if index == 450 else "pending",
            "kind": "symbol",
            "file_path": "large.py",
            "line": index + 1,
        }
        for index in range(501)
    ]

    try:
        panel.set_concepts(concepts)
        app.processEvents()

        assert panel._list.count() == _CONCEPT_BATCH_SIZE
        assert len(panel._items_by_id) == _CONCEPT_BATCH_SIZE
        assert panel._count_label.text() == "501 个概念 · 501 处证据 · 已显示 200"
        assert panel._pending_metric._value.text() == "500"
        assert panel._learning_metric._value.text() == "1"
        assert panel._load_more.isVisible()

        panel._load_more.click()
        app.processEvents()
        assert panel._list.count() == _CONCEPT_BATCH_SIZE * 2
        assert panel._count_label.text() == "501 个概念 · 501 处证据 · 已显示 400"

        panel.update_status_by_name("concept-0450", "mastered")
        assert panel._learning_metric._value.text() == "0"
        assert panel._mastered_metric._value.text() == "1"

        panel._load_more.click()
        app.processEvents()
        assert panel._list.count() == 501
        assert panel._count_label.text() == "501 个概念 · 501 处证据"
        assert not panel._load_more.isVisible()
        assert panel._items_by_id[451].data(Qt.ItemDataRole.UserRole) == 451
    finally:
        panel.close()


def test_concept_panel_source_ports_do_not_use_round_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/concept_panel.py"
    ).read_text(encoding="utf-8")

    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "QRadialGradient",
        "glow",
        "orbit",
        "轨道",
        "check-circle",
        "material",
        "Material",
        "radius",
        "border-radius",
        "card",
        "Card",
        "badge",
        "Badge",
        "徽章",
        "_recount_badge",
        "_STATUS_SVG",
        "load_icon",
        "setIcon",
    )
    for term in banned_terms:
        assert term not in source
    assert "_paint_source_scan_spine" in source
    assert "_paint_concept_coordinate_lattice" in source
    assert "_paint_concept_wire_cell" in source
    assert "uses_source_ports" in source
    assert "uses_coordinate_lattice" in source
    assert "paint_micro_scene_accents" in source
    assert "uses_shared_micro_scene_accents" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_concept_replay_route_copy" in source
    assert "uses_open_empty_canvas" in source
    assert "uses_linear_signal_nodes" in source
    assert "代码证据 → 复盘路线 → 可复习索引" in source
    assert "复盘线索" in source
    assert "CONCEPT REPLAY" in source
    assert "代码概念索引 · 同名证据已合并" in source
    assert "AI 解释" not in source
    assert "概念修复图谱" not in source
    assert "概念掌握修复源线" not in source


def test_concept_panel_ambient_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.concept_panel import ConceptPanel

    app = QApplication.instance() or QApplication([])
    panel = ConceptPanel()
    panel.show()
    app.processEvents()

    try:
        assert not panel._ambient_timer.isActive()
        panel.set_animation_phase(1.4)
        assert 0.39 < panel._phase < 0.41
    finally:
        panel.close()
