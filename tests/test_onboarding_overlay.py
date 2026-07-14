from __future__ import annotations

from pathlib import Path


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
        assert all(
            button.minimumHeight() == 126
            for button in tooltip._teacher_selector._buttons.values()
        )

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


def test_onboarding_finish_marks_seen(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.ui.onboarding_overlay import OnboardingOverlay, has_seen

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
        overlay._on_next()
        app.processEvents()
        assert has_seen()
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


def test_onboarding_teacher_choice_persists_before_route_steps(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QFontMetrics
    from PySide6.QtWidgets import QApplication, QWidget

    from debrief.data.config_store import ConfigManager
    from debrief.ui.onboarding_overlay import OnboardingOverlay

    app = QApplication.instance() or QApplication([])
    config = ConfigManager(tmp_path / "config.json")
    parent = QWidget()
    parent.resize(900, 620)
    overlay = OnboardingOverlay(parent, config=config)
    overlay.set_steps(
        [
            {
                "title": "选择主导师",
                "desc": "选择教学方法",
                "teacher_choice": True,
                "target_fn": lambda: None,
            },
            {"title": "进入路线", "desc": "开始", "target_fn": lambda: None},
        ]
    )
    parent.show()
    overlay.show()
    app.processEvents()

    try:
        assert overlay._tooltip._teacher_selector.isVisible()
        assert not overlay._tooltip._skip_btn.isVisible()
        assert overlay._tooltip._next_btn.text() == "确认导师"
        for button in overlay._tooltip._teacher_selector._buttons.values():
            font = button.font()
            font.setPointSize(12)
            text_rect = QRect(0, 0, max(1, button.width() - 114), button.height() - 47)
            bounds = QFontMetrics(font).boundingRect(
                text_rect,
                int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                f"{button.teacher.role}\n{button.teacher.teaching_style}",
            )
            assert button.height() >= 126
            assert bounds.height() <= text_rect.height()
        overlay._tooltip._teacher_selector.select("rowan")
        overlay._on_next()
        app.processEvents()
        assert config.get("teacher_id") == "rowan"
        assert not overlay._tooltip._teacher_selector.isVisible()
        assert overlay._tooltip._skip_btn.isVisible()
    finally:
        parent.close()
