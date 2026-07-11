from __future__ import annotations

from pathlib import Path


def test_code_editor_exposes_source_port_viewport(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_REDUCE_MOTION", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui import theme
    from debrief.ui.code_editor import CodeEditor

    app = QApplication.instance() or QApplication([])
    editor = CodeEditor()
    editor.setPlainText("def repair_path():\n    return 'source-port'\n")
    editor.resize(520, 240)
    editor.show()
    app.processEvents()

    try:
        assert editor.uses_source_ports()
        assert editor.uses_source_scrollbar()
        assert editor.uses_black_field_viewport()
        assert editor.uses_dark_viewport()
        assert editor.uses_cursor_codex_viewport()
        assert editor.uses_cursor_codex_reading_surface()
        assert editor.uses_calibrated_code_depth()
        assert editor.uses_focus_coordinate_slice()
        assert editor.uses_micro_motion_field()
        assert editor.uses_code_density_rail()
        assert editor.uses_current_line_rangefinder()
        assert editor.uses_code_reading_beam()
        assert editor.uses_source_caret_emitter()
        assert editor.uses_lesson_relay_lane()
        assert editor.uses_calm_editor_surface()
        assert editor.uses_indent_guides()
        assert editor.uses_twinkling_star_specks()
        assert editor.uses_rotating_wire_geometry()
        assert editor._ambient_timer.isActive()
        assert theme.EDITOR_BG_QSS in editor.styleSheet()
        assert "#020304" not in editor.styleSheet()
        assert "rgba(1,2,4" not in editor.styleSheet()
        assert editor.line_number_area_width() > 0
        assert editor.code_density_area_width() == 34
        assert editor.viewportMargins().right() == editor.code_density_area_width()
        assert editor._code_density_area.width() == editor.code_density_area_width()
        editor.grab()
    finally:
        editor.close()


def test_code_editor_current_line_signal_avoids_round_visual_language() -> None:
    source = Path("src/debrief/ui/code_editor.py").read_text(encoding="utf-8")

    assert "_paint_signal_pixel" in source
    assert "_paint_code_density_rail" in source
    assert "_paint_current_line_rangefinder" in source
    assert "_paint_motion_specks" not in source
    assert "_paint_wire_prism" not in source
    assert "uses_source_ports" in source
    assert "uses_cursor_codex_viewport" in source
    assert "uses_cursor_codex_reading_surface" in source
    assert "uses_calibrated_code_depth" in source
    assert "uses_focus_coordinate_slice" in source
    assert "uses_micro_motion_field" in source
    assert "uses_code_density_rail" in source
    assert "uses_current_line_rangefinder" in source
    assert "uses_code_reading_beam" in source
    assert "uses_source_caret_emitter" in source
    assert "uses_lesson_relay_lane" in source
    assert "uses_calm_editor_surface" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_code_reading_beam" in source
    assert "paint_source_caret_emitter" in source
    assert "paint_cursor_codex_reading_surface" in source
    assert "paint_code_depth_field" in source
    assert "paint_focus_coordinate_slice" in source
    assert "_paint_lesson_relay_lane" in source
    assert "_paint_indent_guides" in source
    assert "EDITOR_BG_QSS" in source
    assert "drawEllipse" not in source
    assert "drawArc" not in source
    assert "QRadialGradient" not in source
    assert "orbit" not in source
    assert "glow" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "border-radius" not in source
    assert "#020304" not in source
    assert "rgba(1,2,4" not in source


def test_code_editor_micro_motion_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_editor import CodeEditor

    app = QApplication.instance() or QApplication([])
    editor = CodeEditor()
    editor.resize(420, 180)
    editor.show()
    app.processEvents()

    try:
        assert not editor._ambient_timer.isActive()
        editor.set_animation_phase(0.73)
        assert round(editor._ambient_phase, 2) == 0.73
    finally:
        editor.close()


def test_code_editor_meta_a_selects_all_without_brace_crash(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from debrief.ui.code_editor import CodeEditor

    app = QApplication.instance() or QApplication([])
    editor = CodeEditor()
    editor.setPlainText("print('review')")
    editor.show()
    editor.setFocus()
    app.processEvents()

    try:
        QTest.keyClick(editor, Qt.Key.Key_A, Qt.KeyboardModifier.MetaModifier)
        assert editor.textCursor().selectedText() == "print('review')"
    finally:
        editor.close()
