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


def test_font_bump_handles_style_added_after_initial_pass(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from debrief.ui.visual_helpers import bump_explicit_font_sizes

    app = QApplication.instance() or QApplication([])
    root = QWidget()
    label = QLabel("动态课程状态", root)

    bump_explicit_font_sizes(root, 2)
    label.setStyleSheet("font-size: 11px;")
    bump_explicit_font_sizes(root, 2)

    assert "font-size: 13px" in label.styleSheet()


def test_font_bump_reapplies_when_dynamic_state_restores_base_style(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from debrief.ui.visual_helpers import bump_explicit_font_sizes

    app = QApplication.instance() or QApplication([])
    root = QWidget()
    label = QLabel("等待模型", root)
    label.setStyleSheet("color: gray; font-size: 10px;")
    bump_explicit_font_sizes(root, 2)

    label.setStyleSheet("color: white; font-size: 10px;")
    bump_explicit_font_sizes(root, 2)

    assert "color: white" in label.styleSheet()
    assert "font-size: 12px" in label.styleSheet()


def test_font_bump_does_not_repeat_after_color_only_style_change(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from debrief.ui.visual_helpers import bump_explicit_font_sizes

    app = QApplication.instance() or QApplication([])
    root = QWidget()
    label = QLabel("当前关卡", root)
    label.setStyleSheet("color: gray; font-size: 10px;")
    bump_explicit_font_sizes(root, 2)

    label.setStyleSheet("color: white; font-size: 12px;")
    bump_explicit_font_sizes(root, 2)

    assert "color: white" in label.styleSheet()
    assert "font-size: 12px" in label.styleSheet()
