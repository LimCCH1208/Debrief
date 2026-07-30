from __future__ import annotations

from pathlib import Path


def test_explanation_field_tracks_completed_choices(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.explanation_card import ExplanationField, _ExpansionChoiceButton

    app = QApplication.instance() or QApplication([])
    field = ExplanationField()
    emitted: list[str] = []
    field.expansion_requested.connect(emitted.append)
    field.show()
    app.processEvents()

    try:
        field._on_clicked("principle")
        field._on_clicked("principle")

        assert emitted == ["principle"]
        assert field.completed_count() == 1
        assert field.uses_source_ports()
        assert field.uses_twinkling_star_specks()
        assert field.uses_rotating_wire_geometry()
        assert field.uses_branch_lattice()
        assert not field._rail.uses_source_ports()
        assert field._rail.uses_linear_signal_nodes()
        assert not field._rail.uses_twinkling_star_specks()
        assert not field._rail.uses_rotating_wire_geometry()
        assert all(isinstance(button, _ExpansionChoiceButton) for button in field._buttons.values())
        assert all(not button.uses_source_port() for button in field._buttons.values())
        assert all(button.uses_unboxed_command_glyph() for button in field._buttons.values())
        field.resize(500, 170)
        app.processEvents()
        assert all(
            button.hint_for_width(button.width() - 52) == button._hint
            for button in field._buttons.values()
        )
        assert all(
            button.accessibleDescription() == button._hint
            for button in field._buttons.values()
        )
        assert not field._buttons["principle"].isEnabled()
        assert field._buttons["principle"].accessibleName() == "已展开原理"
        assert field._progress_label.text() == "PATH 1/3"

        field.disable_all()
        assert all(not button.isEnabled() for button in field._buttons.values())
    finally:
        field.close()


def test_explanation_field_rail_is_static(monkeypatch) -> None:
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.explanation_card import ExplanationField

    app = QApplication.instance() or QApplication([])
    field = ExplanationField()
    field.show()
    app.processEvents()

    try:
        assert field._progress_label.text() == "PATH 0/3"
        assert not hasattr(field._rail, "_timer")
        assert not hasattr(field._rail, "set_animation_phase")
    finally:
        field.close()


def test_explanation_field_source_avoids_rounded_card_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/explanation_card.py"
    ).read_text(encoding="utf-8")

    banned_terms = (
        "drawRoundedRect",
        "drawEllipse",
        "drawArc",
        "QPolygonF",
        "QRadialGradient",
        "RoundCap",
        "RoundJoin",
        "glow",
        "orbit",
        "helix",
        "capsule",
        "card",
        "Card",
        "material",
        "Material",
        "pill",
        "Pill",
        "胶囊",
        "圆环",
        "轨道",
    )
    for term in banned_terms:
        assert term not in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "_paint_branch_lattice" in source
    assert "uses_branch_lattice" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
