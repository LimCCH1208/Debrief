from __future__ import annotations

from pathlib import Path


def test_code_editor_exposes_source_port_viewport(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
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
        assert theme.EDITOR_BG_QSS in editor.styleSheet()
        assert "#020304" not in editor.styleSheet()
        assert "rgba(1,2,4" not in editor.styleSheet()
        assert editor.line_number_area_width() > 0
        editor.grab()
    finally:
        editor.close()


def test_code_editor_current_line_signal_avoids_round_visual_language() -> None:
    source = Path("src/debrief/ui/code_editor.py").read_text(encoding="utf-8")

    assert "_paint_signal_pixel" in source
    assert "uses_source_ports" in source
    assert "uses_cursor_codex_viewport" in source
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
