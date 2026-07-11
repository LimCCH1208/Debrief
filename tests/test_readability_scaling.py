def test_explicit_font_sizes_are_bumped_once(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from debrief.ui.visual_helpers import bump_explicit_font_sizes

    app = QApplication.instance() or QApplication([])
    root = QWidget()
    label = QLabel("复盘证据", root)
    label.setStyleSheet("color: white; font-size: 10px;")

    bump_explicit_font_sizes(root, 2)
    bump_explicit_font_sizes(root, 2)

    assert "font-size: 12px" in label.styleSheet()
    assert label.property("debriefFontBump") == 2

    new_label = QLabel("新生成内容", root)
    new_label.setStyleSheet("font-size: 11px;")
    bump_explicit_font_sizes(root, 2)
    assert "font-size: 13px" in new_label.styleSheet()
