from __future__ import annotations

from pathlib import Path

from debrief.ui.home_widget import _rank_for_xp, _rank_progress


def test_home_widget_rank_progress_between_thresholds() -> None:
    assert _rank_for_xp(0) == "8 kyu"
    assert _rank_for_xp(5200) == "1 kyu"
    assert _rank_for_xp(9000) == "1 dan"

    progress = _rank_progress(250)

    assert progress == {
        "rank": "7 kyu",
        "next_rank": "6 kyu",
        "remaining": 250,
        "progress": 17,
    }


def test_home_widget_updates_shell_pulse(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    widget.update_state(525, mastered_count=3, due_count=1, reward_count=0)
    widget.show()
    app.processEvents()

    try:
        assert widget.accessibleName() == "学习进度脉冲"
        assert widget.uses_learning_signal_field()
        assert widget.uses_slow_signal_motion()
        assert widget.uses_rank_path_aperture()
        assert widget.uses_black_field_lumen()
        assert widget.uses_twinkling_star_specks()
        assert widget.uses_rotating_wire_geometry()
        assert widget.uses_quiet_shell_memory_pulse()
        assert widget.uses_quiet_system_chrome()
        assert widget._rank_label.text() == "6 kyu"
        assert widget._xp_label.text() == "525 XP"
        assert widget._progress._progress == 6
        assert widget._progress.uses_signal_vector()
        assert widget._progress.uses_rank_path_aperture()
        assert widget._progress.uses_twinkling_star_specks()
        assert widget._progress.uses_quiet_shell_memory_pulse()
        assert widget._timer.isActive()
        assert widget._timer.interval() >= 800
        assert widget._timer.objectName() == "HomeLearningSignalTimer"
        assert "3 掌握" in widget._detail_label.text()
        assert "1 待复习" in widget._detail_label.text()
        assert widget.accessibleDescription() == "6 kyu · 525 XP · 3 掌握 · 1 待复习"
    finally:
        widget.close()


def test_home_widget_stops_signal_motion_in_background(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("DEBRIEF_RUNTIME_BUDGET_ACTIVE", raising=False)
    from PySide6.QtWidgets import QApplication

    from debrief.ui.home_widget import HomeWidget

    monkeypatch.setattr(HomeWidget, "_application_is_active", lambda _self: False)
    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    widget.show()
    app.processEvents()

    try:
        assert not widget._timer.isActive()
    finally:
        widget.close()


def test_home_widget_zero_state_waits_for_first_debrief(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    widget.update_state(0, mastered_count=0, due_count=0, reward_count=0)
    widget.show()
    app.processEvents()

    try:
        assert widget._rank_label.text() == "8 kyu"
        assert widget._xp_label.text() == "0 XP"
        assert widget._progress._progress == 0
        assert widget._progress.accessibleDescription() == "等待首次复盘接入进度"
        assert widget._detail_label.text() == "等待首次复盘"
        assert widget.accessibleDescription() == "8 kyu · 0 XP · 等待首次复盘"
        assert "首次代码复盘" in widget.toolTip()
        assert "距 7 kyu" not in widget._detail_label.text()
    finally:
        widget.close()


def test_home_widget_respects_reduce_motion(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("DEBRIEF_REDUCE_MOTION", "1")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    widget.update_state(525, mastered_count=1, due_count=0, reward_count=0)
    widget.show()
    app.processEvents()

    try:
        assert not widget._timer.isActive()
        widget.set_animation_phase(0.42)
        assert widget._progress._phase == 0.42
    finally:
        widget.close()


def test_home_widget_surfaces_reward(monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from debrief.ui.home_widget import HomeWidget

    app = QApplication.instance() or QApplication([])
    widget = HomeWidget()
    widget.show_reward({"title": "Clean Solve", "xp": 20})

    assert widget._detail_label.text() == "Clean +20 XP"
    assert widget.accessibleDescription() == "学习奖励 Clean +20 XP"


def test_home_widget_source_field_language() -> None:
    source = (Path(__file__).resolve().parents[1] / "src/debrief/ui/home_widget.py").read_text(encoding="utf-8")

    assert "source_field" in source
    assert "_paint_source_scan_spine" in source
    assert "uses_learning_signal_field" in source
    assert "uses_slow_signal_motion" in source
    assert "_paint_rank_path_aperture" in source
    assert "uses_rank_path_aperture" in source
    assert "uses_black_field_lumen" in source
    assert "uses_twinkling_star_specks" in source
    assert "uses_rotating_wire_geometry" in source
    assert "uses_quiet_shell_memory_pulse" in source
    assert "uses_quiet_system_chrome" in source
    assert "paint_black_field_lumen" in source
    assert "paint_twinkling_star_specks" in source
    assert "paint_rotating_wire_geometry" in source
    assert "paint_ambient_specks" not in source
    assert "paint_wire_prism" not in source
    assert "uses_signal_vector" in source
    assert "set_animation_phase" in source
    assert "material" not in source
    assert "Material" not in source
    assert "drawEllipse" not in source
    assert "QRadialGradient" not in source
    assert "drawRoundedRect" not in source
    assert "border-radius" not in source
