from __future__ import annotations

from pathlib import Path


def test_onboarding_flag_honors_isolated_data_directory(monkeypatch, tmp_path) -> None:
    data_dir = tmp_path / "isolated-data"
    monkeypatch.setenv("DEBRIEF_DATA_DIR", str(data_dir))
    monkeypatch.setenv("APPDATA", str(tmp_path / "unrelated-appdata"))
    from debrief.ui.onboarding_overlay import _flag_path

    assert _flag_path() == data_dir / "onboarding_seen.json"


def test_onboarding_tooltip_uses_replay_route_progress(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication, QFrame, QWidget

    from debrief.ui.onboarding_overlay import (
        OnboardingOverlay,
        _GuideProgressRail,
        _GuidePrimaryButton,
        _GuideSkipCommandButton,
    )

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.resize(640, 420)
    target = QFrame(parent)
    target.setGeometry(24, 24, 180, 96)
    target.show()
    overlay = OnboardingOverlay(parent)
    overlay.set_steps([
        {"title": "沿复盘路线回看项目", "desc": "第一步", "target_fn": lambda: target},
        {"title": "在同一页理解并验证", "desc": "第二步", "target_fn": lambda: target},
        {"title": "需要时重新编排路线", "desc": "第三步", "target_fn": lambda: target},
    ])
    parent.show()
    overlay.show()
    app.processEvents()

    try:
        tooltip = overlay._tooltip
        assert tooltip.accessibleName() == "复盘路线新手引导"
        assert tooltip.width() == 500
        assert not overlay.uses_source_ports()
        assert overlay.uses_open_focus_trace()
        assert not overlay.uses_black_field_lumen()
        assert not overlay.uses_twinkling_star_specks()
        assert not overlay.uses_rotating_wire_geometry()
        assert not tooltip.uses_source_ports()
        assert not tooltip.uses_route_aperture()
        assert tooltip.uses_open_guide_band()
        assert not tooltip.uses_opaque_focus_surface()
        assert not tooltip.uses_motion_accents()
        assert not tooltip.uses_black_field_lumen()
        assert not tooltip.uses_twinkling_star_specks()
        assert not tooltip.uses_rotating_wire_geometry()
        assert tooltip._scope_label.text() == "复盘导览"
        assert tooltip._scope_label.property("debriefPixelTitle") is not True
        assert tooltip._title_label.property("debriefPixelTitle") is not True
        assert tooltip._step_label.text() == "STEP 1/3"
        assert tooltip._route_label.text() == "REPLAY ROUTE"
        assert isinstance(tooltip._progress, _GuideProgressRail)
        assert tooltip._progress.accessibleName() == "复盘导览进度"
        assert not tooltip._progress.uses_source_ports()
        assert tooltip._progress.uses_linear_signal_nodes()
        assert tooltip._progress._current == 1
        assert tooltip._progress._total == 3
        assert isinstance(tooltip._skip_btn, _GuideSkipCommandButton)
        assert tooltip._skip_btn.accessibleName() == "跳过新手引导"
        assert not tooltip._skip_btn.uses_source_ports()
        assert tooltip._skip_btn.uses_unboxed_command_glyph()
        assert not tooltip._skip_btn.uses_black_field_lumen()
        assert "rgba(255,255,255,6)" not in tooltip._skip_btn.styleSheet()
        assert "border: 1px solid" not in tooltip._skip_btn.styleSheet()
        assert isinstance(tooltip._next_btn, _GuidePrimaryButton)
        assert tooltip._next_btn.text() == "继续"
        assert not tooltip._next_btn.uses_source_ports()
        assert tooltip._next_btn.uses_unboxed_command_glyph()
        assert not tooltip._next_btn.uses_black_field_lumen()
        assert "#FFFFFF" not in tooltip._next_btn.styleSheet()
        assert "#0B0C0F" not in tooltip._next_btn.styleSheet()
        assert not hasattr(overlay, "set_animation_phase")
        assert not hasattr(tooltip, "set_animation_phase")
        assert not hasattr(tooltip, "_teacher_selector")

        overlay._on_next()
        app.processEvents()
        assert overlay._target_rect is not None
        assert tooltip._title_label.text() == "在同一页理解并验证"
        assert tooltip._step_label.text() == "STEP 2/3"
        assert tooltip._progress._current == 2
        assert tooltip._next_btn.text() == "继续"

        overlay._on_next()
        app.processEvents()
        assert overlay._target_rect is not None
        assert tooltip._title_label.text() == "需要时重新编排路线"
        assert tooltip._step_label.text() == "STEP 3/3"
        assert tooltip._progress._current == 3
        assert tooltip._next_btn.text() == "开始复盘"
        assert tooltip._next_btn.accessibleName() == "开始复盘"
    finally:
        overlay.close()
        parent.close()


def test_onboarding_overlay_uses_open_linear_visual_language() -> None:
    source = (
        Path(__file__).resolve().parents[1] / "src/debrief/ui/onboarding_overlay.py"
    ).read_text(encoding="utf-8")

    assert "drawEllipse" not in source
    assert "drawRoundedRect" not in source
    assert "addRoundedRect" not in source
    assert "border-radius" not in source
    assert "QRadialGradient" not in source
    assert "glow" not in source
    assert "orbit" not in source
    assert "material" not in source
    assert "Material" not in source
    assert "_paint_product_surface" not in source
    assert "pill" not in source
    assert "Pill" not in source
    assert "uses_source_ports" in source
    assert "uses_open_focus_trace" in source
    assert "uses_open_guide_band" in source
    assert "uses_route_aperture" in source
    assert "uses_motion_accents" in source
    assert "uses_black_field_lumen" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "_paint_open_command_surface" in source
    assert "_GuideProgressRail" in source
    assert "uses_linear_signal_nodes" in source
    assert "_paint_focus_trace" in source
    assert "_GuideGlyph" not in source
    assert "_paint_source_port" not in source
    assert "_paint_corner_brackets" not in source
    assert "paint_black_field_lumen" not in source
    assert "paint_twinkling_star_specks" not in source
    assert "paint_rotating_wire_geometry" not in source
    assert "TARGET NODE" not in source
    assert "RoundCap" not in source
    assert "RoundJoin" not in source


def test_onboarding_scrim_preserves_visible_course_context(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.onboarding_overlay import OnboardingOverlay

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.resize(640, 420)
    parent.setStyleSheet("background: rgb(96, 96, 96);")
    overlay = OnboardingOverlay(parent)
    overlay.set_steps([
        {"title": "沿复盘路线回看项目", "desc": "保留课程上下文", "target_fn": lambda: None},
    ])
    parent.show()
    overlay.show()
    app.processEvents()

    try:
        sample = parent.grab().toImage().pixelColor(620, 400)
        assert 30 <= sample.lightness() <= 55
    finally:
        parent.close()


def test_onboarding_finish_marks_seen(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.onboarding_overlay import OnboardingOverlay, has_seen

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.resize(420, 280)
    parent.setStyleSheet("background: rgb(18, 52, 86);")
    overlay = OnboardingOverlay(parent)
    overlay.set_steps([{"title": "一步", "desc": "完成", "target_fn": lambda: None}])
    parent.show()
    overlay.show()
    app.processEvents()
    finished_visibility: list[bool] = []
    finished_background: list[tuple[int, int, int]] = []
    overlay.finished.connect(lambda: finished_visibility.append(overlay.isVisible()))
    overlay.finished.connect(
        lambda: finished_background.append(
            parent.grab().toImage().pixelColor(2, 2).getRgb()[:3]
        )
    )

    try:
        assert not has_seen()
        overlay._on_next()
        QTest.qWait(80)
        assert has_seen()
        assert finished_visibility == [False]
        assert finished_background == [(18, 52, 86)]
    finally:
        parent.close()


def test_onboarding_skip_uses_exit_command(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.onboarding_overlay import OnboardingOverlay, _GuideSkipCommandButton, has_seen

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.resize(420, 280)
    overlay = OnboardingOverlay(parent)
    overlay.set_steps([{"title": "一步", "desc": "完成", "target_fn": lambda: None}])
    parent.show()
    overlay.show()
    app.processEvents()

    try:
        assert not has_seen()
        assert isinstance(overlay._tooltip._skip_btn, _GuideSkipCommandButton)

        overlay._tooltip._skip_btn.click()
        app.processEvents()

        assert has_seen()
    finally:
        parent.close()


def test_onboarding_traps_keyboard_focus_and_restores_it(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget

    from debrief.ui.onboarding_overlay import OnboardingOverlay, has_seen

    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    parent.resize(640, 420)
    underlying = QPushButton("底层课程节点", parent)
    underlying.move(24, 24)
    activated: list[bool] = []
    underlying.clicked.connect(lambda: activated.append(True))
    parent.show()
    underlying.setFocus()

    overlay = OnboardingOverlay(parent)
    overlay.set_steps([
        {"title": "第一步", "desc": "进入路线", "target_fn": lambda: underlying},
        {"title": "第二步", "desc": "开始复盘", "target_fn": lambda: underlying},
    ])
    overlay.show()
    app.processEvents()

    try:
        assert overlay.accessibleName() == "首次课程引导遮罩"
        assert app.focusWidget() is overlay._tooltip._next_btn
        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Return)
        app.processEvents()
        assert overlay._current == 1
        assert activated == []
        assert app.focusWidget() is overlay._tooltip._next_btn

        QTest.keyClick(app.focusWidget(), Qt.Key.Key_Escape)
        app.processEvents()
        assert has_seen()
        assert activated == []
        assert app.focusWidget() is underlying
    finally:
        parent.close()
