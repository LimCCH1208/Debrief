from __future__ import annotations

from pathlib import Path


def test_debt_map_exposes_repair_graph_accessibility(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from debrief.ui.debt_map import DebtMapWidget

    app = QApplication.instance() or QApplication([])
    widget = DebtMapWidget(
        {"path": 5, "concept": 3, "test": 2, "arch": 4, "dep": 1},
        hero=True,
    )
    widget.resize(520, 226)
    widget.show()
    app.processEvents()

    try:
        assert widget.accessibleName() == "知识负债复盘图谱"
        assert widget.toolTip().startswith("知识负债复盘图谱")
        assert widget.accessibleDescription().startswith("复盘优先级")
        assert widget.uses_source_ports()
        assert widget.uses_twinkling_star_specks()
        assert widget.uses_rotating_wire_geometry()
        assert widget.uses_priority_rangefinder()
        assert "先修路径" in widget.accessibleDescription()
        assert "看架构" in widget.accessibleDescription()
        assert not widget._timer.isActive()
        widget.set_animation_phase(1.25)
        widget.grab()
        assert "path" in widget._node_hitboxes
        hover_pos = widget._node_hitboxes["path"].center()
        hover_event = QMouseEvent(
            QEvent.Type.MouseMove,
            hover_pos,
            hover_pos,
            hover_pos,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        widget.mouseMoveEvent(hover_event)
        app.processEvents()
        assert widget._hover_key == "path"
        assert "路径端口" in widget.toolTip()

        widget.set_scores({"path": 1, "concept": 5, "test": 4, "arch": 2, "dep": 3})
        assert "再补概念" in widget.accessibleDescription()
        assert "补测试" in widget.accessibleDescription()
    finally:
        widget.close()


def test_debt_map_source_field_avoids_glow_or_orbit_language() -> None:
    source = Path("src/debrief/ui/debt_map.py").read_text(encoding="utf-8")

    assert "quiet debt-vector source field" in source
    assert "_paint_repair_pulses" in source
    assert "_paint_priority_rangefinder" in source
    assert "_paint_repair_topology_mesh" in source
    assert "知识负债复盘图谱" in source
    assert "复盘优先级" in source
    assert "复盘向量" in source
    assert "知识负债修复图谱" not in source
    assert "修复优先级" not in source
    assert "修复向量" not in source
    assert "_paint_dna_helix" not in source
    assert "helix" not in source
    assert "uses_source_ports" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_priority_rangefinder" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_ambient_specks" not in source
    assert "paint_wire_prism" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "drawRoundedRect" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "_paint_product_surface" not in source
    assert "border-radius" not in source
